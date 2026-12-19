"""parser.py -- tokens in, abstract syntax tree out. (Stage 1: recursive descent.)

RECURSIVE DESCENT means one Python method per grammar rule, and the methods call each
other the way the rules mention each other. Read the grammar and the methods side by side:

    program        = { statement } EOF
    statement      = ( print_stmt | expression ) end
    print_stmt     = "print" [ expression { "," expression } ]
    end            = NEWLINE | ";" | (before EOF)
    expression     = additive
    additive       = multiplicative { ( "+" | "-" ) multiplicative }
    multiplicative = unary { ( "*" | "/" | "%" ) unary }
    unary          = "-" unary | primary
    primary        = NUMBER | "(" expression ")"

PRECEDENCE comes from the layering: multiplicative sits below additive, so * grabs its
operands first and 1 + 2 * 3 means 1 + (2 * 3). LEFT ASSOCIATIVITY comes from the loops:
10 - 3 - 2 builds ((10 - 3) - 2) because each new operator takes the tree built so far as
its left child.

Newlines end statements, but a newline right after a binary operator or a comma is
skipped, so you can break a long line after an operator:

    print 1 +
          2
"""

from ast_nodes import Binary, ExprStmt, Number, Print, Program, Unary
from errors import ParseError


def parse(tokens):
    """Parse a whole program. Raises ParseError at the first mistake."""
    return Parser(tokens).program()


def describe(tok):
    """How to name a token in an error message."""
    if tok.kind == "EOF":
        return "the end of the input"
    if tok.kind == "NEWLINE":
        return "the end of the line"
    return f"'{tok.text}'"


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    # --- looking at tokens ------------------------------------------------------
    def peek(self):
        return self.tokens[self.pos]

    def check(self, *kinds):
        return self.peek().kind in kinds

    def advance(self):
        tok = self.tokens[self.pos]
        if tok.kind != "EOF":  # never walk off the end
            self.pos += 1
        return tok

    def match(self, *kinds):
        """Consume the next token if it is one of `kinds`; return it, or None."""
        if self.check(*kinds):
            return self.advance()
        return None

    def expect(self, kind, what):
        """Consume a token of the given kind or report what was expected instead."""
        if self.check(kind):
            return self.advance()
        raise self.error(f"expected {what}, found {describe(self.peek())}")

    def error(self, message, tok=None):
        tok = tok or self.peek()
        return ParseError(message, tok.line, tok.col)

    def skip_newlines(self):
        while self.match("NEWLINE"):
            pass

    def skip_separators(self):
        """Blank lines and stray semicolons between statements mean nothing."""
        while self.match("NEWLINE", ";"):
            pass

    # --- statements -------------------------------------------------------------
    def program(self):
        body = []
        self.skip_separators()
        while not self.check("EOF"):
            body.append(self.statement())
            self.skip_separators()
        return Program(body, line=1, col=1)

    def statement(self):
        if self.check("print"):
            stmt = self.print_statement()
        else:
            start = self.peek()
            stmt = ExprStmt(self.expression(), line=start.line, col=start.col)
        self.end_statement()
        return stmt

    def end_statement(self):
        """A statement ends at a newline, a ';', or the end of the input."""
        if self.match("NEWLINE", ";") or self.check("EOF"):
            return
        raise self.error(f"expected a newline or ';' after the statement, found {describe(self.peek())}")

    def print_statement(self):
        keyword = self.advance()
        values = []
        if not self.check("NEWLINE", ";", "EOF"):
            values.append(self.expression())
            while self.match(","):
                self.skip_newlines()
                values.append(self.expression())
        return Print(values, line=keyword.line, col=keyword.col)

    # --- expressions, loosest-binding first ---------------------------------------
    def expression(self):
        return self.additive()

    def additive(self):
        left = self.multiplicative()
        while self.check("+", "-"):
            op = self.advance()
            self.skip_newlines()
            left = Binary(op.kind, left, self.multiplicative(), line=op.line, col=op.col)
        return left

    def multiplicative(self):
        left = self.unary()
        while self.check("*", "/", "%"):
            op = self.advance()
            self.skip_newlines()
            left = Binary(op.kind, left, self.unary(), line=op.line, col=op.col)
        return left

    def unary(self):
        if self.check("-"):
            op = self.advance()
            return Unary("-", self.unary(), line=op.line, col=op.col)
        return self.primary()

    def primary(self):
        tok = self.peek()
        if tok.kind == "NUMBER":
            self.advance()
            return Number(tok.value, line=tok.line, col=tok.col)
        if tok.kind == "(":
            self.advance()
            inner = self.expression()  # no node for the parentheses: the tree shape says it
            self.expect(")", f"')' to close the '(' at {tok.line}:{tok.col}")
            return inner
        raise self.error(f"expected an expression, found {describe(tok)}")
