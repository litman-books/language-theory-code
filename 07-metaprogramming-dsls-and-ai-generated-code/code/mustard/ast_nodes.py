"""ast_nodes.py -- the shapes of a Mustard program after parsing (the ABSTRACT syntax tree).

The parser turns a flat list of tokens into a tree. "Abstract" means the tree keeps only
what matters for meaning: `(1 + 2) * 3` becomes a Binary '*' whose left child is a
Binary '+'. The parentheses are gone, because the shape of the tree already says what
they said. (A PARSE tree, by contrast, would keep a node for every grammar rule and every
parenthesis.)

Every node records the line and column where it starts, so any later stage (the
evaluator, and in later stages the type checker and compiler) can point at the source
when something goes wrong. `line` and `col` are keyword-only so the interesting fields
come first: Binary("+", left, right, line=1, col=7).

`dump(tree)` draws a tree for `mustard.py --ast`.

Stage 4 adds optional type annotations: Let.type, Param.type, FnDecl.return_type, and
the TypeName / FnTypeExpr nodes that represent an annotation as written.

Stage 6 adds Lambda (anonymous functions), ListLit, RecordLit with FieldInit, Index
(xs[i]) and Field (r.name); an Assign target may now be a Name, an Index or a Field.

Stage 7 adds MacroDef and MacroCall. They exist only between the parser and macros.py:
expansion replaces every MacroCall and removes every MacroDef, so the checker, the
optimizer and both engines never see them.
"""

from dataclasses import dataclass, field, fields


@dataclass(eq=False)
class Node:
    line: int = field(default=0, kw_only=True)
    col: int = field(default=0, kw_only=True)


# --- Expressions: things that produce a value ----------------------------------


@dataclass(eq=False)
class Number(Node):
    value: object  # a Python int (Mustard Int) or float (Mustard Float)


@dataclass(eq=False)
class String(Node):
    value: str


@dataclass(eq=False)
class Bool(Node):
    value: bool


@dataclass(eq=False)
class Nil(Node):
    pass


@dataclass(eq=False)
class Name(Node):
    name: str  # a use of a variable or function name


@dataclass(eq=False)
class Unary(Node):
    op: str  # "-" or "not"
    operand: Node


@dataclass(eq=False)
class Binary(Node):
    op: str  # + - * / %  == != < <= > >=
    left: Node
    right: Node


@dataclass(eq=False)
class Logical(Node):
    # Separate from Binary because it does NOT always evaluate its right side:
    # `false and x` never looks at x (short-circuit evaluation).
    op: str  # "and" or "or"
    left: Node
    right: Node


@dataclass(eq=False)
class Call(Node):
    callee: Node  # stage 6: any expression that produces a function
    args: list


@dataclass(eq=False)
class Lambda(Node):
    params: list  # Param nodes
    body: Node  # a Block; the short form fn(x) => e is stored as { return e }
    return_type: object = None
    arrow: bool = False  # True if written with =>, so the tree can be printed back the same way


@dataclass(eq=False)
class ListLit(Node):
    items: list


@dataclass(eq=False)
class FieldInit(Node):
    name: str
    value: Node


@dataclass(eq=False)
class RecordLit(Node):
    fields: list  # FieldInit nodes, in the order written


@dataclass(eq=False)
class Index(Node):
    target: Node  # a List, Str or Record
    index: Node


@dataclass(eq=False)
class Field(Node):
    target: Node  # a Record
    name: str


# --- Statements: things that do something ------------------------------------


@dataclass(eq=False)
class Print(Node):
    values: list  # zero or more expressions, printed separated by one space


@dataclass(eq=False)
class ExprStmt(Node):
    expr: Node  # an expression used as a statement; its value is discarded (the REPL shows it)


@dataclass(eq=False)
class Let(Node):
    name: str  # declares a NEW variable in the current scope
    value: Node
    type: object = None  # stage 4: the annotation in `let x: Int = ...`, or None


@dataclass(eq=False)
class Assign(Node):
    target: Node  # a Name (an EXISTING variable), an Index (xs[i]) or a Field (r.name)
    value: Node


@dataclass(eq=False)
class Block(Node):
    body: list  # statements; a block is also a scope


@dataclass(eq=False)
class If(Node):
    cond: Node
    then: Block
    else_: object = None  # a Block, another If (for `else if`), or None


@dataclass(eq=False)
class While(Node):
    cond: Node
    body: Block


@dataclass(eq=False)
class Param(Node):
    name: str
    type: object = None  # stage 4: the annotation in `fn f(a: Int)`, or None


@dataclass(eq=False)
class FnDecl(Node):
    name: str
    params: list  # Param nodes
    body: Block
    return_type: object = None  # stage 4: the annotation after ->, or None


@dataclass(eq=False)
class Return(Node):
    value: object = None  # an expression, or None for a bare `return`


@dataclass(eq=False)
class Program(Node):
    body: list  # the top-level statements, in order


# --- Macros (stage 7): removed by macros.py before anything else looks at the tree ------


@dataclass(eq=False)
class MacroDef(Node):
    name: str
    params: list  # Param nodes (names only: a macro parameter holds a syntax tree, not a value)
    body: Node  # a Block (a statement macro) or an expression (macro m(x) => expr)
    arrow: bool = False  # True for the expression form, written with =>


@dataclass(eq=False)
class MacroCall(Node):
    name: str
    args: list  # expressions, kept as TREES: they are not evaluated before the macro runs
    block: object = None  # the trailing { block } of a statement call, or None


# --- Type annotations (stage 4): what the programmer WROTE, before the checker reads it --


@dataclass(eq=False)
class TypeName(Node):
    name: str  # Int, Float, Bool, Str, Nil, Any


@dataclass(eq=False)
class FnTypeExpr(Node):
    params: list  # type annotations of the parameters
    result: Node  # type annotation of the result, as in fn(Int, Int) -> Int


# --- Drawing a tree --------------------------------------------------------------

# Children of these fields are obvious from context, so dump() leaves them unlabeled.
UNLABELED = {"left", "right", "operand", "values", "body", "expr", "args", "items", "fields"}


def dump(node):
    """Draw a tree with box-drawing characters, one node per line."""
    lines = [label(node)]
    _dump_children(node, "", lines)
    return "\n".join(lines)


def label(node):
    """The node's class name followed by its plain (non-tree) fields."""
    parts = [type(node).__name__]
    for f in fields(node):
        value = getattr(node, f.name)
        if f.name in ("line", "col") or value is None or _is_tree(value):
            continue
        if f.name == "arrow":  # a Lambda written fn(x) => e
            parts.extend(["=>"] if value else [])
            continue
        parts.append(_scalar_text(node, value))
    return " ".join(parts)


def _is_tree(value):
    return isinstance(value, Node) or (isinstance(value, list) and value and isinstance(value[0], Node))


def _scalar_text(node, value):
    if isinstance(node, String):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, list):  # an empty list of children
        return "[]"
    return repr(value)


def _children(node):
    """(label, child) pairs, in field order; list fields contribute one pair per element."""
    out = []
    for f in fields(node):
        value = getattr(node, f.name)
        tag = "" if f.name in UNLABELED else f.name.rstrip("_") + ": "
        if isinstance(value, Node):
            out.append((tag, value))
        elif isinstance(value, list) and value and isinstance(value[0], Node):
            out.extend((tag, item) for item in value)
    return out


def _dump_children(node, prefix, lines):
    kids = _children(node)
    for i, (tag, child) in enumerate(kids):
        last = i == len(kids) - 1
        lines.append(prefix + ("└─ " if last else "├─ ") + tag + label(child))
        _dump_children(child, prefix + ("   " if last else "│  "), lines)
