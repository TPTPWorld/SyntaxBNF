%{
//-----------------------------------------------------------------------------
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
#include <signal.h>
#include <unistd.h>
//-----------------------------------------------------------------------------
int yylex(void);
int yyparse(void);
void yyerror(const char *s);
#if defined(__GNUC__)
void tptp_fatal(const char *message) __attribute__((noreturn));
#else
void tptp_fatal(const char *message);
#endif
//-----------------------------------------------------------------------------
//----Compile with -DP_VERBOSE=1 for verbose output.
#ifndef P_VERBOSE
#  define P_VERBOSE 0
#endif
int verbose = P_VERBOSE;

#define YYMAXDEPTH 1000000

//----Compile with -DP_SZS=1, 2, or 3 for output in the SZS style of SystemOnTPTP,
//----as the BNFParser, BNFParserTree, and BNFParserDrill scripts used to make:
//----a status line (% SZS status Success, or SyntaxError with the message),
//----then on success the parse tree, then "% BNFParser exiting".
//----    1  status only
//----    2  the tree between SZS NonLogicalData lines; use with P_VERBOSE=1
//----    3  the tree between <HTML> and </HTML>; use with the clickable UserProcs
#ifndef P_SZS
#  define P_SZS 0
#endif
#define P_SZS_STATUS 1
#define P_SZS_TREE   2
#define P_SZS_HTML   3

//----The first error message from yacc, e.g., "syntax error in line 3 at ...".
static char* pErrorMessage = NULL;
//----The input file name, for messages.
static const char* pInputName = "standard input";

//----To use your own tree procedures, compile with -DP_USERPROC_FILE='"file.c"'
//----(or, as before, with -DP_USERPROC=1 to #include p_user_proc.c). The file
//----should #define P_ACT, P_BUILD, P_TOKEN, P_PRINT to different procedures
//----from those below, and supply code.
#if defined(P_USERPROC_FILE)
#  include P_USERPROC_FILE
#elif defined(P_USERPROC)
#  include "p_user_proc.c"
#else
#  define P_ACT(ss) if(verbose)printf("%7d %s\n",yylineno,ss);
#  define P_BUILD(sym,A,B,C,D,E,F,G,H,I,J) pBuildTree(sym,A,B,C,D,E,F,G,H,I,J)
#  define P_TOKEN(tok,symbolIndex) pToken(tok,symbolIndex)
#  define P_PRINT(ss) if(verbose){printf("\n\n");pPrintTree(ss,0);}
#endif

extern int yylineno;
extern int yychar;
extern char yytext[];
extern FILE *yyin;

extern int tptp_store_size;
extern char* tptp_lval[];

//----P_BUILD gives a node at most 10 children, plus the NULL terminator.
#define MAX_CHILDREN 10
typedef struct pTreeNode * pTree;
struct pTreeNode {
    char* symbol;
    int symbolIndex;
    pTree children[MAX_CHILDREN+1];
};
//-----------------------------------------------------------------------------
void yyerror(const char *s) {

    size_t length;

    if (P_SZS == 0) {
        fprintf( stderr, "%s in line %d at item \"%s\".\n", s, yylineno, yytext);
    }
    if (pErrorMessage == NULL) {
        length = strlen(s) + strlen(yytext) + 64;
        if ((pErrorMessage = (char*)malloc(length)) != NULL) {
            snprintf(pErrorMessage, length, "%s in line %d at item \"%s\".", s,
yylineno, yytext);
        }
    }
}
//-----------------------------------------------------------------------------
pTree pBuildTree(char* symbol,pTree A,pTree B,pTree C,pTree D,pTree E,pTree F,
pTree G, pTree H, pTree I, pTree J) {

    pTree ss = (pTree)calloc(1,sizeof(struct pTreeNode));

    if (ss == NULL) {
        tptp_fatal("Out of memory building the parse tree.");
    }
    ss->symbol = symbol;
    ss->symbolIndex = -1;
    ss->children[0] = A;
    ss->children[1] = B;
    ss->children[2] = C;
    ss->children[3] = D;
    ss->children[4] = E;
    ss->children[5] = F;
    ss->children[6] = G;
    ss->children[7] = H;
    ss->children[8] = I;
    ss->children[9] = J;
    ss->children[10] = NULL;

    return ss;
}
//-----------------------------------------------------------------------------
pTree pToken(char* token, int symbolIndex) {

    pTree ss;
    char* symbol = tptp_lval[symbolIndex];
    size_t length = strlen(token) + strlen(symbol) + 1;
    char* safeSym = (char*)malloc(length);

    if (safeSym == NULL) {
        tptp_fatal("Out of memory building the parse tree.");
    }
    snprintf(safeSym, length, "%s%s", token, symbol);
    ss = pBuildTree(safeSym,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
    ss->symbolIndex = symbolIndex;

    return ss;
}
//-----------------------------------------------------------------------------
void pPrintComments(int start, int depth) {

    int d, j;
    char c1[4] = "%", c2[4] = "/*";

    j = start;
    while (tptp_lval[j] != NULL && (tptp_lval[j][0]==c1[0] ||
(tptp_lval[j][0]==c2[0] && tptp_lval[j][1]==c2[1]))) {
        for (d=0; d<depth-1; d++) {
            printf("| ");
        }
        printf("%1d ",depth % 10);
        printf("%s\n",tptp_lval[j]);
        j = (j+1)%tptp_store_size;
    }
    return;
}
//-----------------------------------------------------------------------------
void pPrintTree(pTree ss, int depth) {

//----pPrintIdx is where to find top-level comments to print before a sentence.
//----yywrap() gets those after last sentence.
    static int pPrintIdx = 0;
    int i, d;

    if (pPrintIdx >= 0) {
        pPrintComments(pPrintIdx, 0);
        pPrintIdx = -1;
    }
    if (ss == NULL) {
        return;
    }
    for (d = 0; d < depth-1; d++) {
        printf("| ");
    }
    printf("%1d ",depth % 10);
    if (ss->children[0] == NULL) {
        printf("%s\n", ss->symbol);
    } else {
        printf("<%s>\n", ss->symbol);
    }
    if (strcmp(ss->symbol, "PERIOD .") == 0) {
        pPrintIdx = (ss->symbolIndex+1) % tptp_store_size;
    }
    if (ss->symbolIndex >= 0) {
        pPrintComments((ss->symbolIndex+1) % tptp_store_size, depth);
    }
    i = 0;
    while(ss->children[i] != NULL) {
        pPrintTree(ss->children[i],depth+1);
        i++;
    }
    return;
}
//-----------------------------------------------------------------------------
int yywrap(void) {

    P_PRINT(NULL);
    return 1;
}
//-----------------------------------------------------------------------------
#if P_SZS
//-----------------------------------------------------------------------------
//----SZS mode. Output made while parsing (the tree) goes to a temporary file,
//----so that the status line can come first. pRealStdout is the real stdout
//----while that is happening, and -1 otherwise.
static FILE* pCapture = NULL;
static volatile int pRealStdout = -1;
static volatile sig_atomic_t pStatusDone = 0;
static const char* const pExitLine = "% BNFParser exiting\n";
//-----------------------------------------------------------------------------
static void pRestoreStdout(void) {

    if (pRealStdout >= 0) {
        fflush(stdout);
        dup2(pRealStdout, STDOUT_FILENO);
        close(pRealStdout);
        pRealStdout = -1;
    }
}
//-----------------------------------------------------------------------------
//----Print the status line, e.g., "% SZS status SyntaxError : message".
static void pPrintSZSStatus(const char* status, const char* message) {

    pRestoreStdout();
    printf("%% SZS status %s", status);
    if (message != NULL) {
        fputs(" : ", stdout);
        fputs(message, stdout);
    }
    putchar('\n');
    fflush(stdout);
    pStatusDone = 1;
}
//-----------------------------------------------------------------------------
//----Report a failure that stops the parse, and exit.
static void pStopSZS(const char* status, const char* message, int exitStatus) {

    pPrintSZSStatus(status, message);
    fputs(pExitLine, stdout);
    exit(exitStatus);
}
//-----------------------------------------------------------------------------
//----Only async-signal-safe calls here.
static void pWriteAll(int fd, const char* text) {

    size_t length = strlen(text);
    ssize_t written;

    while (length > 0 && (written = write(fd, text, length)) > 0) {
        text += written;
        length -= (size_t)written;
    }
}
//-----------------------------------------------------------------------------
//----On a crash report an Error; on an interrupt or a time limit just say
//----that the parser is exiting, as the scripts did. Then die of the signal.
static void pSignalHandler(int signalNumber) {

    int fd = pRealStdout >= 0 ? pRealStdout : STDOUT_FILENO;
    char message[80] = "% SZS status Error : The parser crashed with signal ";
    char digits[12];
    int n = 0, i, end;

    if (!pStatusDone && signalNumber != SIGINT && signalNumber != SIGTERM &&
signalNumber != SIGHUP && signalNumber != SIGXCPU) {
        do {
            digits[n++] = '0' + signalNumber % 10;
            signalNumber /= 10;
        } while (signalNumber > 0 && n < 10);
        end = strlen(message);
        for (i = n-1; i >= 0; i--) {
            message[end++] = digits[i];
        }
        message[end++] = '.';
        message[end++] = '\n';
        message[end] = '\0';
        pWriteAll(fd, message);
    }
    pWriteAll(fd, pExitLine);
    pStatusDone = 1;
}
//-----------------------------------------------------------------------------
static void pSignalAndDie(int signalNumber) {

    pSignalHandler(signalNumber);
    signal(signalNumber, SIG_DFL);
    raise(signalNumber);
}
//-----------------------------------------------------------------------------
static void pInstallSignalHandlers(void) {

    int signals[] = {SIGINT, SIGTERM, SIGHUP, SIGXCPU, SIGSEGV, SIGBUS, SIGFPE,
SIGILL, SIGABRT};
    size_t i;

    for (i = 0; i < sizeof(signals)/sizeof(signals[0]); i++) {
        signal(signals[i], pSignalAndDie);
    }
}
#endif
//-----------------------------------------------------------------------------
//----Lexer and memory failures, e.g., a token longer than YYLMAX.
void tptp_fatal(const char *message) {

    const char* status = "ResourceOut";
    char buffer[1024];

//----A read error, e.g., the input is a directory
    if (strstr(message, "input in flex scanner failed") != NULL) {
        status = "OSError";
        snprintf(buffer, sizeof(buffer), "%s: %s", pInputName, strerror(errno));
        message = buffer;
    } else if (strstr(message, "internal error") != NULL) {
        status = "Error";
    }
#if P_SZS
    pStopSZS(status, message, 2);
#else
    (void)status;
    fprintf(stderr, "%s\n", message);
#endif
    exit(2);
}
//-----------------------------------------------------------------------------
//----Parse the file named on the command line, or stdin if none (or "-").
//----Exit status: 0 the input parsed, 1 it did not, 2 a usage or I/O error.
//----In SZS mode, as the scripts did, other arguments are ignored, and the
//----exit status is 0 when the status is Success or SyntaxError.
//----Compile with -DP_NO_MAIN to supply your own main().
#ifndef P_NO_MAIN
int main(int argc, char *argv[]) {

#if P_SZS
    int result;
    char buffer[65536];
    size_t length;
    int capture;

    if (argc >= 2 && strcmp(argv[1], "-") != 0 &&
(yyin = fopen(pInputName = argv[1], "r")) == NULL) {
        snprintf(buffer, sizeof(buffer), "%s: %s", argv[1], strerror(errno));
        pStopSZS("OSError", buffer, 2);
    }
    pInstallSignalHandlers();
//----The tree goes to a temporary file until the parse is finished.
    fflush(stdout);
    if ((pCapture = tmpfile()) == NULL ||
(capture = dup(STDOUT_FILENO)) < 0 ||
dup2(fileno(pCapture), STDOUT_FILENO) < 0) {
        snprintf(buffer, sizeof(buffer), "Cannot make a temporary file: %s",
strerror(errno));
        pStopSZS("OSError", buffer, 2);
    }
    pRealStdout = capture;
    result = yyparse();
    pRestoreStdout();

    if (result != 0) {
        if (pErrorMessage != NULL && strstr(pErrorMessage, "syntax error") != NULL) {
            pStopSZS("SyntaxError", pErrorMessage, 0);
        }
        pStopSZS("ResourceOut", pErrorMessage != NULL ? pErrorMessage :
"The parser stopped.", 2);
    }
    pPrintSZSStatus("Success", NULL);
    if (P_SZS == P_SZS_TREE) {
        puts("% SZS output start NonLogicalData");
    } else if (P_SZS == P_SZS_HTML) {
        puts("<HTML>");
    }
    if (P_SZS != P_SZS_STATUS) {
        rewind(pCapture);
        while ((length = fread(buffer, 1, sizeof(buffer), pCapture)) > 0) {
            fwrite(buffer, 1, length, stdout);
        }
    }
    if (P_SZS == P_SZS_TREE) {
        puts("% SZS output end NonLogicalData");
    } else if (P_SZS == P_SZS_HTML) {
        puts("</HTML>");
    }
    fputs(pExitLine, stdout);
    return 0;
#else
    if (argc > 2) {
        fprintf(stderr, "Usage: %s [file]\n", argv[0]);
        return 2;
    }
    if (argc == 2 && strcmp(argv[1], "-") != 0) {
        if ((yyin = fopen(pInputName = argv[1], "r")) == NULL) {
            perror(argv[1]);
            return 2;
        }
    }
    return yyparse() == 0 ? 0 : 1;
#endif
}
#endif
//-----------------------------------------------------------------------------
%}

%union {int ival; double dval; char* sval; void* pval;}
