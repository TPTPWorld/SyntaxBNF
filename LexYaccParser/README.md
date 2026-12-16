# Lex/yacc parsers for the TPTP language

The parsers are generated from a SyntaxBNF file:

    make BNF=../SyntaxBNF-v10.0.0.1      # or, from the top level: make lexyacc_parser BNF=...
    make check                           # regression tests (also of the SZS parsers)

The BNF file is remembered, so later runs of `make` (or `make check`) without
`BNF=` use the same one, and giving a different `BNF=` rebuilds everything.

Requirements: Python 3 (standard library only), flex, a yacc (GNU Bison, in
native or `-y` mode, or Berkeley yacc), and a C compiler. Tools can be chosen on
the command line, e.g. `make YACC=byacc` or `make YACC="bison -y" CC=clang`.

## Parsers

| Program                         | Output                                         |
|---------------------------------|------------------------------------------------|
| `SyntaxBNF-yl-parser`           | Exit status only                               |
| `SyntaxBNF-yl-parser-verbose`   | Parse trees                                    |
| `SyntaxBNF-yl-parser-double`    | Parse trees via `UserProcs/doublefeature.c`    |
| `SyntaxBNF-yl-parser-clickable` | Parse trees via `UserProcs/clickable.c`        |

Each reads the file named as its argument, or stdin if there is none (or it is
`-`). The exit status is 0 if the input parsed, 1 if it did not, and 2 for a
usage or I/O error. Syntax errors are reported on stderr with the line number.

## SZS parsers for SystemOnTPTP

`BNFParser`, `BNFParserTree` and `BNFParserDrill` are the same parsers with the
output that the shell scripts of those names used to make, so they can be
deployed directly (e.g., by a symlink in place of each script):

    % SZS status Success                       (or SyntaxError : the message)
    ...                                        (the tree, on success)
    % BNFParser exiting

| Program          | After a Success status line                                   |
|------------------|---------------------------------------------------------------|
| `BNFParser`      | Nothing                                                       |
| `BNFParserTree`  | The verbose tree between `% SZS output start/end NonLogicalData` lines |
| `BNFParserDrill` | The clickable tree between `<HTML>` and `</HTML>` lines       |

As with the scripts, they read the file named as the first argument (or stdin),
ignore other arguments, and exit with status 0 after `Success` or
`SyntaxError`. Other statuses, with exit status 2: `OSError` (the file cannot be
read), `ResourceOut` (the input nests too deeply, has a token longer than
`YYLMAX`, or memory runs out), and `Error` with the signal number if the parser
crashes. On SIGINT, SIGTERM, SIGHUP or SIGXCPU only the exiting line is printed.

To make other SZS variants, compile with `-DP_SZS=1` (status only), `2` (tree
style) or `3` (HTML style); see `Generator/header.y`.

## How it works

`Generator/BNF2LexYacc.py` reads the BNF and writes `SyntaxBNF.l` and
`SyntaxBNF.y`. `::-` rules become lex tokens, `:::` rules become lex
definitions, `::=` rules become yacc rules, and `:==` rules are ignored. The C
code at the top of each file comes from `Generator/header.l` and
`Generator/header.y`.

* Repetition is supported in two forms: the first rule `<S> ::= <X>*`, and
  lists `<A> ::= <B><C>*` with `<C> ::= <separator><B>`.
* Keywords that start an annotated formula (`thf`, `tff`, `tcf`, `fof`, `cnf`,
  `tpi`, `include`, ..., found from the grammar) are keywords only at the start
  of a sentence. The others (`file`, `inference`, `introduced`, ...) are also
  accepted wherever a `<lower_word>` is, and appear in trees as `lower_word`.
* Anything in the BNF that the generator does not understand is reported as an
  error with its line number. The build also stops on any flex warning (such as
  "rule cannot be matched") and on yacc conflicts; use `ALLOW_CONFLICTS=1` to
  accept conflicts deliberately.

## Your own tree procedures

Compile with `-DP_USERPROC_FILE='"path/file.c"'` (as the `-double` and
`-clickable` targets do), or with `-DP_USERPROC=1` and a `p_user_proc.c`. The
file defines the macros `P_ACT`, `P_BUILD` (a symbol and up to 10 children),
`P_TOKEN` and `P_PRINT`, and can use `yytext` (a `char` array), `yylineno`,
`yychar`, `verbose`, `tptp_lval` and `tptp_store_size`. Compile with
`-DP_NO_MAIN` to supply your own `main()`.
