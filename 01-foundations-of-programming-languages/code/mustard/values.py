"""values.py -- what Mustard values are, how they print, and what the operators do to them.

Mustard borrows Python's objects to represent its values, but not Python's rules:

    Mustard value    Python representation
    Int              int    (arbitrary precision, like Python)
    Float            float

The operators are defined HERE, once, rather than inside the evaluator. In stage 5 the
bytecode VM and the constant-folding optimizer call these same functions, so the three
can never disagree about what 7 / 2 means.

Division is a design decision every language must make. Mustard's rule: an Int divided
by an Int is an Int, rounded DOWN (like Python's //, so -7 / 2 is -4), and % is the
matching remainder, so a == (a / b) * b + a % b always holds. If either side is a Float
the division is ordinary: 7.0 / 2 is 3.5.

These helpers raise MustardRuntimeError WITHOUT a position; the evaluator adds the line
and column of the node it was evaluating (see errors.MustardError.at).
"""

from errors import MustardRuntimeError


def is_number(v):
    # type(v) is int, not isinstance(v, int): from stage 2, Python's True is an int,
    # and Mustard must never treat a Bool as a number.
    return type(v) is int or type(v) is float


def type_name(v):
    """The Mustard name of a value's type, used in error messages."""
    if type(v) is int:
        return "Int"
    if type(v) is float:
        return "Float"
    return type(v).__name__


def show(v):
    """The text `print` writes for a value."""
    if type(v) is float:
        return repr(v)  # 3.0 prints as 3.0, 0.1 + 0.2 as 0.30000000000000004
    return str(v)


def binary_op(op, a, b):
    """Apply an arithmetic operator to two values, or raise a runtime error."""
    if not (is_number(a) and is_number(b)):
        raise MustardRuntimeError(f"cannot apply '{op}' to {type_name(a)} and {type_name(b)}")
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op in ("/", "%"):
        if b == 0:
            raise MustardRuntimeError("division by zero" if op == "/" else "modulo by zero")
        if op == "%":
            return a % b
        if type(a) is int and type(b) is int:
            return a // b  # Int / Int stays an Int, rounded down
        return a / b
    raise MustardRuntimeError(f"unknown operator '{op}'")


def unary_op(op, v):
    if op == "-":
        if not is_number(v):
            raise MustardRuntimeError(f"cannot negate {type_name(v)}")
        return -v
    raise MustardRuntimeError(f"unknown operator '{op}'")
