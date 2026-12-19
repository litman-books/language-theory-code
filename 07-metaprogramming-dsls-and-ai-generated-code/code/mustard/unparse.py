"""unparse.py -- turn a syntax tree back into Mustard source text. (Stage 7.)

`mustard.py --expand` uses it to show what macro expansion (or the .fsm compiler) made.
The output is real Mustard: parsing it again gives the same tree, and the tests check
that on every example.

The interesting part is PARENTHESES. The tree has none: grouping is its shape. So the
unparser adds them back exactly where the parser would otherwise build a different
tree, using the same binding powers as the Pratt parser (parser.INFIX / PREFIX):

  * a child operator that binds LOOSER than its parent needs parentheses:
    Binary * with a Binary + child prints as (a + b) * c;
  * on the RIGHT of a left-associative operator, an EQUAL binding power also needs them:
    a - (b - c);
  * comparisons do not chain, so a comparison inside a comparison always gets them;
  * an anonymous function swallows everything to its right, so as an operand it is
    always wrapped: (fn(x) => x)(1).

A statement that would begin with "{" is wrapped in parentheses too, since "{" at the
start of a statement opens a block, not a record.
"""

from decimal import Decimal

from ast_nodes import If, Return
from parser import CALL_BP, COMPARISON_OPS, INFIX, PREFIX

INDENT = "    "
ATOM = 100  # literals, names, lists, records: never need parentheses
LAMBDA = 0  # an anonymous function binds loosest of all


def unparse(program):
    """The source text of a whole Program."""
    return Unparser().statements(program.body, 0)


def unparse_expr(node):
    return Unparser().expr(node)


def power(node):
    """How tightly a node's text holds together (the parser's binding powers)."""
    kind = type(node).__name__
    if kind in ("Binary", "Logical"):
        return INFIX[node.op][0]
    if kind == "Unary":
        return PREFIX[node.op]
    if kind in ("Call", "Index", "Field"):
        return CALL_BP
    if kind == "Lambda":
        return LAMBDA
    return ATOM


def type_text(node):
    if type(node).__name__ == "TypeName":
        return node.name
    return f"fn({', '.join(type_text(p) for p in node.params)}) -> {type_text(node.result)}"


def number_literal(value):
    """Python's repr, unless it uses an exponent (1e+20), which Mustard cannot read: then
    the float's exact value in plain digits, which reads back as the very same float."""
    text = repr(value)
    if type(value) is float and ("e" in text or "E" in text):
        digits = format(Decimal(value), "f")
        return digits if "." in digits else digits + ".0"  # keep it a Float
    return text


def string_literal(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


class Unparser:
    def __init__(self):
        self.level = 0  # indentation of the statement being printed (block lambdas need it)

    # --- statements: each returns its text, ending with a newline --------------------
    def statements(self, body, level):
        saved, out = self.level, []
        for stmt in body:
            self.level = level
            out.append(INDENT * level + self.statement(stmt) + "\n")
        self.level = saved
        return "".join(out)

    def statement(self, node):
        kind = type(node).__name__
        if kind == "Print":
            return "print " + ", ".join(self.expr(v) for v in node.values) if node.values else "print"
        if kind == "ExprStmt":
            return self.statement_expr(node.expr)
        if kind == "Let":
            return f"let {node.name}{self.annotation(node.type)} = {self.expr(node.value)}"
        if kind == "Assign":
            return f"{self.statement_expr(node.target)} = {self.expr(node.value)}"
        if kind == "Block":
            return self.block(node)
        if kind == "If":
            return self.if_chain(node)
        if kind == "While":
            return f"while {self.expr(node.cond)} " + self.block(node.body)
        if kind == "FnDecl":
            return f"fn {node.name}({self.params(node.params)}){self.result(node.return_type)} " + self.block(node.body)
        if kind == "Return":
            return "return" if node.value is None else f"return {self.expr(node.value)}"
        raise ValueError(f"unparse: unknown statement {kind}")

    def block(self, node):
        return "{\n" + self.statements(node.body, self.level + 1) + INDENT * self.level + "}"

    def if_chain(self, node):
        text = f"if {self.expr(node.cond)} " + self.block(node.then)
        if isinstance(node.else_, If):
            return text + " else " + self.if_chain(node.else_)
        if node.else_ is not None:
            return text + " else " + self.block(node.else_)
        return text

    def statement_expr(self, node):
        text = self.expr(node)
        return f"({text})" if text.startswith("{") else text  # so it is not read as a block

    def params(self, items):
        return ", ".join(p.name + self.annotation(p.type) for p in items)

    def annotation(self, type_node):
        return "" if type_node is None else ": " + type_text(type_node)

    def result(self, type_node):
        return "" if type_node is None else " -> " + type_text(type_node)

    # --- expressions -------------------------------------------------------------------
    def wrapped(self, node, needed):
        """The text of `node`, in parentheses if it binds less tightly than `needed`."""
        text = self.expr(node)
        return f"({text})" if power(node) < needed else text

    def expr(self, node):
        kind = type(node).__name__
        if kind == "Number":
            return number_literal(node.value)
        if kind == "String":
            return string_literal(node.value)
        if kind == "Bool":
            return "true" if node.value else "false"
        if kind == "Nil":
            return "nil"
        if kind == "Name":
            return node.name
        if kind == "Unary":
            operand = self.wrapped(node.operand, PREFIX[node.op])
            space = " " if node.op == "not" or operand.startswith("-") else ""
            return node.op + space + operand
        if kind in ("Binary", "Logical"):
            bp = INFIX[node.op][0]
            left = self.wrapped(node.left, bp + 1 if node.op in COMPARISON_OPS else bp)
            return f"{left} {node.op} {self.wrapped(node.right, bp + 1)}"
        if kind == "Call":
            return self.wrapped(node.callee, CALL_BP) + "(" + ", ".join(self.expr(a) for a in node.args) + ")"
        if kind == "Index":
            return self.wrapped(node.target, CALL_BP) + "[" + self.expr(node.index) + "]"
        if kind == "Field":
            return self.wrapped(node.target, CALL_BP) + "." + node.name
        if kind == "ListLit":
            return "[" + ", ".join(self.expr(item) for item in node.items) + "]"
        if kind == "RecordLit":
            return "{" + ", ".join(f"{f.name}: {self.expr(f.value)}" for f in node.fields) + "}"
        if kind == "Lambda":
            head = f"fn({self.params(node.params)}){self.result(node.return_type)}"
            body = node.body.body
            if node.arrow and len(body) == 1 and isinstance(body[0], Return) and body[0].value is not None:
                return f"{head} => {self.expr(body[0].value)}"
            return head + " " + self.block(node.body)  # newlines are kept inside { }, even in ( )
        if kind == "MacroCall":  # only seen when a tree is printed before expansion
            return node.name + "!(" + ", ".join(self.expr(a) for a in node.args) + ")"
        raise ValueError(f"unparse: unknown expression {kind}")
