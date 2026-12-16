#!/usr/bin/env python3
"""Generate flex (.l) and yacc (.y) sources for a TPTP parser from SyntaxBNF.

Usage:  BNF2LexYacc.py SyntaxBNF-vX.Y.Z --lex SyntaxBNF.l --yacc SyntaxBNF.y

This replaces the old csh/awk/sed pipeline (BNFScripts/) and produces the same
grammar, the same tokens, and the same parse trees, with these corrections:
  * Lex definitions are parenthesised, so {name} always acts as a group.
  * Every keyword that starts an annotated formula (derived from the grammar,
    e.g. thf, tff, tcf, fof, cnf, tpi, include) is a keyword only at the start
    of a sentence; elsewhere it is an ordinary <lower_word>.
  * The other keywords (e.g. file, inference, introduced) are also accepted
    wherever a <lower_word> is, and appear in the parse tree as lower_word.
  * Every input byte is matched by some rule (no silent flex default echo),
    and an unrecognised UTF-8 character is one token, for error messages.
  * Anything unexpected in the BNF is reported as an error with its line
    number, instead of producing broken output.

The BNF meta-symbols are:  ::= grammar rule (parsed),  :== strict rule
(ignored here),  ::- token rule (a lex token),  ::: macro rule (a lex
definition used by tokens).  Only Python 3 standard library is needed.
"""

import argparse
import itertools
import os
import re
import sys

#----Maximum children of a parse tree node; fixed by the P_BUILD macro
#----interface (sym,A,B,C,D,E,F,G,H,I,J) used by header.y and UserProcs/*.c.
MAX_CHILDREN = 10

#----Literal symbol sequences in grammar rules, and their token names. Matched
#----longest first. <star> and <vline> are how the BNF writes * and |, since
#----those are meta-symbols.
SYMBOL_TOKENS = {
    '...': 'ETC_ETC',
    '/<star>': 'SLASH_STAR',
    '<star>/': 'STAR_SLASH',
    '!!': 'EXCLAMATION_EXCLAMATION',
    '!>': 'EXCLAMATION_GREATER',
    '??': 'QUESTION_QUESTION',
    '?*': 'QUESTION_STAR',
    '@@+': 'AT_AT_SIGN_PLUS',
    '@@-': 'AT_AT_SIGN_MINUS',
    '@=': 'AT_SIGN_EQUALS',
    '@+': 'AT_SIGN_PLUS',
    '@-': 'AT_SIGN_MINUS',
    '<=>': 'LESS_EQUALS_GREATER',
    '<~>': 'LESS_TILDE_GREATER',
    '~&': 'TILDE_AMPERSAND',
    '~<vline>': 'TILDE_VLINE',
    '=>': 'EQUALS_GREATER',
    '-->': 'MINUS_MINUS_GREATER',
    '->': 'MINUS_GREATER',
    '<=': 'LESS_EQUALS',
    '!=': 'EXCLAMATION_EQUALS',
    '==': 'EQUALS_EQUALS',
    ':=': 'COLON_EQUALS',
    '++': 'PLUS_PLUS',
    '--': 'MINUS_MINUS',
    '<<': 'LESS_LESS',
    '%': 'PERCENT',
    '<star>': 'STAR',
    '!': 'EXCLAMATION',
    '?': 'QUESTION',
    '&': 'AMPERSAND',
    '<vline>': 'VLINE',
    '=': 'EQUALS',
    '+': 'PLUS',
    '-': 'MINUS',
    ':': 'COLON',
    '@': 'AT_SIGN',
    ';': 'SEMICOLON',
    '^': 'CARET',
    '~': 'TILDE',
    '/': 'SLASH',
    '\\': 'SLOSH',
    '"': 'DQUOTE',
    "'": 'SQUOTE',
    '`': 'BQUOTE',
    ',': 'COMMA',
    '.': 'PERIOD',
    '[': 'LBRKT',
    ']': 'RBRKT',
    '(': 'LPAREN',
    ')': 'RPAREN',
    '{': 'LBRACE',
    '}': 'RBRACE',
    '$': 'DOLLAR',
    '>': 'GREATER',
    '<': 'LESS',
}
SYMBOLS_LONGEST_FIRST = sorted(SYMBOL_TOKENS, key=len, reverse=True)

#----Names the generated code relies on.
LOWER_WORD = 'lower_word'
COMMENT = 'comment'
UNRECOGNIZED = 'unrecognized'
SENTENCE_STATE = 'B'

NAME_RE = r'[A-Za-z][A-Za-z0-9_]*'
RULE_RE = re.compile(r'<(' + NAME_RE + r')>\s*(::=|:==|::-|:::)(.*)$')


class BNFError(Exception):
    pass


class Rule:
    def __init__(self, lhs, kind, rhs, line):
        self.lhs, self.kind, self.rhs, self.line = lhs, kind, rhs, line

    def where(self):
        return f'line {self.line}, <{self.lhs}>'


class Sym:
    """A grammar symbol: a token (terminal) or a nonterminal."""

    def __init__(self, name, is_token, text=None):
        self.name = name          # token or nonterminal name
        self.is_token = is_token  # True for terminals
        self.text = text          # literal text, for self-defining tokens

    def __eq__(self, other):
        return isinstance(other, Sym) and self.name == other.name

    def __repr__(self):
        return self.name


#-----------------------------------------------------------------------------
def read_rules(path):
    """Read the BNF into Rules: '%' comment lines and blank lines are skipped,
    a rule starts with '<' in column 1, indented lines continue it."""
    rules, current = [], None
    with open(path, encoding='utf-8', errors='replace') as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip('\r\n')
            if line.startswith('%') or not line.strip():
                continue
            if line.startswith('<'):
                current = [number, line.strip()]
                rules.append(current)
            elif line[0] in ' \t' and current is not None:
                current[1] += ' ' + line.strip()
            else:
                raise BNFError(f'{path}: line {number}: cannot parse: {line!r}')
    parsed = []
    for number, text in rules:
        match = RULE_RE.match(text)
        if not match:
            raise BNFError(f'{path}: line {number}: not a rule: {text!r}')
        lhs, kind, rhs = match.groups()
        parsed.append(Rule(lhs, kind, rhs.strip(), number))
    return parsed


#-----------------------------------------------------------------------------
def tokenize_grammar_rhs(rule):
    """Split a ::= right hand side into alternatives. Each alternative is a
    list of (Sym-or-name, repeated) items: nonterminal/token references are
    names (resolved later), literals are Syms."""
    text, i = rule.rhs, 0
    alternatives, current = [], []
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c == '|':
            alternatives.append(current)
            current = []
            i += 1
            continue
        if c == '*':
            if not current or current[-1][1] or isinstance(current[-1][0], Sym):
                raise BNFError(f'{rule.where()}: "*" must follow a <symbol>')
            current[-1] = (current[-1][0], True)
            i += 1
            continue
        #----Multi-character literals first (some start with "<", e.g. <=>)
        literal = next((s for s in SYMBOLS_LONGEST_FIRST
                        if len(s) > 1 and text.startswith(s, i)), None)
        if literal is not None:
            current.append((Sym(SYMBOL_TOKENS[literal], True,
                                literal.replace('<star>', '*')
                                       .replace('<vline>', '|')), False))
            i += len(literal)
            continue
        match = re.compile('<(' + NAME_RE + ')>').match(text, i)
        if match:
            current.append((match.group(1), False))
            i = match.end()
            continue
        match = re.compile(r'\$?' + NAME_RE).match(text, i)
        if match:
            word = match.group(0)
            if word.startswith('$'):
                current.append((Sym('_DLR_' + word[1:], True, word), False))
            else:
                current.append((Sym('_LIT_' + word, True, word), False))
            i = match.end()
            continue
        if c in SYMBOL_TOKENS:
            current.append((Sym(SYMBOL_TOKENS[c], True, c), False))
            i += 1
            continue
        raise BNFError(f'{rule.where()}: unexpected {c!r} in grammar rule')
    alternatives.append(current)
    return alternatives


#-----------------------------------------------------------------------------
class Grammar:

    def __init__(self, rules, path):
        self.path = path
        self.token_rules = [r for r in rules if r.kind == '::-']
        self.lex_rules = [r for r in rules if r.kind in ('::-', ':::')]
        grammar_rules = [r for r in rules if r.kind == '::=']
        if not grammar_rules:
            raise BNFError(f'{path}: no ::= grammar rules')
        self.check_lex_rules()
        token_names = {r.lhs for r in self.token_rules}
        for name in (LOWER_WORD, COMMENT):
            if name not in token_names:
                raise BNFError(f'{path}: no <{name}> token (::-) rule')

        #----Tokenize, then resolve references to tokens or nonterminals
        defined = {}
        for rule in grammar_rules:
            if rule.lhs in defined:
                raise BNFError(f'{rule.where()}: <{rule.lhs}> is defined '
                               f'twice with ::= (also line {defined[rule.lhs].line})')
            if rule.lhs in token_names:
                raise BNFError(f'{rule.where()}: <{rule.lhs}> is both a '
                               f'token (::-) and a grammar rule (::=)')
            defined[rule.lhs] = rule
        self.order = [r.lhs for r in grammar_rules]
        self.rules = {}  # lhs -> list of alternatives of (Sym, repeated)
        for rule in grammar_rules:
            alts = []
            for alt in tokenize_grammar_rhs(rule):
                resolved = []
                for item, repeated in alt:
                    if isinstance(item, Sym):
                        resolved.append((item, repeated))
                    elif item in token_names:
                        resolved.append((Sym(item, True), repeated))
                    elif item in defined:
                        resolved.append((Sym(item, False), repeated))
                    else:
                        raise BNFError(f'{rule.where()}: <{item}> is used but '
                                       f'not defined by a ::= or ::- rule')
                alts.append(resolved)
            self.rules[rule.lhs] = alts
        self.line = {r.lhs: r.line for r in grammar_rules}
        self.start = grammar_rules[0].lhs
        self.expand_repetitions()

        #----Every token that the lexer can return
        self.self_defining = {}
        for alts in self.rules.values():
            for alt in alts:
                for sym in alt:
                    if sym.is_token and sym.text is not None:
                        self.self_defining[sym.name] = sym.text
        self.find_keywords()

    #-------------------------------------------------------------------------
    def check_lex_rules(self):
        names = {}
        for rule in self.lex_rules:
            if rule.lhs in names:
                raise BNFError(f'{rule.where()}: <{rule.lhs}> is defined twice '
                               f'as a token/macro (also line {names[rule.lhs]})')
            names[rule.lhs] = rule.line
            if not rule.rhs or re.search(r'\s', rule.rhs):
                raise BNFError(f'{rule.where()}: token/macro rules must be a '
                               f'single regular expression without spaces')
        for rule in self.lex_rules:
            for ref in re.findall('<(' + NAME_RE + ')>', rule.rhs):
                if ref not in names:
                    raise BNFError(f'{rule.where()}: <{ref}> is used but not '
                                   f'defined by a ::- or ::: rule')

    #-------------------------------------------------------------------------
    def expand_repetitions(self):
        """Replace the two supported repetition forms by recursion, building
        the same trees as the original generator:
          start rule  <S> ::= <X>*           ==>  S : <empty> | S X
          list rule   <A> ::= <B><C>*        ==>  A : B | B sep A
              where   <C> ::= <sep><B>          (C is dropped if unused)"""
        consumed = set()
        for lhs in self.order:
            alts = self.rules[lhs]
            if not any(rep for alt in alts for _, rep in alt):
                self.rules[lhs] = [[s for s, _ in alt] for alt in alts]
                continue
            where = f'line {self.line[lhs]}, <{lhs}>'
            supported = ('supported forms are <S> ::= <X>* (the first rule) '
                         'and <A> ::= <B><C>* with <C> ::= <separator><B>')
            if len(alts) != 1 or any(rep for _, rep in alts[0][:-1]):
                raise BNFError(f'{where}: unsupported repetition; {supported}')
            alt = [s for s, _ in alts[0]]
            if lhs == self.start:
                if len(alt) != 1:
                    raise BNFError(f'{where}: unsupported repetition; {supported}')
                self.rules[lhs] = [[], [Sym(lhs, False), alt[0]]]
                continue
            if len(alt) != 2 or alt[1].is_token:
                raise BNFError(f'{where}: unsupported repetition; {supported}')
            base, helper = alt
            helper_alts = self.rules[helper.name]
            helper_alt = [s for s, rep in helper_alts[0]] if len(helper_alts) == 1 else None
            if (helper_alt is None or len(helper_alt) != 2
                    or helper_alt[1] != base
                    or any(rep for _, rep in helper_alts[0])):
                raise BNFError(f'{where}: <{helper.name}> must be defined as '
                               f'<{helper.name}> ::= <separator><{base.name}>')
            self.rules[lhs] = [[base], [base, helper_alt[0], Sym(lhs, False)]]
            consumed.add(helper.name)
        #----Drop the helpers unless something else still uses them
        for name in consumed:
            used = any(sym.name == name for other, alts in self.rules.items()
                       if other != name for alt in alts for sym in alt)
            if not used:
                del self.rules[name]
                self.order.remove(name)

    #-------------------------------------------------------------------------
    def edge_tokens(self, reverse=False):
        """For every nonterminal, the tokens that can begin it (or with
        reverse, end it), computed as a fixpoint together with nullability."""
        edge = {name: set() for name in self.rules}
        nullable = {name: False for name in self.rules}
        changed = True
        while changed:
            changed = False
            for name, alts in self.rules.items():
                for alt in alts:
                    all_nullable = True
                    for sym in (reversed(alt) if reverse else alt):
                        add = {sym.name} if sym.is_token else edge[sym.name]
                        if not add <= edge[name]:
                            edge[name] |= add
                            changed = True
                        if sym.is_token or not nullable[sym.name]:
                            all_nullable = False
                            break
                    if all_nullable and not nullable[name]:
                        nullable[name] = changed = True
        return edge

    def find_keywords(self):
        """The start rule is <S> ::= <X>*, so X is one sentence. Keywords that
        can begin a sentence are recognised only at the start of a sentence;
        tokens that can end a sentence return the lexer to that state. Other
        lower case keywords may also be used wherever a <lower_word> is."""
        start_alts = self.rules[self.start]
        self.sentence = start_alts[1][1].name
        if start_alts[1][1].is_token:
            raise BNFError(f'<{self.start}> must repeat a nonterminal')
        for alt in self.rules[self.sentence]:
            if len(alt) != 1:
                raise BNFError(f'<{self.sentence}>: each alternative must be '
                               f'a single symbol')
        first = self.edge_tokens()[self.sentence]
        last = self.edge_tokens(reverse=True)[self.sentence]
        self.sentence_keywords = {t for t in first if t.startswith('_LIT_')}
        self.sentence_enders = last
        if not self.sentence_keywords or not self.sentence_enders:
            raise BNFError(f'<{self.sentence}>: cannot determine the keywords '
                           f'that start or the tokens that end a sentence')
        lower_word_re = re.compile('^[a-z][A-Za-z0-9_]*$')
        self.free_keywords = sorted(
            name for name, text in self.self_defining.items()
            if name.startswith('_LIT_') and name not in self.sentence_keywords
            and lower_word_re.match(text))

    #-------------------------------------------------------------------------
    def tokens(self):
        return sorted(set(self.self_defining) | {UNRECOGNIZED} |
                      {r.lhs for r in self.token_rules
                       if not r.lhs.startswith(COMMENT)})


#-----------------------------------------------------------------------------
def c_string(text):
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def lex_action(token, begin=None):
    lines = []
    if begin:
        lines.append(f'    BEGIN {begin};')
    lines += [f'    tptp_prev_tok={token};',
              '    yylval.ival = tptp_update_lval(yytext);',
              f'    return({token});']
    return ' {\n' + '\n'.join(lines) + '\n}\n'


def generate_lex(g, header, source_name):
    out = [f'/* Generated by BNF2LexYacc.py from {source_name}. Do not edit. */\n',
           header,
           '%option yylineno\n%option nounput noinput\n%option nodefault\n',
           '%array\n\n']
    #----Definitions, parenthesised so {name} is always a group
    for rule in g.lex_rules:
        rhs = re.sub('<(' + NAME_RE + ')>', r'{\1}', rule.rhs)
        out.append(f'{rule.lhs:<20}  ({rhs})\n')
    out.append(f'\n%s {SENTENCE_STATE}\n%%\n\n')
    #----Self-defining tokens
    for name in sorted(g.self_defining):
        pattern = c_string(g.self_defining[name])
        if name in g.sentence_keywords:
            out.append('<INITIAL>' + pattern + lex_action(name, SENTENCE_STATE))
        elif name in g.sentence_enders:
            out.append(pattern + lex_action(name, 'INITIAL'))
        else:
            out.append(pattern + lex_action(name))
    out.append('\n')
    #----Token rules; comments are kept for printing, but not returned
    for rule in g.token_rules:
        if not rule.lhs.startswith(COMMENT):
            out.append('{' + rule.lhs + '}' + lex_action(rule.lhs))
    out.append('{' + COMMENT + '}    tptp_update_lval(yytext);\n'
               '[ \\t\\n]    ;\n'
               '[\\000-\\040]|[\\177]    ;\n'
               f'[\\041-\\176]    return({UNRECOGNIZED});\n'
               f'[\\300-\\367][\\200-\\277]{{1,3}}    return({UNRECOGNIZED});\n'
               f'.    return({UNRECOGNIZED});\n'
               '%%\n')
    return ''.join(out)


#-----------------------------------------------------------------------------
def build_action(lhs, alt, relabel=()):
    """The P_BUILD action for one alternative. Tokens at the 1-based indices
    in relabel are labelled lower_word (keywords standing in for lower_word)."""
    if len(alt) > MAX_CHILDREN:
        raise BNFError(f'<{lhs}>: an alternative has {len(alt)} symbols; '
                       f'at most {MAX_CHILDREN} are supported by P_BUILD')
    args = []
    for i, sym in enumerate(alt, 1):
        if sym.is_token:
            name = LOWER_WORD if i in relabel else sym.name
            args.append(f'P_TOKEN("{name} ", $<ival>{i})')
        else:
            args.append(f'$<pval>{i}')
    return ('{$<pval>$ = P_BUILD("' + lhs + '"' + ''.join(', ' + a for a in args)
            + ',NULL' * (MAX_CHILDREN - len(args)) + ');}')


def keyword_variants(alt, keywords):
    """Copies of alt with each lower_word replaced by lower_word or any of the
    keywords, except alt itself, with the indices that hold a keyword."""
    positions = [i for i, sym in enumerate(alt, 1) if sym.name == LOWER_WORD]
    choices = [LOWER_WORD] + list(keywords)
    for combo in itertools.product(choices, repeat=len(positions)):
        relabel = {p for p, c in zip(positions, combo) if c != LOWER_WORD}
        if relabel:
            variant = list(alt)
            for p, c in zip(positions, combo):
                variant[p - 1] = Sym(c, True)
            yield variant, relabel


def generate_yacc(g, header, source_name):
    out = [f'/* Generated by BNF2LexYacc.py from {source_name}. Do not edit. */\n',
           header, f'%start {g.start}\n']
    out += [f'%token <ival> {t}\n' for t in g.tokens()]
    out.append('%%\n\n')
    for lhs in g.order:
        alts = g.rules[lhs]
        lines = []
        for alt in alts:
            names = ' '.join(s.name for s in alt)
            if lhs == g.start:
                lines.append((names or '/* empty */') + ' {}')
            elif lhs == g.sentence:
                sym = alt[0]
                arg = (f'P_TOKEN("{sym.name} ", $<ival>1)' if sym.is_token
                       else '$<pval>$')
                lines.append(f'{names} {{P_PRINT({arg});}}')
            else:
                lines.append(f'{names} {build_action(lhs, alt)}'.lstrip())
                #----Keywords are also lower_words (the tree says lower_word)
                for variant, relabel in keyword_variants(alt, g.free_keywords):
                    lines.append(' '.join(s.name for s in variant) + ' ' +
                                 build_action(lhs, variant, relabel))
        out.append(f'{lhs:<19} : ' + '\n                    | '.join(lines)
                   + '\n                    ;\n\n')
    return ''.join(out)


#-----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('bnf', help='the SyntaxBNF file')
    parser.add_argument('--lex', required=True, help='flex file to write')
    parser.add_argument('--yacc', required=True, help='yacc file to write')
    here = os.path.dirname(os.path.abspath(__file__))
    parser.add_argument('--lex-header', default=os.path.join(here, 'header.l'))
    parser.add_argument('--yacc-header', default=os.path.join(here, 'header.y'))
    args = parser.parse_args()
    try:
        grammar = Grammar(read_rules(args.bnf), args.bnf)
        source_name = os.path.basename(args.bnf)
        with open(args.lex_header) as f:
            lex_text = generate_lex(grammar, f.read(), source_name)
        with open(args.yacc_header) as f:
            yacc_text = generate_yacc(grammar, f.read(), source_name)
    except (BNFError, OSError) as error:
        sys.exit(f'BNF2LexYacc.py: error: {error}')
    #----Write via temporary files so a failure never leaves half a parser
    for path, text in ((args.lex, lex_text), (args.yacc, yacc_text)):
        with open(path + '.tmp', 'w') as f:
            f.write(text)
    for path in (args.lex, args.yacc):
        os.replace(path + '.tmp', path)


if __name__ == '__main__':
    main()
