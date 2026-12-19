"""lexer.py -- the scanner: characters in, tokens out. (Stages 1-2: written by hand.)

The scanner is the first step of the pipeline

    characters --lexer--> tokens --parser--> tree --interpreter--> value

It walks the source one character at a time and groups characters into TOKENS: the
smallest meaningful pieces, such as the number 12, the operator <=, or the keyword while.
Whitespace and comments are thrown away here, so the parser never has to think about them.

Token kinds. NUMBER, STRING, IDENT, NEWLINE and EOF name a whole class of tokens; every
keyword and operator uses its own text as its kind ("while", "<=", "{"). That keeps the
parser readable: it asks `self.check("<=")` rather than `self.check(TokenKind.LESS_EQUAL)`.

Newlines end statements, so the scanner reports them as NEWLINE tokens, with one
exception borrowed from Python: a newline is dropped when the innermost open bracket is a
( so a long expression can be wrapped inside parentheses. Inside { } newlines are kept,
because a block is a list of statements. The scanner keeps a stack of open brackets.

Stage 2 adds strings, the comparison operators, = { } and the keywords for variables,
control flow and functions.
"""

from dataclasses import dataclass

from errors import LexError


@dataclass(frozen=True)
class Token:
    kind: str  # "NUMBER", "STRING", "IDENT", "NEWLINE", "EOF", or the exact text of a keyword/operator
    text: str  # the characters exactly as written in the source
    value: object  # the number for NUMBER, the decoded text for STRING, otherwise None
    line: int  # where the token starts (both count from 1)
    col: int


KEYWORDS = {
    "print", "let", "fn", "return", "if", "else", "while",
    "true", "false", "nil", "and", "or", "not",
}

# Every operator and punctuation mark. Two-character operators must win over their
# one-character prefixes: MAXIMAL MUNCH, the rule that a token is always as long as it
# can be, so "<=" is one token, not "<" then "=". Sorting longest-first does that.
OPERATORS = [
    "+", "-", "*", "/", "%", "(", ")", ",", ";",
    "==", "!=", "<", "<=", ">", ">=", "=", "{", "}",
]
OPERATORS_LONGEST_FIRST = sorted(OPERATORS, key=len, reverse=True)
OPENERS = {"(", "{"}  # brackets the scanner tracks for the newline rule
CLOSERS = {")", "}"}

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def is_digit(ch):
    return "0" <= ch <= "9"


def is_ident_start(ch):
    # ASCII only, on purpose: the stage-3 regex lexer uses [A-Za-z_] and must agree.
    return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def is_ident_char(ch):
    return is_ident_start(ch) or is_digit(ch)


def tokenize(source):
    """Turn source text into a list of tokens ending with an EOF token."""
    return Scanner(source).scan()


class Scanner:
    def __init__(self, source):
        self.src = source
        self.pos = 0  # index of the next character to read
        self.line = 1
        self.col = 1
        self.tokens = []
        self.brackets = []  # stack of currently open brackets, innermost last

    # --- reading characters -------------------------------------------------
    def peek(self, ahead=0):
        i = self.pos + ahead
        return self.src[i] if i < len(self.src) else ""  # "" means end of input

    def advance(self):
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def add(self, kind, text, value, line, col):
        self.tokens.append(Token(kind, text, value, line, col))

    # --- the main loop: one iteration per token (or per skipped character) ----
    def scan(self):
        while self.pos < len(self.src):
            line, col = self.line, self.col
            ch = self.peek()
            if ch in " \t\r":
                self.advance()
            elif ch == "/" and self.peek(1) == "/":
                while self.peek() not in ("\n", ""):  # a comment runs to the end of the line
                    self.advance()
            elif ch == "\n":
                self.advance()
                if not self.brackets or self.brackets[-1] == "{":
                    self.add("NEWLINE", "\n", None, line, col)
            elif is_digit(ch):
                self.number(line, col)
            elif is_ident_start(ch):
                self.word(line, col)
            elif ch == '"':
                self.string(line, col)
            else:
                self.operator(line, col)
        self.add("EOF", "", None, self.line, self.col)
        return self.tokens

    def number(self, line, col):
        """NUMBER: digits, optionally '.' and more digits. 12 is an Int, 12.5 a Float."""
        start = self.pos
        while is_digit(self.peek()):
            self.advance()
        is_float = self.peek() == "." and is_digit(self.peek(1))
        if is_float:  # only take the '.' when a digit follows it
            self.advance()
            while is_digit(self.peek()):
                self.advance()
        text = self.src[start : self.pos]
        self.add("NUMBER", text, float(text) if is_float else int(text), line, col)

    def word(self, line, col):
        """A word is a keyword if it is in KEYWORDS, otherwise an identifier."""
        start = self.pos
        while is_ident_char(self.peek()):
            self.advance()
        text = self.src[start : self.pos]
        self.add(text if text in KEYWORDS else "IDENT", text, None, line, col)

    def string(self, line, col):
        """STRING: double quotes around anything but a newline; escapes \\n \\t \\" \\\\."""
        start = self.pos
        self.advance()  # the opening quote
        chars = []
        while self.peek() != '"':
            if self.peek() in ("\n", ""):
                raise LexError("unterminated string (strings cannot span lines)", line, col)
            ch = self.advance()
            if ch == "\\":
                esc_line, esc_col = self.line, self.col - 1
                code = self.peek()
                if code in ("\n", ""):
                    continue  # a backslash at the end of the line: the loop reports "unterminated"
                if code not in ESCAPES:
                    raise LexError(f"unknown escape '\\{code}' in string", esc_line, esc_col)
                self.advance()
                ch = ESCAPES[code]
            chars.append(ch)
        self.advance()  # the closing quote
        self.add("STRING", self.src[start : self.pos], "".join(chars), line, col)

    def operator(self, line, col):
        for op in OPERATORS_LONGEST_FIRST:  # maximal munch: try longer operators first
            if self.src.startswith(op, self.pos):
                for _ in op:
                    self.advance()
                if op in OPENERS:
                    self.brackets.append(op)
                elif op in CLOSERS and self.brackets:
                    self.brackets.pop()  # a mismatched bracket is the parser's problem
                self.add(op, op, None, line, col)
                return
        raise LexError(f"unexpected character {self.peek()!r}", line, col)


def format_tokens(tokens):
    """One token per line: position, kind, and the text when it adds information."""
    rows = []
    for tok in tokens:
        where = f"{tok.line}:{tok.col}"
        detail = tok.text if tok.kind in ("NUMBER", "IDENT", "STRING") else ""
        rows.append(f"{where:<8}{tok.kind:<10}{detail}".rstrip())
    return "\n".join(rows)
