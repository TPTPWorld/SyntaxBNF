#!/bin/sh
#----Regression tests for the lex/yacc parser: ./run-tests.sh path/to/parser
#----Each case is one line of input that must parse ("ok") or must not ("bad").
PARSER=${1:-../SyntaxBNF-yl-parser}
pass=0; fail=0
check() {
    printf '%s\n' "$2" | "$PARSER" >/dev/null 2>&1
    case "$1:$?" in
        ok:0|bad:1) pass=$((pass+1)) ;;
        *) fail=$((fail+1)); echo "FAIL (expected $1): $2" ;;
    esac
}
#----Basics
check ok  'fof(a,axiom,p).'
check ok  'cnf(c,axiom,(p(X)|~q(X))).'
check ok  'thf(a,type,p: $i > $o).'
check ok  'tff(a,axiom,$less(-5,+3) & $sum(1.5E-3,-2/3) = 1e5).'
check ok  'fof(a,axiom,p(0,1.0,2/3,-0,1E-2,123.45E+2)).'
check bad 'fof(a,axiom,p)'
check bad 'fof(a,axiom,p(1e)).'
#----Keywords that start a sentence are ordinary words inside one
check ok  'fof(cnf,axiom,cnf(x)).'
check ok  'fof(tcf,axiom,tcf(x)).'
check ok  'fof(tpi,axiom,tpi).'
check ok  'fof(a,axiom,p(include,thf,tff)).'
check ok  'tcf(a,axiom,p).'
check ok  'tpi(a,input,p).'
#----Other keywords are ordinary words outside their constructs
check ok  'fof(a,axiom,p(file)).'
check ok  'fof(file,axiom,p).'
check ok  'fof(a,axiom,inference(x)).'
check ok  'fof(a,axiom,introduced).'
check ok  'fof(a,axiom,p,inference(r,[status(thm)],[b])).'
check ok  "fof(a,axiom,p,file('f.p',a))."
check ok  'fof(a,axiom,p,introduced(definition,[],[])).'
check ok  "include('Axioms/SET001-0.ax')."
#----Every byte is handled
check bad "$(printf 'fof(a,axiom,p\303\251).')"
check bad 'fof(a,axiom,p#).'
echo "$pass passed, $fail failed"
[ $fail -eq 0 ]
