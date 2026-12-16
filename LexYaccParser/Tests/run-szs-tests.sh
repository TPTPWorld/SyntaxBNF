#!/bin/sh
#----Tests for the SZS parsers: ./run-szs-tests.sh directory-with-the-parsers
DIR=${1:-..}
TMP=$(mktemp -d) || exit 2
trap 'rm -rf "$TMP"' EXIT
pass=0; fail=0
ok()  { pass=$((pass+1)); }
bad() { fail=$((fail+1)); echo "FAIL: $1"; }

#----expect parser input expected-output: the whole output must be exactly this
expect() {
    printf '%s\n' "$2" > "$TMP/in.p"
    "$DIR/$1" "$TMP/in.p" > "$TMP/out" 2>&1
    printf '%s\n' "$3" > "$TMP/expected"
    if cmp -s "$TMP/out" "$TMP/expected"; then ok; else
        bad "$1 on '$2'"; echo "  expected:"; sed 's/^/    /' "$TMP/expected"
        echo "  got:"; sed 's/^/    /' "$TMP/out"; fi
}
#----has parser input text: the output must contain this line (fixed string)
has() {
    printf '%s\n' "$2" > "$TMP/in.p"
    "$DIR/$1" "$TMP/in.p" > "$TMP/out" 2>&1
    if grep -qxF -- "$3" "$TMP/out"; then ok; else
        bad "$1 on '$2' has no line '$3'"; sed 's/^/    /' "$TMP/out" | head -5; fi
}

GOOD='fof(a,axiom,p).'
BADIN='fof(a,axiom,a & b => c).'
EXIT='% BNFParser exiting'

#----Status only
expect BNFParser "$GOOD" "% SZS status Success
$EXIT"
expect BNFParser "$BADIN" "% SZS status SyntaxError : syntax error in line 1 at item \"=>\".
$EXIT"
#----A quoted 'syntax error' is not a syntax error
expect BNFParser "fof(a,axiom,p('syntax error'))." "% SZS status Success
$EXIT"

#----Tree, with < and > as they are
has    BNFParserTree "$GOOD" "% SZS status Success"
has    BNFParserTree "$GOOD" "% SZS output start NonLogicalData"
has    BNFParserTree "$GOOD" "0 <annotated_formula>"
has    BNFParserTree "$GOOD" "% SZS output end NonLogicalData"
has    BNFParserTree "$GOOD" "$EXIT"
expect BNFParserTree "$BADIN" "% SZS status SyntaxError : syntax error in line 1 at item \"=>\".
$EXIT"

#----HTML (formulae without annotations used to crash the clickable code)
has    BNFParserDrill "$GOOD" "% SZS status Success"
has    BNFParserDrill "$GOOD" "<HTML>"
has    BNFParserDrill "$GOOD" "<p style=\"font-weight:bold;\">explore:</p>&lt;annotated_formula&gt;<br/><div style=\"margin-left:10px;margin-right:10px;border:1px solid #000000;\">"
has    BNFParserDrill "$GOOD" "</HTML>"
expect BNFParserDrill "$BADIN" "% SZS status SyntaxError : syntax error in line 1 at item \"=>\".
$EXIT"

#----Errors that are not syntax errors
"$DIR/BNFParser" "$TMP/no-such-file" > "$TMP/out" 2>&1
if grep -q '^% SZS status OSError : .*no-such-file: ' "$TMP/out"; then ok; else
    bad "missing file"; cat "$TMP/out"; fi
"$DIR/BNFParser" "$TMP" > "$TMP/out" 2>&1
if grep -q '^% SZS status OSError : .*: Is a directory$' "$TMP/out"; then ok; else
    bad "directory"; cat "$TMP/out"; fi

echo "$pass passed, $fail failed (SZS)"
[ $fail -eq 0 ]
