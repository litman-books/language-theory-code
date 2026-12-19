"""lexer.py -- characters in, tokens out. (Stages 3-7: table-driven, from regular expressions.)

Stages 1 and 2 scanned by hand, one `if` per kind of character. This lexer is DATA
instead: TOKEN_TABLE below lists every token kind with the regular expression that
describes it, and one small loop does the rest. To add an operator you add a row; the
loop never changes. Lexer generators such as lex and flex work the same way, except
they compile the whole table into one DFA (see regex_to_dfa.py for how).

At each position the loop tries EVERY pattern and keeps the longest match:

  * MAXIMAL MUNCH. "<=" is one token, not "<" then "=", because "<=" matches more
    characters; "//" starts a comment rather than being a division; 12.5 is one NUMBER.
  * TIES go to the row that comes first in the table.
  * KEYWORDS are not rows of their own. A word is matched by IDENT and then looked up in
    KEYWORDS. That is the standard approach because it gets "letter" right (an IDENT,
    not the keyword let followed by "ter") with no special ordering tricks, and because
    the list of reserved words stays in one obvious place.

Error recovery. When nothing matches, the lexer records an error, skips one character,
and carries on, so one stray character does not hide the errors after it. Pass a list as
`errors` to collect them; without it the first error is raised (the stage-2 behaviour).

The newline rule: a NEWLINE is dropped when the innermost open bracket is a ( or a [,
and kept inside { }.

Stage 4 adds two rows for type annotations: ":" (let x: Int) and "->" (fn f() -> Int).
Maximal munch keeps "->" from being read as "-" then ">".

Stage 6 adds "[" "]" (lists and indexing), "." (record fields) and "=>" (the short form
of an anonymous function, fn(x) => x * 2). Newlines inside [ ] are dropped, like ( ).

Stage 7 adds the keyword `macro` and the token "!" (a macro call is written name!(...)).
Maximal munch keeps "!=" whole. The loop is now reusable: tokenize() takes the table and
the keyword set as parameters, and fsm.py lexes a different language with the same loop
and a different table.
"""

import re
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
    "true", "false", "nil", "and", "or", "not", "macro",
}

# (kind, regular expression). Kinds in SKIPPED are matched and then thrown away.
TOKEN_TABLE = [
    ("SPACE", r"[ \t\r]+"),
    ("COMMENT", r"//[^\n]*"),
    ("NEWLINE", r"\n"),
    ("NUMBER", r"[0-9]+(\.[0-9]+)?"),
    ("STRING", r'"([^"\\\n]|\\[^\n])*"'),
    ("UNTERMINATED", r'"([^"\\\n]|\\[^\n])*'),  # loses to STRING whenever the quote closes
    ("IDENT", r"[A-Za-z_][A-Za-z0-9_]*"),
    ("==", r"=="), ("!=", r"!="), ("<=", r"<="), (">=", r">="),
    ("<", r"<"), (">", r">"), ("=", r"="),
    ("+", r"\+"), ("-", r"-"), ("*", r"\*"), ("/", r"/"), ("%", r"%"),
    ("(", r"\("), (")", r"\)"), ("{", r"\{"), ("}", r"\}"), (",", r","), (";", r";"),
    (":", r":"), ("->", r"->"),
    ("[", r"\["), ("]", r"\]"), (".", r"\."), ("=>", r"=>"),
    ("!", r"!"),
]
SKIPPED = {"SPACE", "COMMENT"}


def compile_table(table):
    """Compile the regular expressions of a token table once, up front."""
    return [(kind, re.compile(pattern)) for kind, pattern in table]


COMPILED_TABLE = compile_table(TOKEN_TABLE)

OPENERS = {"(", "[", "{"}  # brackets tracked for the newline rule
CLOSERS = {")", "]", "}"}
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def tokenize(source, errors=None, table=COMPILED_TABLE, keywords=KEYWORDS):
    """Turn source text into a list of tokens ending with an EOF token.

    If `errors` is a list, lexical errors are appended to it and scanning continues;
    otherwise the first one is raised. `table` and `keywords` default to Mustard's; another
    language passes its own (see fsm.py).
    """
    tokens = []
    brackets = []  # stack of open brackets, innermost last
    pos, line, line_start = 0, 1, 0  # line_start: index where the current line begins
    while pos < len(source):
        col = pos - line_start + 1
        kind, text = longest_match(source, pos, table)
        try:
            if kind is None:
                raise LexError(f"unexpected character {source[pos]!r}", line, col)
            if kind == "UNTERMINATED":
                raise LexError("unterminated string (strings cannot span lines)", line, col)
        except LexError as err:
            if errors is None:
                raise
            errors.append(err)
            pos += 1  # skip one character and keep going
            continue
        pos += len(text)
        if kind in SKIPPED:
            continue
        if kind == "NEWLINE":
            if not brackets or brackets[-1] == "{":
                tokens.append(Token("NEWLINE", text, None, line, col))
            line, line_start = line + 1, pos
            continue
        value = None
        if kind == "IDENT" and text in keywords:
            kind = text
        elif kind == "NUMBER":
            value = float(text) if "." in text else int(text)
        elif kind == "STRING":
            value = decode_string(text, line, col, errors)
        elif kind in OPENERS:
            brackets.append(kind)
        elif kind in CLOSERS and brackets:
            brackets.pop()  # a mismatched bracket is the parser's problem
        tokens.append(Token(kind, text, value, line, col))
    tokens.append(Token("EOF", "", None, line, len(source) - line_start + 1))
    return tokens


def longest_match(source, pos, table=COMPILED_TABLE):
    """Try every row of the table at `pos`; return (kind, text) of the longest match."""
    best_kind, best_text = None, ""
    for kind, regex in table:
        m = regex.match(source, pos)
        if m and len(m.group()) > len(best_text):  # strictly longer: ties keep the earlier row
            best_kind, best_text = kind, m.group()
    return best_kind, best_text


def decode_string(text, line, col, errors):
    """Turn the source text of a string literal (quotes included) into its value."""
    out, i = [], 1
    while i < len(text) - 1:
        ch = text[i]
        if ch == "\\":
            code = text[i + 1]
            if code not in ESCAPES:
                err = LexError(f"unknown escape '\\{code}' in string", line, col + i)
                if errors is None:
                    raise err
                errors.append(err)
            out.append(ESCAPES.get(code, code))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def format_tokens(tokens):
    """One token per line: position, kind, and the text when it adds information."""
    rows = []
    for tok in tokens:
        where = f"{tok.line}:{tok.col}"
        detail = tok.text if tok.kind in ("NUMBER", "IDENT", "STRING") else ""
        rows.append(f"{where:<8}{tok.kind:<10}{detail}".rstrip())
    return "\n".join(rows)
