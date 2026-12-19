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
class Unary(Node):
    op: str  # "-"
    operand: Node


@dataclass(eq=False)
class Binary(Node):
    op: str  # "+", "-", "*", "/", "%"
    left: Node
    right: Node


# --- Statements: things that do something ------------------------------------


@dataclass(eq=False)
class Print(Node):
    values: list  # zero or more expressions, printed separated by one space


@dataclass(eq=False)
class ExprStmt(Node):
    expr: Node  # an expression used as a statement; its value is discarded (the REPL shows it)


@dataclass(eq=False)
class Program(Node):
    body: list  # the top-level statements, in order


# --- Drawing a tree --------------------------------------------------------------

# Children of these nodes are obvious from the operator, so dump() leaves them unlabeled.
UNLABELED = {"left", "right", "operand", "values", "body", "expr"}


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
        if f.name in ("line", "col") or _is_tree(value):
            continue
        parts.append(_scalar_text(value))
    return " ".join(parts)


def _is_tree(value):
    return isinstance(value, Node) or (isinstance(value, list) and value and isinstance(value[0], Node))


def _scalar_text(value):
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
        if isinstance(value, Node):
            out.append(("" if f.name in UNLABELED else f.name + ": ", value))
        elif isinstance(value, list) and value and isinstance(value[0], Node):
            for item in value:
                out.append(("" if f.name in UNLABELED else f.name + ": ", item))
    return out


def _dump_children(node, prefix, lines):
    kids = _children(node)
    for i, (name, child) in enumerate(kids):
        last = i == len(kids) - 1
        lines.append(prefix + ("└─ " if last else "├─ ") + name + label(child))
        _dump_children(child, prefix + ("   " if last else "│  "), lines)
