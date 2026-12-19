"""typecheck_starter.py -- the Week 4 practical: finish this static type checker.

This is a working skeleton of a type checker for Mustard stage 4. It already handles
literals, names, operators, let, assignment, blocks and function declarations. Three
pieces are missing; each is marked  # TODO(practical) (a), (b) or (c):

  (a) function calls and returns    expr_Call, stmt_Return, always_returns
  (b) if/else and while conditions  stmt_If, stmt_While
  (c) a helpful error message       format_type_error

Until you fill them in, the checker accepts some programs it should reject, and its
messages are bare. Measure your progress against the corpus:

    cd stage4
    python3 practical/run_practical.py                      this starter
    python3 practical/run_practical.py --checker typecheck.py   the reference checker

practical/accept/ holds programs a correct checker accepts; practical/reject/ holds
programs it must reject, each naming on its first line the line where the error is.

The rules you are implementing (they are Mustard's; your own language may differ):
  * Unannotated names have type Any. Any is consistent with every type, both ways.
  * An Int may be used where a Float is expected; nothing else converts.
  * Every error carries the line and column of the node it is about.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # the stage-4 directory: lexer, parser, ast_nodes

from ast_nodes import Block, FnDecl, FnTypeExpr, If, Return  # noqa: E402,F401
from errors import MustardError  # noqa: E402

INT, FLOAT, BOOL, STR, NIL, ANY = "Int", "Float", "Bool", "Str", "Nil", "Any"
PRIMITIVES = {INT, FLOAT, BOOL, STR, NIL, ANY}


class FnType:
    """The type of a function: parameter types and a result type."""

    def __init__(self, params, result):
        self.params = tuple(params)
        self.result = result

    def __eq__(self, other):
        return isinstance(other, FnType) and (self.params, self.result) == (other.params, other.result)

    def __hash__(self):
        return hash((self.params, self.result))

    def __str__(self):
        return f"fn({', '.join(str(p) for p in self.params)}) -> {self.result}"


class TypeCheckError(MustardError):
    kind = "type error"


def consistent(actual, expected):
    """May a value of type `actual` be used where `expected` is required?"""
    if actual == ANY or expected == ANY or actual == expected:
        return True
    if actual == INT and expected == FLOAT:
        return True
    if isinstance(actual, FnType) and isinstance(expected, FnType):
        return (
            len(actual.params) == len(expected.params)
            and all(consistent(e, a) for a, e in zip(actual.params, expected.params))
            and consistent(actual.result, expected.result)
        )
    return False


def is_numeric(t):
    return t in (INT, FLOAT, ANY)


class Scope:
    def __init__(self, parent=None):
        self.types = {}
        self.parent = parent

    def lookup(self, name):
        scope = self
        while scope is not None:
            if name in scope.types:
                return scope.types[name]
            scope = scope.parent
        return None


def check_program(program):
    """Return the list of TypeCheckErrors in `program` (empty when it checks)."""
    checker = TypeChecker()
    checker.check_block(program.body, Scope())
    return checker.errors


def format_type_error(err, source=None, filename="<input>"):
    """Turn one error into the text a programmer reads.

    TODO(practical) (c): return a message in this format (three lines):

        FILENAME:LINE:COL: type error: MESSAGE
          LINE | the source line, exactly as written
               |       ^          <- a caret under column COL

    The first line must be exactly f"{filename}:{err.line}:{err.col}: type error: {err.message}".
    `source` is the whole program text (it may be None: then return just the first line).
    """
    return err.message


class TypeChecker:
    def __init__(self):
        self.errors = []
        self.return_types = []  # stack: the declared result type of each enclosing function
        self.signatures = {}  # FnDecl node -> FnType

    def error(self, node, message):
        self.errors.append(TypeCheckError(message, node.line, node.col))

    def resolve(self, annotation):
        if annotation is None:
            return ANY
        if isinstance(annotation, FnTypeExpr):
            return FnType([self.resolve(p) for p in annotation.params], self.resolve(annotation.result))
        if annotation.name not in PRIMITIVES:
            self.error(annotation, f"unknown type '{annotation.name}'")
            return ANY
        return annotation.name

    def declare(self, scope, name, type_, node):
        if name in scope.types:
            self.error(node, f"'{name}' is already declared in this scope")
        scope.types[name] = type_

    def expect_type(self, actual, expected, node, what):
        if not consistent(actual, expected):
            self.error(node, f"{what}: expected {expected}, found {actual}")

    # --- statements ------------------------------------------------------------------
    def check_block(self, statements, scope):
        for stmt in statements:  # hoisting: every fn in the block is known before any statement
            if isinstance(stmt, FnDecl):
                signature = FnType([self.resolve(p.type) for p in stmt.params], self.resolve(stmt.return_type))
                self.signatures[stmt] = signature
                self.declare(scope, stmt.name, signature, stmt)
        for stmt in statements:
            getattr(self, "stmt_" + type(stmt).__name__)(stmt, scope)

    def stmt_Print(self, stmt, scope):
        for value in stmt.values:
            self.expr(value, scope)

    def stmt_ExprStmt(self, stmt, scope):
        self.expr(stmt.expr, scope)

    def stmt_Let(self, stmt, scope):
        value_type = self.expr(stmt.value, scope)
        declared = self.resolve(stmt.type)
        self.expect_type(value_type, declared, stmt.value, f"the value of '{stmt.name}'")
        self.declare(scope, stmt.name, declared, stmt)

    def stmt_Assign(self, stmt, scope):
        value_type = self.expr(stmt.value, scope)
        declared = scope.lookup(stmt.target.name)
        if declared is None:
            self.error(stmt.target, f"cannot assign to '{stmt.target.name}': it was never declared")
        else:
            self.expect_type(value_type, declared, stmt.value, f"the new value of '{stmt.target.name}'")

    def stmt_Block(self, stmt, scope):
        self.check_block(stmt.body, Scope(scope))

    def stmt_If(self, stmt, scope):
        # TODO(practical) (b): the condition must have type Bool (or Any). Otherwise report,
        # at the condition's node, "the condition of 'if' must be a Bool, found <type>".
        self.expr(stmt.cond, scope)
        self.check_block(stmt.then.body, Scope(scope))
        if isinstance(stmt.else_, If):
            self.stmt_If(stmt.else_, scope)
        elif stmt.else_ is not None:
            self.stmt_Block(stmt.else_, scope)

    def stmt_While(self, stmt, scope):
        # TODO(practical) (b): the same rule as stmt_If, for "the condition of 'while'".
        self.expr(stmt.cond, scope)
        self.check_block(stmt.body.body, Scope(scope))

    def stmt_FnDecl(self, stmt, scope):
        signature = self.signatures[stmt]
        body_scope = Scope(scope)
        for param, param_type in zip(stmt.params, signature.params):
            self.declare(body_scope, param.name, param_type, param)
        self.return_types.append(signature.result)
        self.check_block(stmt.body.body, body_scope)
        self.return_types.pop()
        if signature.result not in (ANY, NIL) and not always_returns(stmt.body.body):
            self.error(stmt, f"function '{stmt.name}' must return a value of type {signature.result} on every path")

    def stmt_Return(self, stmt, scope):
        # TODO(practical) (a): compare the returned value's type with the declared result
        # type, self.return_types[-1]. A bare `return` (stmt.value is None) is allowed only
        # when the declared result is Nil or Any.
        if stmt.value is not None:
            self.expr(stmt.value, scope)

    # --- expressions: each returns the expression's type ------------------------------
    def expr(self, node, scope):
        return getattr(self, "expr_" + type(node).__name__)(node, scope)

    def expr_Number(self, node, scope):
        return INT if type(node.value) is int else FLOAT

    def expr_String(self, node, scope):
        return STR

    def expr_Bool(self, node, scope):
        return BOOL

    def expr_Nil(self, node, scope):
        return NIL

    def expr_Name(self, node, scope):
        found = scope.lookup(node.name)
        if found is None:
            self.error(node, f"undefined variable '{node.name}'")
            return ANY
        return found

    def expr_Unary(self, node, scope):
        operand = self.expr(node.operand, scope)
        if node.op == "-":
            if not is_numeric(operand):
                self.error(node, f"cannot negate {operand}")
                return ANY
            return operand
        if operand not in (BOOL, ANY):
            self.error(node, f"the operand of 'not' must be a Bool, found {operand}")
        return BOOL

    def expr_Binary(self, node, scope):
        left, right = self.expr(node.left, scope), self.expr(node.right, scope)
        op = node.op
        if op in ("==", "!="):
            return BOOL
        if op in ("<", "<=", ">", ">="):
            if (is_numeric(left) and is_numeric(right)) or (left in (STR, ANY) and right in (STR, ANY)):
                return BOOL
            self.error(node, f"cannot compare {left} and {right} with '{op}'")
            return BOOL
        if op == "+" and left in (STR, ANY) and right in (STR, ANY) and STR in (left, right):
            return STR
        if is_numeric(left) and is_numeric(right):
            if ANY in (left, right):
                return ANY
            return INT if left == right == INT else FLOAT
        self.error(node, f"cannot apply '{op}' to {left} and {right}")
        return ANY

    def expr_Logical(self, node, scope):
        for side, operand in (("left", node.left), ("right", node.right)):
            operand_type = self.expr(operand, scope)
            if operand_type not in (BOOL, ANY):
                self.error(operand, f"the {side} side of '{node.op}' must be a Bool, found {operand_type}")
        return BOOL

    def expr_Call(self, node, scope):
        callee = self.expr(node.callee, scope)
        arg_types = [self.expr(arg, scope) for arg in node.args]
        # TODO(practical) (a): check the call.
        #   * callee is Any: the result is Any (nothing more can be checked).
        #   * callee is not an FnType: report "cannot call a value of type <type>".
        #   * wrong number of arguments: report "<name> expects N argument(s) but got M".
        #   * each argument must be consistent with its parameter type: report at the
        #     argument's node, e.g. "argument 2 of add: expected Int, found Str".
        #   * the type of the call is the function's result type.
        return ANY


def always_returns(statements):
    """Does every path through `statements` reach a return?

    TODO(practical) (a): return True if some statement is a Return, or an If whose then
    block AND else part both always return (an `else if` counts as an else part), or a
    nested Block that always returns. A while loop never counts. Until you write it,
    this placeholder says yes, which hides every missing return.
    """
    return True
