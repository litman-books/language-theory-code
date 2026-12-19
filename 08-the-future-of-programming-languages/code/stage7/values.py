"""values.py -- what Mustard values are, how they print, and what the operators do to them.

Mustard borrows Python's objects to represent its values, but not Python's rules:

    Mustard value    Python representation
    Int              int    (arbitrary precision, like Python)
    Float            float
    Bool             bool   (but Mustard never treats true as the number 1)
    Str              str
    Nil              None
    Fn               Function (below), or a Builtin from prelude.py
    List             list   (stage 6; mutable, shared by reference)
    Record           dict   (stage 6; field name -> value, in insertion order)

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
  * Lists and records are REFERENCES: `let b = a` makes b and a name the same list, so a
    change through one is seen through the other (as in Python, Java and JavaScript).
  * Indexes start at 0 and must be in range; there are no negative indexes.

These helpers raise MustardRuntimeError WITHOUT a position; the evaluator adds the line
and column of the node it was evaluating (see errors.MustardError.at).
"""

import operator

from errors import MustardRuntimeError


class Function:
    """A function value, or CLOSURE: its code (params and body) plus the scope it was made in.

    The closure is the Environment that was current when the fn declaration or the
    anonymous fn(...) expression ran. Calling the function makes a new frame whose parent
    is that environment, so the body sees the variables that were visible where it was
    WRITTEN, even after the function that made it has returned.
    """

    def __init__(self, name, params, body, closure):
        self.name = name  # None for an anonymous function
        self.params = params  # Param nodes
        self.body = body  # a Block
        self.closure = closure  # the Environment where the function was created

    def __repr__(self):
        return f"<fn {self.name}>" if self.name else "<fn>"


class Builtin:
    """A function written in Python (see prelude.py)."""

    def __init__(self, name, arity, impl):
        self.name = name
        self.arity = arity
        self.impl = impl  # impl(call, *args); `call(f, args)` calls a Mustard function back

    def __repr__(self):
        return f"<builtin {self.name}>"


def is_number(v):
    # type(v) is int, not isinstance(v, int): Python's True IS an int, and Mustard must
    # never treat a Bool as a number.
    return type(v) is int or type(v) is float


def type_name(v):
    """The Mustard name of a value's type, used in error messages."""
    return TYPE_NAMES.get(type(v), type(v).__name__)


TYPE_NAMES = {
    int: "Int", float: "Float", bool: "Bool", str: "Str", type(None): "Nil",
    Function: "Fn", Builtin: "Fn", list: "List", dict: "Record",
}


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
    if type(v) is list:
        return "[" + ", ".join(show_inside(x) for x in v) + "]"
    if type(v) is dict:
        return "{" + ", ".join(f"{show_key(k)}: {show_inside(x)}" for k, x in v.items()) + "}"
    return str(v)


def show_key(key):
    """A record key prints bare when it looks like a name ({pages: 3}), quoted otherwise
    ({"1": 2}), so a key made with r["1"] = 2 is not mistaken for the Int 1."""
    plain = key[:1].isascii() and (key[:1].isalpha() or key[:1] == "_") and all(
        ch.isascii() and (ch.isalnum() or ch == "_") for ch in key)
    return key if plain else show_inside(key)


def show_inside(v):
    """Inside a list or record, strings are quoted so ["a, b"] and ["a", "b"] look different."""
    if type(v) is str:
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return show(v)


def values_equal(a, b):
    if is_number(a) and is_number(b):
        return a == b
    if type(a) is not type(b):
        return False  # true is not 1, "1" is not 1
    if type(a) is list:
        return len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return a.keys() == b.keys() and all(values_equal(a[k], b[k]) for k in a)
    if type(a) in (Function, Builtin):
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


# --- lists, strings and records (stage 6) ----------------------------------------------


def index_get(target, index):
    """target[index] for a List or Str (Int index) or a Record (Str key)."""
    if type(target) in (list, str):
        return target[_position(target, index)]
    if type(target) is dict:
        if type(index) is not str:
            raise MustardRuntimeError(f"a Record key must be a Str, not {type_name(index)}")
        return field_get(target, index)
    raise MustardRuntimeError(f"cannot index a value of type {type_name(target)}")


def index_set(target, index, value):
    """target[index] = value for a List (the index must exist) or a Record (adds the key)."""
    if type(target) is list:
        target[_position(target, index)] = value
    elif type(target) is dict:
        if type(index) is not str:
            raise MustardRuntimeError(f"a Record key must be a Str, not {type_name(index)}")
        target[index] = value
    else:
        raise MustardRuntimeError(f"cannot assign into a value of type {type_name(target)}")


def _position(target, index):
    if type(index) is not int:
        raise MustardRuntimeError(f"a {type_name(target)} index must be an Int, not {type_name(index)}")
    if not 0 <= index < len(target):
        raise MustardRuntimeError(f"index {index} is out of range for a {type_name(target)} of length {len(target)}")
    return index


def field_get(record, name):
    if type(record) is not dict:
        raise MustardRuntimeError(f"cannot read field '{name}' of a value of type {type_name(record)}")
    if name not in record:
        raise MustardRuntimeError(f"record has no field '{name}'")
    return record[name]


def field_set(record, name, value):
    if type(record) is not dict:
        raise MustardRuntimeError(f"cannot set field '{name}' of a value of type {type_name(record)}")
    record[name] = value
