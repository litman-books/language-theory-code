"""errors.py -- every error Mustard reports, and where it happened.

A language is only as friendly as its error messages. Every Mustard error carries the
line and column where the problem was found (both count from 1), and `format_error`
prints the offending source line with a caret under the spot, the way Rust, Elm and
Clang do:

    hello.mus:2:11: runtime error: division by zero
      2 | print 10 / (5 - 5)
        |          ^

Errors are ordinary Python exceptions, so any stage of the pipeline can raise one and the
command line catches them all in one place. The `kind` tells the reader WHICH stage
complained, which is itself a lesson: a lexical error, a syntax error and a runtime error
are found at different times by different parts of the implementation.
"""


class MustardError(Exception):
    """A problem in the user's Mustard program (never a bug in Mustard itself)."""

    kind = "error"

    def __init__(self, message, line=0, col=0):
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col

    def at(self, line, col):
        """Fill in the position if nobody has yet, and return self (so `raise err.at(...)` reads well).

        Helpers such as values.binary_op do not know where in the program they were called
        from. They raise without a position, and the evaluator, which knows which node it was
        evaluating, fills the position in on the way out.
        """
        if not self.line:
            self.line, self.col = line, col
        return self


class LexError(MustardError):
    """The scanner met characters that do not form any token."""

    kind = "lexical error"


class ParseError(MustardError):
    """The tokens do not fit the grammar."""

    kind = "syntax error"


class MustardRuntimeError(MustardError):
    """The program was well formed but did something impossible while running (1 / 0)."""

    kind = "runtime error"


class ErrorList(MustardError):
    """Several errors found in one pass (stage 3 on: panic-mode recovery reports them all).

    It behaves like its first error (message, line, column, kind), so code that only
    wants one error still works, and `errors` holds every one of them in source order.
    """

    def __init__(self, errors):
        errors = sorted(errors, key=lambda e: (e.line, e.col))
        first = errors[0]
        super().__init__(first.message, first.line, first.col)
        self.kind = first.kind
        self.errors = errors


def format_error(err, source=None, filename="<input>"):
    """Render an error as 'file:line:col: kind: message' plus the source line and a caret."""
    if isinstance(err, ErrorList):
        parts = [format_error(e, source, filename) for e in err.errors]
        if len(err.errors) > 1:
            parts.append(f"{len(err.errors)} errors")
        return "\n".join(parts)
    head = f"{filename}:{err.line}:{err.col}: {err.kind}: {err.message}"
    if source is None or err.line < 1:
        return head
    lines = source.splitlines()
    if err.line > len(lines):
        return head
    text = lines[err.line - 1]
    # Copy tabs from the source line so the caret lines up under tab-indented code.
    pad = "".join("\t" if ch == "\t" else " " for ch in text[: max(err.col - 1, 0)])
    gutter = str(err.line)
    return f"{head}\n  {gutter} | {text}\n  {' ' * len(gutter)} | {pad}^"
