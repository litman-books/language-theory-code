"""typecheck.py -- a static type checker for Mustard. (Stages 4-6.)

A STATIC checker reads the tree before the program runs and reports operations whose
types can never work: adding a Str to an Int, calling a function with the wrong number of
arguments, using an Int as a condition. It is a tree walk, just like the interpreter, but
it computes a TYPE for every expression instead of a value, and its environment maps
names to types instead of values.

Types. Int, Float, Bool, Str and Nil are written as plain strings; a function type is
an FnType, printed as fn(Int, Int) -> Int; and "Any" is the type of things we know
nothing about.

GRADUAL typing. Annotations are optional. A variable, parameter or return type without
an annotation has type Any, and Any is CONSISTENT with every type in both directions, so
unannotated code is never blamed for what it might do. The checker reports an error only
when the types it knows are sure to clash: `print 1 + "a"` is reported even without
annotations, but `fn f(x) { return x + 1 }` is accepted, because x is Any. Add
annotations and the checker can prove more. (Siek and Taha named this idea "gradual
typing" in 2006; TypeScript and Python's type hints are the best-known examples.)

Erasure. Types are checked and then thrown away: the interpreter never looks at them.
That is the TypeScript and Python choice. The alternative (Typed Racket, or casts at
every typed/untyped boundary) also checks values at run time where Any meets a declared
type, which costs speed but keeps the promise even when Any is involved.

Other decisions, each one arguable:
  * Int may be used where Float is expected (let f: Float = 3), never the reverse.
  * Function types: a fn(Float) -> Int may be passed where a fn(Int) -> Int is expected
    (parameters are CONTRAVARIANT), and the result must fit (results are COVARIANT).
  * A function declared -> T (T not Nil or Any) must return on every path. The check is
    simple and conservative: a while loop never counts as returning.
  * The checker assumes lexical scope; mustard.py does not run it under --dynamic-scope.

All errors are collected, not just the first, and each carries a line and column.

Stage 6 adds the types List and Record (without element types: an element read from a
List or a field read from a Record is Any), function types for anonymous functions and
nested functions, and the types of the builtins (BUILTIN_TYPES).
"""

from dataclasses import dataclass

from ast_nodes import Block, FnDecl, FnTypeExpr, If, Index, Name, Return
from errors import ErrorList, MustardError, format_error
from prelude import builtin_assignment_message

INT, FLOAT, BOOL, STR, NIL, ANY = "Int", "Float", "Bool", "Str", "Nil", "Any"
LIST, RECORD = "List", "Record"
PRIMITIVES = {INT, FLOAT, BOOL, STR, NIL, ANY, LIST, RECORD}


@dataclass(frozen=True)
class FnType:
    params: tuple
    result: object

    def __str__(self):
        return f"fn({', '.join(str(p) for p in self.params)}) -> {self.result}"


class TypeCheckError(MustardError):
    kind = "type error"


def fn(*params, result):
    return FnType(tuple(params), result)


# The types of the builtins in prelude.py (a test checks the two lists match).
BUILTIN_TYPES = {
    "len": fn(ANY, result=INT),
    "append": fn(LIST, ANY, result=NIL),
    "str": fn(ANY, result=STR),
    "int": fn(ANY, result=INT),
    "split": fn(STR, STR, result=LIST),
    "join": fn(LIST, STR, result=STR),
    "lower": fn(STR, result=STR),
    "range": fn(INT, INT, result=LIST),
    "map": fn(LIST, fn(ANY, result=ANY), result=LIST),
    "filter": fn(LIST, fn(ANY, result=BOOL), result=LIST),
    "reduce": fn(LIST, fn(ANY, ANY, result=ANY), ANY, result=ANY),
    "keys": fn(RECORD, result=LIST),
    "has": fn(RECORD, STR, result=BOOL),
    "get": fn(RECORD, STR, ANY, result=ANY),
}


def consistent(actual, expected):
    """May a value of type `actual` be used where `expected` is required?"""
    if actual == ANY or expected == ANY or actual == expected:
        return True
    if actual == INT and expected == FLOAT:
        return True  # widening: every Int is also a number a Float can hold
    if isinstance(actual, FnType) and isinstance(expected, FnType):
        return (
            len(actual.params) == len(expected.params)
            and all(consistent(e, a) for a, e in zip(actual.params, expected.params))  # contravariant
            and consistent(actual.result, expected.result)  # covariant
        )
    return False


def is_numeric(t):
    return t in (INT, FLOAT, ANY)


class Scope:
    """Name -> type, chained like the interpreter's Environment."""

    def __init__(self, parent=None, allow_redefine=False):
        self.types = {}
        self.parent = parent
        self.allow_redefine = allow_redefine

    def lookup(self, name):
        owner = self.owner(name)
        return None if owner is None else owner.types[name]

    def owner(self, name):
        """The scope that declares `name` (the innermost one), or None."""
        scope = self
        while scope is not None:
            if name in scope.types:
                return scope
            scope = scope.parent
        return None


def check_program(program, checker=None):
    """Return the list of type errors in `program` (empty when it checks)."""
    return (checker or TypeChecker()).check(program)


def check(program):
    """Raise every type error at once as an ErrorList, or return quietly."""
    errors = check_program(program)
    if errors:
        raise ErrorList(errors)


def format_type_error(err, source=None, filename="<input>"):
    """file:line:col: type error: message, then the source line and a caret."""
    return format_error(err, source, filename)


class TypeChecker:
    def __init__(self, repl=False):
        self.builtins = Scope()  # outermost: the builtins, which a program may shadow
        self.builtins.types.update(BUILTIN_TYPES)
        self.globals = Scope(self.builtins, allow_redefine=repl)  # survives between REPL inputs
        self.errors = []
        self.return_types = []  # stack: declared result type of each enclosing function
        self.signatures = {}  # FnDecl node -> its FnType, computed once when it is hoisted

    def check(self, program):
        self.errors = []
        self.check_block(program.body, self.globals)
        return self.errors

    def error(self, node, message):
        self.errors.append(TypeCheckError(message, node.line, node.col))

    # --- annotations ---------------------------------------------------------------
    def resolve(self, annotation):
        """Turn an annotation as written (TypeName, FnTypeExpr, or None) into a type."""
        if annotation is None:
            return ANY  # unannotated: gradual typing says Any
        if isinstance(annotation, FnTypeExpr):
            return FnType(tuple(self.resolve(p) for p in annotation.params), self.resolve(annotation.result))
        if annotation.name not in PRIMITIVES:
            self.error(annotation, f"unknown type '{annotation.name}' (the types are {', '.join(sorted(PRIMITIVES))})")
            return ANY
        return annotation.name

    def signature(self, fn):
        return FnType(tuple(self.resolve(p.type) for p in fn.params), self.resolve(fn.return_type))

    def declare(self, scope, name, type_, node):
        if name in scope.types and not scope.allow_redefine:
            self.error(node, f"'{name}' is already declared in this scope")
        scope.types[name] = type_

    def expect_type(self, actual, expected, node, what):
        if not consistent(actual, expected):
            self.error(node, f"{what}: expected {expected}, found {actual}")

    # --- statements ------------------------------------------------------------------
    def check_block(self, statements, scope):
        for stmt in statements:  # hoisting, exactly as the interpreter does it
            if isinstance(stmt, FnDecl):
                self.signatures[stmt] = self.signature(stmt)
                self.declare(scope, stmt.name, self.signatures[stmt], stmt)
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
        target = stmt.target
        if not isinstance(target, Name):  # xs[i] = v or r.name = v
            self.check_container(target, scope, assigning=True)
            self.expr(stmt.value, scope)
            return
        value_type = self.expr(stmt.value, scope)
        declared = scope.lookup(stmt.target.name)
        if declared is None:
            self.error(stmt.target, f"cannot assign to '{stmt.target.name}': it was never declared (use let)")
        elif scope.owner(stmt.target.name) is self.builtins:
            self.error(stmt.target, builtin_assignment_message(stmt.target.name))
        else:
            self.expect_type(value_type, declared, stmt.value, f"the new value of '{stmt.target.name}'")

    def stmt_Block(self, stmt, scope):
        self.check_block(stmt.body, Scope(scope))

    def stmt_If(self, stmt, scope):
        self.condition(stmt.cond, scope, "the condition of 'if'")
        self.check_block(stmt.then.body, Scope(scope))
        if isinstance(stmt.else_, If):
            self.stmt_If(stmt.else_, scope)
        elif stmt.else_ is not None:
            self.stmt_Block(stmt.else_, scope)

    def stmt_While(self, stmt, scope):
        self.condition(stmt.cond, scope, "the condition of 'while'")
        self.check_block(stmt.body.body, Scope(scope))

    def condition(self, node, scope, what):
        cond_type = self.expr(node, scope)
        if cond_type not in (BOOL, ANY):
            self.error(node, f"{what} must be a Bool, found {cond_type}")

    def stmt_FnDecl(self, stmt, scope):
        self.check_function(stmt, self.signatures[stmt], scope, f"function '{stmt.name}'")

    def check_function(self, node, signature, scope, what):
        """Check a function body (declared or anonymous) against its signature."""
        body_scope = Scope(scope)
        for param, param_type in zip(node.params, signature.params):
            self.declare(body_scope, param.name, param_type, param)
        self.return_types.append(signature.result)
        self.check_block(node.body.body, body_scope)
        self.return_types.pop()
        if signature.result not in (ANY, NIL) and not always_returns(node.body.body):
            self.error(node, f"{what} must return a value of type {signature.result} on every path")

    def stmt_Return(self, stmt, scope):
        expected = self.return_types[-1]
        if stmt.value is None:
            if expected not in (ANY, NIL):
                self.error(stmt, f"this function returns {expected}, so 'return' needs a value")
            return
        self.expect_type(self.expr(stmt.value, scope), expected, stmt.value, "the return value")

    # --- expressions: each returns the expression's type ----------------------------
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
            return ANY  # report once, then carry on as if we knew nothing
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
            return BOOL  # any two values may be compared for equality
        if op in ("<", "<=", ">", ">="):
            if (is_numeric(left) and is_numeric(right)) or (left in (STR, ANY) and right in (STR, ANY)):
                return BOOL
            self.error(node, f"cannot compare {left} and {right} with '{op}'")
            return BOOL
        if op == "+" and left in (STR, ANY) and right in (STR, ANY) and STR in (left, right):
            return STR
        if is_numeric(left) and is_numeric(right):
            if ANY in (left, right):
                return ANY  # Int or Float: we cannot tell
            return INT if left == right == INT else FLOAT
        self.error(node, f"cannot apply '{op}' to {left} and {right}")
        return ANY

    def expr_Logical(self, node, scope):
        for side, operand in (("left", node.left), ("right", node.right)):
            operand_type = self.expr(operand, scope)
            if operand_type not in (BOOL, ANY):
                self.error(operand, f"the {side} side of '{node.op}' must be a Bool, found {operand_type}")
        return BOOL

    def expr_Lambda(self, node, scope):
        signature = self.signature(node)
        self.check_function(node, signature, scope, "the anonymous function")
        return signature

    def expr_ListLit(self, node, scope):
        for item in node.items:
            self.expr(item, scope)
        return LIST

    def expr_RecordLit(self, node, scope):
        for f in node.fields:
            self.expr(f.value, scope)
        return RECORD

    def expr_Index(self, node, scope):
        return self.check_container(node, scope)

    def expr_Field(self, node, scope):
        return self.check_container(node, scope)

    def check_container(self, node, scope, assigning=False):
        """Type of xs[i] or r.name (Any, or Str for a Str index); report impossible uses."""
        target = self.expr(node.target, scope)
        if not isinstance(node, Index):  # r.name
            if target not in (RECORD, ANY):
                self.error(node, f"cannot {'set' if assigning else 'read'} field '{node.name}' of a value of type {target}")
            return ANY
        index = self.expr(node.index, scope)
        if target == ANY:
            return ANY
        if target == STR and assigning:
            self.error(node, "cannot assign into a value of type Str (strings cannot be changed)")
        elif target in (LIST, STR):
            if index not in (INT, ANY):
                self.error(node.index, f"a {target} index must be an Int, found {index}")
            return STR if target == STR else ANY
        elif target == RECORD:
            if index not in (STR, ANY):
                self.error(node.index, f"a Record key must be a Str, found {index}")
        else:
            self.error(node, f"cannot index a value of type {target}")
        return ANY

    def expr_Call(self, node, scope):
        callee = self.expr(node.callee, scope)
        arg_types = [self.expr(arg, scope) for arg in node.args]
        if callee == ANY:
            return ANY
        if not isinstance(callee, FnType):
            self.error(node, f"cannot call a value of type {callee}")
            return ANY
        name = node.callee.name if isinstance(node.callee, Name) else "the function"
        if len(arg_types) != len(callee.params):
            self.error(node, f"{name} expects {len(callee.params)} argument(s) but got {len(arg_types)}")
            return callee.result
        for i, (arg, actual, expected) in enumerate(zip(node.args, arg_types, callee.params), start=1):
            self.expect_type(actual, expected, arg, f"argument {i} of {name}")
        return callee.result


def always_returns(statements):
    """Does every path through these statements reach a `return`? (Conservative.)"""
    for stmt in statements:
        if isinstance(stmt, Return):
            return True
        if isinstance(stmt, If) and stmt.else_ is not None:
            else_body = [stmt.else_] if isinstance(stmt.else_, If) else stmt.else_.body
            if always_returns(stmt.then.body) and always_returns(else_body):
                return True
        if isinstance(stmt, Block) and always_returns(stmt.body):
            return True
    return False
