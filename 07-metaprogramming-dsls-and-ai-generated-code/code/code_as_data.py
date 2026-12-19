#!/usr/bin/env python3
"""code_as_data.py -- metaprogramming in Python itself: code as data, a tree-to-tree
rewrite, compile-time-style folding, and reflection. Standard library only.

    python3 code_as_data.py
"""

import ast
import copy
import inspect
from dataclasses import dataclass, fields

# 1. CODE AS DATA. Python will hand you the syntax tree of any source text.
source = "area = square(width + 1) * 2"
tree = ast.parse(source)
print("1. the tree of:", source)
print("  ", ast.dump(tree.body[0].value))


# 2. A MACRO-LIKE REWRITE: a function from trees to trees, run before the code runs.
class ExpandSquare(ast.NodeTransformer):
    """Rewrite every call square(e) into the tree (e) * (e)."""

    def visit_Call(self, node):
        self.generic_visit(node)  # rewrite the arguments first (inside-out)
        if isinstance(node.func, ast.Name) and node.func.id == "square" and len(node.args) == 1:
            arg = node.args[0]
            return ast.BinOp(left=arg, op=ast.Mult(), right=copy.deepcopy(arg))  # a copy per use
        return node


rewritten = ast.fix_missing_locations(ExpandSquare().visit(tree))
print("2. after the rewrite:", ast.unparse(rewritten))
namespace = {"width": 4}
exec(compile(rewritten, "<rewritten>", "exec"), namespace)
print("   run with width = 4: area =", namespace["area"])


# 3. COMPILE-TIME EVALUATION, in miniature: fold constant subtrees before running.
class Fold(ast.NodeTransformer):
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant):
            value = eval(compile(ast.Expression(node), "<fold>", "eval"))
            return ast.copy_location(ast.Constant(value), node)
        return node


folded = Fold().visit(ast.parse("seconds = 60 * 60 * 24 * days"))
print("3. folded:", ast.unparse(folded))


# 4. REFLECTION: a running program asks questions about its own parts.
@dataclass
class Let:
    name: str
    value: object
    line: int = 0


def area_of(width: int, height: int = 1) -> int:
    return width * height


print("4. fields of Let:", [f.name for f in fields(Let)])
print("   signature of area_of:", inspect.signature(area_of))
node = Let("x", 42, line=3)
print("   read a field chosen at run time:", getattr(node, "value"))
