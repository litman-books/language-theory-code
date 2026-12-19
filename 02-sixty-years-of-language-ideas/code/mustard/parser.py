"""parser.py -- tokens in, abstract syntax tree out. (Stages 1-2: recursive descent.)

RECURSIVE DESCENT means one Python method per grammar rule, and the methods call each
other the way the rules mention each other. Read the grammar and the methods side by side:

    program        = { statement } EOF
    statement      = let_stmt | fn_decl | if_stmt | while_stmt | block
                   | return_stmt | print_stmt | assign_or_expr
    let_stmt       = "let" IDENT "=" expression end
    fn_decl        = "fn" IDENT "(" [ param { "," param } ] ")" block      (top level only)
    param          = IDENT
    if_stmt        = "if" expression block [ "else" ( if_stmt | block ) ]
    while_stmt     = "while" expression block
    block          = "{" { statement } "}"
    return_stmt    = "return" [ expression ] end                         (inside a function)
    print_stmt     = "print" [ expression { "," expression } ] end
    assign_or_expr = expression [ "=" expression ] end                   (target: a name)
    end            = NEWLINE | ";" | (before "}" or EOF)

    expression     = or_expr
    or_expr        = and_expr { "or" and_expr }
    and_expr       = not_expr { "and" not_expr }
    not_expr       = "not" not_expr | comparison
    comparison     = additive [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) additive ]
    additive       = multiplicative { ( "+" | "-" ) multiplicative }
    multiplicative = unary { ( "*" | "/" | "%" ) unary }
    unary          = "-" unary | call
    call           = primary [ "(" [ expression { "," expression } ] ")" ]   (callee: a name)
    primary        = NUMBER | STRING | "true" | "false" | "nil" | IDENT | "(" expression ")"

PRECEDENCE comes from the layering: each rule's operands are the rule below it, so the
lower a rule sits, the tighter its operator binds, and 1 + 2 * 3 means 1 + (2 * 3).
LEFT ASSOCIATIVITY comes from the { } loops: 10 - 3 - 2 builds ((10 - 3) - 2).
Comparisons use [ ] instead of { }: they are NON-associative, so a < b < c is a syntax
error rather than the surprising (a < b) < c.

Newlines end statements, but a newline right after a binary operator, '=' or ',' is
skipped, so you can break a long line after an operator. `else` may begin the line after
the closing brace.
"""

from ast_nodes import (
    Assign, Binary, Block, Bool, Call, ExprStmt, FnDecl, If, Let, Logical, Name, Nil,
    Number, Param, Print, Program, Return, String, Unary, While,
)
from errors import ParseError

COMPARISON_OPS = ("==", "!=", "<", "<=", ">", ">=")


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

    # --- statements -------------------------------------------------------------
    def program(self):
        body = []
        self.skip_separators()
        while not self.check("EOF"):
            body.append(self.statement())
            self.skip_separators()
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
        body = []
        self.skip_separators()
        while not self.check("}", "EOF"):
            body.append(self.statement())
            self.skip_separators()
        self.expect("}", f"'}}' to close the block opened at {opener.line}:{opener.col}")
        self.block_depth -= 1
        return Block(body, line=opener.line, col=opener.col)

    def let_statement(self):
        keyword = self.advance()
        name = self.expect("IDENT", "a variable name after 'let'")
        self.expect("=", f"'=' after 'let {name.text}' (every variable starts with a value)")
        self.skip_newlines()
        return Let(name.text, self.expression(), line=keyword.line, col=keyword.col)

    def fn_declaration(self):
        keyword = self.advance()
        if self.block_depth > 0:
            raise self.error("functions can only be declared at the top level, not inside a block", keyword)
        name = self.expect("IDENT", "a function name after 'fn'")
        params = self.parameters()
        self.function_depth += 1
        body = self.block()
        self.function_depth -= 1
        return FnDecl(name.text, params, body, line=keyword.line, col=keyword.col)

    def parameters(self):
        self.expect("(", "'(' to start the parameter list")
        params = []
        if not self.check(")"):
            while True:
                tok = self.expect("IDENT", "a parameter name")
                params.append(Param(tok.text, line=tok.line, col=tok.col))
                if not self.match(","):
                    break
        self.expect(")", "')' to end the parameter list")
        return params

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

    # --- expressions, loosest-binding first ---------------------------------------
    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.check("or"):
            op = self.advance()
            self.skip_newlines()
            left = Logical("or", left, self.and_expr(), line=op.line, col=op.col)
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.check("and"):
            op = self.advance()
            self.skip_newlines()
            left = Logical("and", left, self.not_expr(), line=op.line, col=op.col)
        return left

    def not_expr(self):
        if self.check("not"):
            op = self.advance()
            return Unary("not", self.not_expr(), line=op.line, col=op.col)
        return self.comparison()

    def comparison(self):
        left = self.additive()
        if self.check(*COMPARISON_OPS):
            op = self.advance()
            self.skip_newlines()
            left = Binary(op.kind, left, self.additive(), line=op.line, col=op.col)
            if self.check(*COMPARISON_OPS):
                raise self.error("comparisons cannot be chained; write 'a < b and b < c'")
        return left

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
        return self.call()

    def call(self):
        expr = self.primary()
        if self.check("("):
            if not isinstance(expr, Name):
                raise self.error("only a function's name can be called, as in f(x)")
            self.advance()
            args = []
            if not self.check(")"):
                while True:
                    args.append(self.expression())
                    if not self.match(","):
                        break
            self.expect(")", "')' to end the argument list")
            expr = Call(expr, args, line=expr.line, col=expr.col)
            if self.check("("):
                raise self.error("only a function's name can be called, as in f(x)")
        return expr

    def primary(self):
        tok = self.peek()
        kind = tok.kind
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
        raise self.error(f"expected an expression, found {describe(tok)}")
