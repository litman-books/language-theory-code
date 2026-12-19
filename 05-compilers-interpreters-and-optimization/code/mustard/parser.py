"""parser.py -- tokens in, abstract syntax tree out. (Stages 3-4: Pratt expressions, error recovery.)

The full grammar is in grammar.ebnf. Statements are still parsed by recursive descent,
one method per rule. Expressions now use a PRATT parser (top-down operator precedence,
Vaughan Pratt, 1973), driven by the binding-power tables below instead of one method per
precedence level.

How a Pratt parser works. `expression(min_bp)` parses an operand (the PREFIX step: a
number, a name, a parenthesized expression, or a prefix operator and ITS operand), then
loops: while the next token is an infix operator whose LEFT binding power is at least
min_bp, it consumes the operator and parses the right operand with the operator's RIGHT
binding power. Higher numbers bind tighter.

  * Precedence: in 1 + 2 * 3, the right operand of + is parsed with min_bp 51; * has
    left power 60 >= 51, so it is taken inside: 1 + (2 * 3).
  * Left associativity: right power = left power + 1. In 10 - 3 - 2 the right operand of
    the first - is parsed with min_bp 51; the second - has left power 50 < 51, so it is
    NOT taken inside, and the result is (10 - 3) - 2.
  * Non-associative comparisons: a < b < c is rejected explicitly after a comparison.

Adding an operator is now one row in a table. The tables produce exactly the trees the
stage-2 recursive-descent layers produced; the test suite checks that.

Panic-mode error recovery. When a statement fails to parse, the error is recorded and
`synchronize` skips tokens to a likely statement boundary (the end of the line, a ';', a
statement keyword, or the '}' that closes the current block, skipping over any balanced
{ } on the way). Parsing resumes from there, so one run reports many errors. Cascades
(bogus errors caused by an earlier one) are the price; skipping balanced braces keeps
them rare.

Stage 4 adds optional type annotations (see type_annotation): `let x: Int = 3`,
`fn add(a: Int, b: Int) -> Int { ... }`, and function types `fn(Int, Int) -> Int`.
The parser only records what was written; typecheck.py decides what it means.
"""

from ast_nodes import (
    Assign, Binary, Block, Bool, Call, ExprStmt, FnDecl, FnTypeExpr, If, Let, Logical, Name,
    Nil, Number, Param, Print, Program, Return, String, TypeName, Unary, While,
)
from errors import ErrorList, ParseError
from lexer import tokenize

# --- the binding-power tables -------------------------------------------------------
#            operator: (left bp, right bp, node class)
INFIX = {
    "or": (10, 11, Logical),
    "and": (20, 21, Logical),
    "==": (40, 41, Binary), "!=": (40, 41, Binary),
    "<": (40, 41, Binary), "<=": (40, 41, Binary),
    ">": (40, 41, Binary), ">=": (40, 41, Binary),
    "+": (50, 51, Binary), "-": (50, 51, Binary),
    "*": (60, 61, Binary), "/": (60, 61, Binary), "%": (60, 61, Binary),
}
#            operator: binding power of its operand
PREFIX = {
    "not": 30,  # looser than comparison: not a == b means not (a == b)
    "-": 70,
}
CALL_BP = 80  # a call f(x) is a postfix operator that binds tightest of all

COMPARISON_OPS = ("==", "!=", "<", "<=", ">", ">=")
STATEMENT_KEYWORDS = {"let", "fn", "if", "while", "return", "print"}
MAX_ERRORS = 25


def parse(tokens, errors=None):
    """Parse a whole program.

    If `errors` is a list, syntax errors are appended to it and the (partial) tree is
    returned; otherwise any errors are raised together as one ErrorList.
    """
    collected = [] if errors is None else errors
    program = Parser(tokens, collected).program()
    if errors is None and collected:
        raise ErrorList(collected)
    return program


def parse_source(source):
    """Lex and parse, collecting lexical AND syntax errors; raise them all as one ErrorList."""
    errors = []
    program = parse(tokenize(source, errors), errors)
    if errors:
        raise ErrorList(errors)
    return program


def describe(tok):
    """How to name a token in an error message."""
    if tok.kind == "EOF":
        return "the end of the input"
    if tok.kind == "NEWLINE":
        return "the end of the line"
    return f"'{tok.text}'"


class TooManyErrors(Exception):
    pass


class Parser:
    def __init__(self, tokens, errors):
        self.tokens = tokens
        self.pos = 0
        self.errors = errors
        self.block_depth = 0  # how many { } we are inside (fn declarations need 0)
        self.function_depth = 0  # how many function bodies we are inside (return needs 1+)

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

    def check_past_newlines(self, kind):
        """Is the next token that is not a NEWLINE of this kind? (Consumes nothing.)"""
        i = self.pos
        while self.tokens[i].kind == "NEWLINE":
            i += 1
        return self.tokens[i].kind == kind

    # --- error recovery ---------------------------------------------------------
    def statements_until(self, closer):
        """Parse statements up to `closer` (or EOF), recovering from errors in each one."""
        body = []
        self.skip_separators()
        while not self.check(closer, "EOF"):
            start = self.pos
            try:
                body.append(self.statement())
            except ParseError as err:
                self.errors.append(err)
                if len(self.errors) >= MAX_ERRORS:
                    raise TooManyErrors() from None
                self.synchronize(start)
            self.skip_separators()
        return body

    def synchronize(self, start):
        """Panic mode: skip tokens until a place where a new statement can start.

        `start` is where the failed statement began. Stopping at a statement keyword is
        allowed only once we are past it, so recovery always makes progress.
        """
        depth = 0  # braces opened while skipping; skip whole { } groups as a unit
        while not self.check("EOF"):
            kind = self.peek().kind
            if depth == 0:
                if kind in ("NEWLINE", ";"):
                    self.advance()
                    return
                if kind == "}" and self.block_depth > 0:
                    return  # let the enclosing block close normally
                if kind in STATEMENT_KEYWORDS and self.pos > start:
                    return
            if kind == "{":
                depth += 1
            elif kind == "}" and depth > 0:
                depth -= 1
            self.advance()

    # --- statements -------------------------------------------------------------
    def program(self):
        try:
            body = self.statements_until("EOF")
        except TooManyErrors:
            body = []
        return Program(body, line=1, col=1)

    def statement(self):
        kind = self.peek().kind
        # Statements that end with a block need no terminator after the closing brace.
        if kind == "fn":
            return self.fn_declaration()
        if kind == "if":
            return self.if_statement()
        if kind == "while":
            return self.while_statement()
        if kind == "{":
            return self.block()
        if kind == "let":
            stmt = self.let_statement()
        elif kind == "return":
            stmt = self.return_statement()
        elif kind == "print":
            stmt = self.print_statement()
        else:
            stmt = self.assign_or_expression()
        self.end_statement()
        return stmt

    def end_statement(self):
        """A statement ends at a newline, a ';', a closing '}' or the end of the input."""
        if self.match("NEWLINE", ";") or self.check("}", "EOF"):
            return
        raise self.error(f"expected a newline or ';' after the statement, found {describe(self.peek())}")

    def block(self):
        self.skip_newlines()  # allows the brace on the next line: `while x < 3\n{`
        opener = self.expect("{", "'{' to start a block")
        self.block_depth += 1
        try:
            body = self.statements_until("}")
            self.expect("}", f"'}}' to close the block opened at {opener.line}:{opener.col}")
        finally:
            self.block_depth -= 1
        return Block(body, line=opener.line, col=opener.col)

    def let_statement(self):
        keyword = self.advance()
        name = self.expect("IDENT", "a variable name after 'let'")
        annotation = self.type_annotation() if self.match(":") else None
        self.expect("=", f"'=' after 'let {name.text}' (every variable starts with a value)")
        self.skip_newlines()
        return Let(name.text, self.expression(), annotation, line=keyword.line, col=keyword.col)

    def fn_declaration(self):
        keyword = self.advance()
        if self.block_depth > 0:
            raise self.error("functions can only be declared at the top level, not inside a block", keyword)
        name = self.expect("IDENT", "a function name after 'fn'")
        params = self.parameters()
        return_type = self.type_annotation() if self.match("->") else None
        self.function_depth += 1
        try:
            body = self.block()
        finally:
            self.function_depth -= 1
        return FnDecl(name.text, params, body, return_type, line=keyword.line, col=keyword.col)

    def parameters(self):
        self.expect("(", "'(' to start the parameter list")
        params = []
        if not self.check(")"):
            while True:
                tok = self.expect("IDENT", "a parameter name")
                annotation = self.type_annotation() if self.match(":") else None
                params.append(Param(tok.text, annotation, line=tok.line, col=tok.col))
                if not self.match(","):
                    break
        self.expect(")", "')' to end the parameter list")
        return params

    def type_annotation(self):
        """type = IDENT | "fn" "(" [ type { "," type } ] ")" "->" type"""
        tok = self.peek()
        if self.match("fn"):
            self.expect("(", "'(' to start the parameter types of a function type")
            params = []
            if not self.check(")"):
                while True:
                    params.append(self.type_annotation())
                    if not self.match(","):
                        break
            self.expect(")", "')' to end the parameter types")
            self.expect("->", "'->' and a result type (every function type names its result)")
            return FnTypeExpr(params, self.type_annotation(), line=tok.line, col=tok.col)
        name = self.expect("IDENT", "a type such as Int, Float, Bool, Str, Nil, Any or fn(...) -> ...")
        return TypeName(name.text, line=name.line, col=name.col)

    def if_statement(self):
        keyword = self.advance()
        cond = self.expression()
        then = self.block()
        else_ = None
        if self.check_past_newlines("else"):
            self.skip_newlines()
            self.advance()
            else_ = self.if_statement() if self.check("if") else self.block()
        return If(cond, then, else_, line=keyword.line, col=keyword.col)

    def while_statement(self):
        keyword = self.advance()
        cond = self.expression()
        return While(cond, self.block(), line=keyword.line, col=keyword.col)

    def return_statement(self):
        keyword = self.advance()
        if self.function_depth == 0:
            raise self.error("'return' outside a function", keyword)
        value = None
        if not self.check("NEWLINE", ";", "}", "EOF"):
            value = self.expression()
        return Return(value, line=keyword.line, col=keyword.col)

    def print_statement(self):
        keyword = self.advance()
        values = []
        if not self.check("NEWLINE", ";", "}", "EOF"):
            values.append(self.expression())
            while self.match(","):
                self.skip_newlines()
                values.append(self.expression())
        return Print(values, line=keyword.line, col=keyword.col)

    def assign_or_expression(self):
        start = self.peek()
        expr = self.expression()
        if self.check("="):
            equals = self.advance()
            if not isinstance(expr, Name):
                raise self.error("only a variable can be assigned to", equals)
            self.skip_newlines()
            return Assign(expr, self.expression(), line=start.line, col=start.col)
        return ExprStmt(expr, line=start.line, col=start.col)

    # --- expressions: the Pratt loop -------------------------------------------------
    def expression(self, min_bp=0):
        left = self.prefix(min_bp)
        while True:
            kind = self.peek().kind
            if kind == "(" and CALL_BP >= min_bp:
                left = self.call(left)
                continue
            if kind not in INFIX:
                return left
            left_bp, right_bp, node_class = INFIX[kind]
            if left_bp < min_bp:
                return left  # the operator belongs to an enclosing, looser expression
            op = self.advance()
            self.skip_newlines()
            right = self.expression(right_bp)
            left = node_class(kind, left, right, line=op.line, col=op.col)
            if kind in COMPARISON_OPS and self.check(*COMPARISON_OPS):
                raise self.error("comparisons cannot be chained; write 'a < b and b < c'")

    def prefix(self, min_bp):
        """Parse what can START an expression: a literal, a name, ( ... ), or a prefix operator."""
        tok = self.peek()
        kind = tok.kind
        if kind in PREFIX and PREFIX[kind] >= min_bp:
            self.advance()
            operand = self.expression(PREFIX[kind])
            return Unary(kind, operand, line=tok.line, col=tok.col)
        if kind == "NUMBER":
            self.advance()
            return Number(tok.value, line=tok.line, col=tok.col)
        if kind == "STRING":
            self.advance()
            return String(tok.value, line=tok.line, col=tok.col)
        if kind in ("true", "false"):
            self.advance()
            return Bool(kind == "true", line=tok.line, col=tok.col)
        if kind == "nil":
            self.advance()
            return Nil(line=tok.line, col=tok.col)
        if kind == "IDENT":
            self.advance()
            return Name(tok.text, line=tok.line, col=tok.col)
        if kind == "(":
            self.advance()
            inner = self.expression()  # no node for the parentheses: the tree shape says it
            self.expect(")", f"')' to close the '(' at {tok.line}:{tok.col}")
            return inner
        # A prefix operator below min_bp (as in a == not b) cannot start an operand here.
        raise self.error(f"expected an expression, found {describe(tok)}")

    def call(self, callee):
        if not isinstance(callee, Name):
            raise self.error("only a function's name can be called, as in f(x)")
        self.advance()
        args = []
        if not self.check(")"):
            while True:
                args.append(self.expression())
                if not self.match(","):
                    break
        self.expect(")", "')' to end the argument list")
        return Call(callee, args, line=callee.line, col=callee.col)
