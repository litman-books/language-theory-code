"""parser.py -- tokens in, abstract syntax tree out. (Stages 3-7: Pratt expressions, error recovery.)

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

Stage 6 adds, all in the Pratt tables' style:
  * prefix  [ ... ]            a list literal
  * prefix  { name: value }    a record literal ({ at the START of a statement is still a
                               block; only in expression position is it a record)
  * prefix  fn(x) => e         an anonymous function (or fn(x) { ... } with a block body)
  * postfix f(x)  xs[i]  r.name   call, index and field, all at CALL_BP; any expression
                               may now be called: make_adder(1)(2), ops[0](5)
  * fn declarations are allowed in any block (nested functions are closures)
  * assignment targets: x = v, xs[i] = v, r.name = v

Stage 7 adds macros (macros.py expands them):
  * macro name(a, b) { statements }   or   macro name(a) => expression   (top level only)
  * name!(args) in expression position is a MacroCall; at the start of a statement it may
    be followed by a block, which becomes the last argument:  repeat!(3) { print "hi" }
"""

from ast_nodes import (
    Assign, Binary, Block, Bool, Call, ExprStmt, Field, FieldInit, FnDecl, FnTypeExpr, If,
    Index, Lambda, Let, ListLit, Logical, MacroCall, MacroDef, Name, Nil, Number, Param, Print,
    Program, RecordLit, Return, String, TypeName, Unary, While,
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
CALL_BP = 80  # postfix f(x), xs[i] and r.name bind tightest of all
POSTFIX = {"(", "[", "."}

COMPARISON_OPS = ("==", "!=", "<", "<=", ">", ">=")
STATEMENT_KEYWORDS = {"let", "fn", "if", "while", "return", "print", "macro"}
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
        self.block_depth = 0  # how many { } we are inside (error recovery stops at a "}" only inside one)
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
        if kind == "fn" and self.tokens[self.pos + 1].kind == "IDENT":
            return self.fn_declaration()  # `fn (` instead starts an anonymous function
        if kind == "if":
            return self.if_statement()
        if kind == "while":
            return self.while_statement()
        if kind == "{":
            return self.block()
        if kind == "macro":
            return self.macro_definition()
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
        name = self.expect("IDENT", "a function name after 'fn'")
        params = self.parameters()
        return_type = self.type_annotation() if self.match("->") else None
        self.function_depth += 1
        try:
            body = self.block()
        finally:
            self.function_depth -= 1
        return FnDecl(name.text, params, body, return_type, line=keyword.line, col=keyword.col)

    def macro_definition(self):
        """macro name(params) { statements }   or   macro name(params) => expression"""
        keyword = self.advance()
        if self.block_depth or self.function_depth:
            raise self.error("macros can only be defined at the top level", keyword)
        name = self.expect("IDENT", "a macro name after 'macro'")
        params = self.parameters()
        for p in params:
            if p.type is not None:
                raise self.error(f"macro parameter '{p.name}' cannot have a type: it holds a piece of syntax", p.type)
        if self.match("=>"):
            self.skip_newlines()
            body = self.expression()
            self.end_statement()
            return MacroDef(name.text, params, body, True, line=keyword.line, col=keyword.col)
        return MacroDef(name.text, params, self.block(), line=keyword.line, col=keyword.col)

    def macro_call(self, name):
        """name!(args), after the name has been consumed. The arguments are parsed, not run."""
        self.expect("!", "'!'")
        self.expect("(", f"'(' after '{name.text}!'")
        args = []
        if not self.check(")"):
            while True:
                args.append(self.expression())
                if not self.match(","):
                    break
        self.expect(")", "')' to end the macro's arguments")
        return MacroCall(name.text, args, line=name.line, col=name.col)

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
        if isinstance(expr, MacroCall) and self.check("{"):
            expr.block = self.block()  # repeat!(3) { ... }: the block is the last argument
            return ExprStmt(expr, line=start.line, col=start.col)
        if self.check("="):
            equals = self.advance()
            if not isinstance(expr, (Name, Index, Field)):
                raise self.error("only a variable, an element xs[i] or a field r.name can be assigned to", equals)
            self.skip_newlines()
            return Assign(expr, self.expression(), line=start.line, col=start.col)
        return ExprStmt(expr, line=start.line, col=start.col)

    # --- expressions: the Pratt loop -------------------------------------------------
    def expression(self, min_bp=0):
        left = self.prefix(min_bp)
        while True:
            kind = self.peek().kind
            if kind in POSTFIX and CALL_BP >= min_bp:
                left = self.postfix(left)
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
            if self.check("!"):
                return self.macro_call(tok)
            return Name(tok.text, line=tok.line, col=tok.col)
        if kind == "(":
            self.advance()
            inner = self.expression()  # no node for the parentheses: the tree shape says it
            self.expect(")", f"')' to close the '(' at {tok.line}:{tok.col}")
            return inner
        if kind == "[":
            return self.list_literal()
        if kind == "{":
            return self.record_literal()
        if kind == "fn":
            return self.lambda_expression()
        # A prefix operator below min_bp (as in a == not b) cannot start an operand here.
        raise self.error(f"expected an expression, found {describe(tok)}")

    def postfix(self, left):
        """f(args), xs[i] or r.name, applied to whatever expression came before."""
        tok = self.advance()
        if tok.kind == "(":
            args = []
            if not self.check(")"):
                while True:
                    args.append(self.expression())
                    if not self.match(","):
                        break
            self.expect(")", "')' to end the argument list")
            return Call(left, args, line=left.line, col=left.col)
        if tok.kind == "[":
            index = self.expression()
            self.expect("]", "']' to end the index")
            return Index(left, index, line=tok.line, col=tok.col)
        name = self.expect("IDENT", "a field name after '.'")
        return Field(left, name.text, line=tok.line, col=tok.col)

    def list_literal(self):
        opener = self.advance()
        items = []
        while not self.check("]"):
            items.append(self.expression())
            if not self.match(","):
                break  # a trailing comma before ] is allowed
        self.expect("]", f"']' to close the list opened at {opener.line}:{opener.col}")
        return ListLit(items, line=opener.line, col=opener.col)

    def record_literal(self):
        opener = self.advance()
        fields, seen = [], set()
        self.skip_newlines()  # newlines are kept inside { }, so skip them by hand here
        while not self.check("}"):
            name = self.expect("IDENT", "a field name")
            if name.text in seen:
                raise self.error(f"duplicate field '{name.text}' in a record", name)
            seen.add(name.text)
            self.expect(":", f"':' after the field name '{name.text}'")
            self.skip_newlines()
            fields.append(FieldInit(name.text, self.expression(), line=name.line, col=name.col))
            self.skip_newlines()
            if not self.match(","):
                break
            self.skip_newlines()
        self.expect("}", f"'}}' to close the record opened at {opener.line}:{opener.col}")
        return RecordLit(fields, line=opener.line, col=opener.col)

    def lambda_expression(self):
        """fn(params) [-> type] => expression   or   fn(params) [-> type] { statements }"""
        keyword = self.advance()
        params = self.parameters()
        return_type = self.type_annotation() if self.match("->") else None
        self.function_depth += 1
        try:
            if self.check("=>"):
                arrow = self.advance()
                self.skip_newlines()
                value = self.expression()
                body = Block([Return(value, line=value.line, col=value.col)], line=arrow.line, col=arrow.col)
                return Lambda(params, body, return_type, True, line=keyword.line, col=keyword.col)
            body = self.block()
        finally:
            self.function_depth -= 1
        return Lambda(params, body, return_type, line=keyword.line, col=keyword.col)
