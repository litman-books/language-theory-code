"""values.py -- what Mustard values are, how they print, and what the operators do to them.

Mustard borrows Python's objects to represent its values, but not Python's rules:

    Mustard value    Python representation
    Int              int    (arbitrary precision, like Python)
    Float            float
    Bool             bool   (but Mustard never treats true as the number 1)
    Str              str
    Nil              None
    Fn               Function (below)

The operators are defined HERE, once, rather than inside the evaluator. In stage 5 the
bytecode VM and the constant-folding optimizer call these same functions, so the three
can never disagree about what 7 / 2 means.

Design decisions worth arguing about (each one is a line in the design log):
  * Division: Int / Int is an Int rounded DOWN (like Python's //, so -7 / 2 is -4), and %
    is the matching remainder, so a == (a / b) * b + a % b always holds. A Float on either
    side gives ordinary division: 7.0 / 2 is 3.5.
  * Strict Booleans: `if`, `while`, `and`, `or` and `not` demand a Bool. There is no
    "truthiness"; `if 0 { }` is an error, not a quiet false.
  * Equality works on any two values; values of different kinds are simply unequal,
    except that Ints and Floats compare by number (1 == 1.0 is true).
  * + joins two strings but never a string and a number: "n = " + 3 is an error.

These helpers raise MustardRuntimeError WITHOUT a position; the evaluator adds the line
and column of the node it was evaluating (see errors.MustardError.at).
"""

import operator

from errors import MustardRuntimeError


class Function:
    """A function value: its code (params and body) plus the scope it was defined in."""

    def __init__(self, name, params, body, closure):
        self.name = name
        self.params = params  # Param nodes
        self.body = body  # a Block
        self.closure = closure  # the Environment where the fn declaration ran

    def __repr__(self):
        return f"<fn {self.name}>"


def is_number(v):
    # type(v) is int, not isinstance(v, int): Python's True IS an int, and Mustard must
    # never treat a Bool as a number.
    return type(v) is int or type(v) is float


def type_name(v):
    """The Mustard name of a value's type, used in error messages."""
    return TYPE_NAMES.get(type(v), type(v).__name__)


TYPE_NAMES = {int: "Int", float: "Float", bool: "Bool", str: "Str", type(None): "Nil", Function: "Fn"}


def show(v):
    """The text `print` writes for a value."""
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if type(v) is float:
        return repr(v)  # 3.0 prints as 3.0, 0.1 + 0.2 as 0.30000000000000004
    return str(v)


def values_equal(a, b):
    if is_number(a) and is_number(b):
        return a == b
    if type(a) is not type(b):
        return False  # true is not 1, "1" is not 1
    if type(a) is Function:
        return a is b  # two functions are equal only if they are the same function
    return a == b


def check_bool(v, what):
    if v is True or v is False:
        return v
    raise MustardRuntimeError(f"{what} must be a Bool, not {type_name(v)}")


# --- the binary operators ---------------------------------------------------------


def _bad(op, a, b):
    return MustardRuntimeError(f"cannot apply '{op}' to {type_name(a)} and {type_name(b)}")


def add(a, b):
    if (is_number(a) and is_number(b)) or (type(a) is str and type(b) is str):
        return a + b
    raise _bad("+", a, b)


def _arithmetic(op, fn):
    def apply(a, b):
        if is_number(a) and is_number(b):
            return fn(a, b)
        raise _bad(op, a, b)

    return apply


def divide(a, b):
    if not (is_number(a) and is_number(b)):
        raise _bad("/", a, b)
    if b == 0:
        raise MustardRuntimeError("division by zero")
    if type(a) is int and type(b) is int:
        return a // b  # Int / Int stays an Int, rounded down
    return a / b


def modulo(a, b):
    if not (is_number(a) and is_number(b)):
        raise _bad("%", a, b)
    if b == 0:
        raise MustardRuntimeError("modulo by zero")
    return a % b


def _ordering(op, fn):
    def apply(a, b):
        if (is_number(a) and is_number(b)) or (type(a) is str and type(b) is str):
            return fn(a, b)
        raise MustardRuntimeError(f"cannot compare {type_name(a)} and {type_name(b)} with '{op}'")

    return apply


BINARY_OPERATORS = {
    "+": add,
    "-": _arithmetic("-", operator.sub),
    "*": _arithmetic("*", operator.mul),
    "/": divide,
    "%": modulo,
    "==": values_equal,
    "!=": lambda a, b: not values_equal(a, b),
    "<": _ordering("<", operator.lt),
    "<=": _ordering("<=", operator.le),
    ">": _ordering(">", operator.gt),
    ">=": _ordering(">=", operator.ge),
}


def binary_op(op, a, b):
    """Apply a binary operator to two values, or raise a runtime error."""
    return BINARY_OPERATORS[op](a, b)


def unary_op(op, v):
    if op == "-":
        if not is_number(v):
            raise MustardRuntimeError(f"cannot negate {type_name(v)}")
        return -v
    if op == "not":
        return not check_bool(v, "the operand of 'not'")
    raise MustardRuntimeError(f"unknown operator '{op}'")
