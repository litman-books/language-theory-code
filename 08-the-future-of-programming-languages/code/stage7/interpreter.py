"""interpreter.py -- run a program by walking its tree. (Stages 2-6.)

A TREE-WALKING interpreter evaluates a node by first evaluating its children and then
combining their values. For Binary('+', Number 1, Number 2) it evaluates 1, evaluates 2,
and adds. Everything later in the course refines that idea.

Dispatch. Each node type has its own method, named after the class: exec_While for
statements, eval_Binary for expressions. `execute` and `evaluate` look the method up in a
dictionary filled from those names, which is faster than a long chain of isinstance
tests and keeps each case in its own small method (the VISITOR pattern, Python style).

Every method takes the current Environment (see environment.py): the chain of frames in
which names are looked up.

How `return` travels. A statement's exec_ method returns None when it finishes normally,
or a Returned object when a `return` ran somewhere inside it. Blocks and loops stop as
soon as they see a Returned and pass it up, until the function call unwraps the value.
(Raising a Python exception would also work, but exceptions are slow in a hot recursive
path, and this way the control flow is visible in the code.)

Hoisting. Before a block runs, every `fn` declared directly in it is bound. So functions
may call each other in any order (is_even can call is_odd, declared below it), and the
stage-4 type checker can rely on the same rule.

Stage 6: functions are first-class values. A fn declaration or an anonymous fn(...)
expression creates a Function that remembers the environment it was created in (its
CLOSURE), so a function returned from another function still sees the variables it was
written next to. Lists, records and the builtins of prelude.py are new values; builtins
live in their own environment outside the globals.
"""

import sys

from ast_nodes import FnDecl, Index, Name
from environment import Environment
from errors import MustardError, MustardRuntimeError
from prelude import BUILTINS
from values import (
    Builtin, Function, binary_op, check_bool, field_get, field_set, index_get, index_set, show,
    type_name, unary_op,
)

MAX_CALL_DEPTH = 1000  # deeper recursion is reported as a Mustard error, not a Python crash


class Returned:
    """Carries the value of a `return` statement up to the function call that ran it."""

    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


class Interpreter:
    def __init__(self, out=None, dynamic_scope=False, repl=False):
        self.out = out or sys.stdout  # tests pass an io.StringIO to capture output
        self.dynamic_scope = dynamic_scope
        self.builtins = Environment(read_only=True)  # the outermost scope: len, map, ...
        self.builtins.values.update(BUILTINS)
        self.globals = Environment(self.builtins, allow_redefine=repl)
        self.call_depth = 0
        self._exec = {}  # node class -> method, filled on first use
        self._eval = {}
        # Each Mustard call costs about ten Python frames; make room for MAX_CALL_DEPTH of them.
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20 * MAX_CALL_DEPTH + 1000))

    def run(self, program):
        self.execute_block(program.body, self.globals)

    # --- dispatch -----------------------------------------------------------------
    def execute(self, stmt, env):
        method = self._exec.get(type(stmt))
        if method is None:
            method = self._exec[type(stmt)] = getattr(self, "exec_" + type(stmt).__name__)
        try:
            return method(stmt, env)
        except MustardError as err:
            raise err.at(stmt.line, stmt.col)

    def evaluate(self, node, env):
        method = self._eval.get(type(node))
        if method is None:
            method = self._eval[type(node)] = getattr(self, "eval_" + type(node).__name__)
        try:
            return method(node, env)
        except MustardError as err:
            raise err.at(node.line, node.col)  # the innermost node that failed supplies the position

    def execute_block(self, statements, env):
        """Run statements in `env`; stop early and pass a Returned up if one appears."""
        for stmt in statements:  # hoisting: bind every fn in this block first
            if type(stmt) is FnDecl:
                try:
                    env.define(stmt.name, Function(stmt.name, stmt.params, stmt.body, env))
                except MustardError as err:
                    raise err.at(stmt.line, stmt.col)
        for stmt in statements:
            result = self.execute(stmt, env)
            if result is not None:
                return result
        return None

    # --- statements -------------------------------------------------------------------
    def exec_Print(self, stmt, env):
        text = " ".join([show(self.evaluate(v, env)) for v in stmt.values])
        self.out.write(text + "\n")

    def exec_ExprStmt(self, stmt, env):
        self.evaluate(stmt.expr, env)

    def exec_Let(self, stmt, env):
        env.define(stmt.name, self.evaluate(stmt.value, env))

    def exec_Assign(self, stmt, env):
        target = stmt.target
        if type(target) is Name:
            env.assign(target.name, self.evaluate(stmt.value, env))
            return
        # xs[i] = v or r.name = v. Evaluate left to right: the container, the index, the value.
        obj = self.evaluate(target.target, env)
        index = self.evaluate(target.index, env) if type(target) is Index else None
        value = self.evaluate(stmt.value, env)
        try:
            if type(target) is Index:
                index_set(obj, index, value)
            else:
                field_set(obj, target.name, value)
        except MustardError as err:
            raise err.at(target.line, target.col)  # at the [ or the . , as for a read

    def exec_Block(self, stmt, env):
        return self.execute_block(stmt.body, Environment(env))  # a block is a new scope

    def exec_If(self, stmt, env):
        if check_bool(self.evaluate(stmt.cond, env), "the condition of 'if'"):
            return self.exec_Block(stmt.then, env)
        if stmt.else_ is not None:
            return self.execute(stmt.else_, env)  # a Block, or an If for `else if`
        return None

    def exec_While(self, stmt, env):
        while check_bool(self.evaluate(stmt.cond, env), "the condition of 'while'"):
            result = self.exec_Block(stmt.body, env)  # a fresh scope for every iteration
            if result is not None:
                return result
        return None

    def exec_FnDecl(self, stmt, env):
        return None  # already bound when its block started (see execute_block)

    def exec_Return(self, stmt, env):
        return Returned(None if stmt.value is None else self.evaluate(stmt.value, env))

    # --- expressions ------------------------------------------------------------------
    def eval_Number(self, node, env):
        return node.value

    def eval_String(self, node, env):
        return node.value

    def eval_Bool(self, node, env):
        return node.value

    def eval_Nil(self, node, env):
        return None

    def eval_Name(self, node, env):
        return env.lookup(node.name)

    def eval_Unary(self, node, env):
        return unary_op(node.op, self.evaluate(node.operand, env))

    def eval_Binary(self, node, env):
        left = self.evaluate(node.left, env)  # left before right: Mustard fixes the order
        right = self.evaluate(node.right, env)
        return binary_op(node.op, left, right)

    def eval_Logical(self, node, env):
        left = check_bool(self.evaluate(node.left, env), f"the left side of '{node.op}'")
        if node.op == "and" and not left:
            return False  # short-circuit: the right side never runs
        if node.op == "or" and left:
            return True
        return check_bool(self.evaluate(node.right, env), f"the right side of '{node.op}'")

    def eval_Lambda(self, node, env):
        return Function(None, node.params, node.body, env)  # captures env: a closure

    def eval_ListLit(self, node, env):
        return [self.evaluate(item, env) for item in node.items]

    def eval_RecordLit(self, node, env):
        return {f.name: self.evaluate(f.value, env) for f in node.fields}

    def eval_Index(self, node, env):
        return index_get(self.evaluate(node.target, env), self.evaluate(node.index, env))

    def eval_Field(self, node, env):
        return field_get(self.evaluate(node.target, env), node.name)

    def eval_Call(self, node, env):
        callee = self.evaluate(node.callee, env)
        args = [self.evaluate(arg, env) for arg in node.args]
        return self.call(callee, args, env)

    def call(self, fn, args, caller_env):
        if type(fn) is Builtin:
            if len(args) != fn.arity:
                raise MustardRuntimeError(f"{fn.name} expects {fn.arity} argument(s) but got {len(args)}")
            return fn.impl(lambda f, a: self.call(f, a, caller_env), *args)
        if not isinstance(fn, Function):
            raise MustardRuntimeError(f"cannot call a value of type {type_name(fn)}")
        if len(args) != len(fn.params):
            who = fn.name or "the anonymous function"
            raise MustardRuntimeError(f"{who} expects {len(fn.params)} argument(s) but got {len(args)}")
        if self.call_depth >= MAX_CALL_DEPTH:
            raise MustardRuntimeError(f"stack overflow: more than {MAX_CALL_DEPTH} nested calls")
        # THE line that decides lexical versus dynamic scope (see environment.py):
        parent = caller_env if self.dynamic_scope else fn.closure
        frame = Environment(parent)
        for param, arg in zip(fn.params, args):
            frame.define(param.name, arg)
        self.call_depth += 1
        try:
            result = self.execute_block(fn.body.body, frame)
        finally:
            self.call_depth -= 1
        return None if result is None else result.value  # falling off the end returns nil
