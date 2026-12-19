"""interpreter.py -- run a program by walking its tree. (Stage 1: a calculator.)

A TREE-WALKING interpreter evaluates a node by first evaluating its children and then
combining their values. For Binary('+', Number 1, Number 2) it evaluates 1, evaluates 2,
and adds. That is the whole idea; everything later in the course (environments,
functions, a type checker, a bytecode compiler) refines it.

Dispatch. Each node type has its own method, named after the class: exec_Print for
statements, eval_Binary for expressions. `execute` and `evaluate` look the method up in a
dictionary built once from those names, which is faster than a long chain of isinstance
tests and keeps each case in its own small method. This is the classic VISITOR pattern
written the Python way.
"""

import sys

from errors import MustardError
from values import binary_op, show, unary_op


class Interpreter:
    def __init__(self, out=None):
        self.out = out or sys.stdout  # tests pass an io.StringIO to capture output
        self._exec = {}  # node class -> method, filled lazily
        self._eval = {}

    def run(self, program):
        for stmt in program.body:
            self.execute(stmt)

    # --- dispatch -----------------------------------------------------------------
    def execute(self, stmt):
        method = self._exec.get(type(stmt))
        if method is None:
            method = self._exec[type(stmt)] = getattr(self, "exec_" + type(stmt).__name__)
        method(stmt)

    def evaluate(self, node):
        method = self._eval.get(type(node))
        if method is None:
            method = self._eval[type(node)] = getattr(self, "eval_" + type(node).__name__)
        try:
            return method(node)
        except MustardError as err:
            raise err.at(node.line, node.col)  # the innermost node that failed supplies the position

    # --- statements -------------------------------------------------------------------
    def exec_Print(self, stmt):
        text = " ".join(show(self.evaluate(v)) for v in stmt.values)
        self.out.write(text + "\n")

    def exec_ExprStmt(self, stmt):
        self.evaluate(stmt.expr)

    # --- expressions ------------------------------------------------------------------
    def eval_Number(self, node):
        return node.value

    def eval_Unary(self, node):
        return unary_op(node.op, self.evaluate(node.operand))

    def eval_Binary(self, node):
        left = self.evaluate(node.left)  # left before right: Mustard fixes the order
        right = self.evaluate(node.right)
        return binary_op(node.op, left, right)
