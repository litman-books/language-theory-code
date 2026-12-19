"""prelude.py -- the built-in functions every Mustard program starts with. (Stage 6.)

    len(x)                 length of a List, Str or Record
    append(xs, v)          add v to the end of the List xs (changes xs); returns nil
    str(v)                 v as text, exactly as print would show it
    int(v)                 an Int from an Int, a Float (toward zero) or a Str of digits
    split(s, sep)          a List of the pieces of s between occurrences of sep
    join(xs, sep)          one Str from a List of Strs, with sep between them
    lower(s)               s in lower case
    range(a, b)            the List [a, a+1, ..., b-1]
    map(xs, f)             a new List: f applied to every element
    filter(xs, f)          a new List: the elements for which f returns true
    reduce(xs, f, start)   f(...f(f(start, xs[0]), xs[1])..., xs[n-1])
    keys(r)                the field names of a Record, in the order they were added
    has(r, key)            does the Record have this field?
    get(r, key, default)   r[key] if the field exists, otherwise default

map, filter and reduce are HIGHER-ORDER: they take a function as an argument and call
it. A builtin is written in Python, so it calls Mustard code back through the `call`
function its engine hands it. The tree-walker and the VM each pass their own `call`, and
the same builtin works in both.

Builtins live in their own outermost scope, outside the globals, so a program may use a
builtin's name for its own variable (let len = 3) without an error. That scope is
read-only: `len = 3` without let is an error, so one program cannot break len for the next.
"""

from errors import MustardRuntimeError
from values import TYPE_NAMES, Builtin, show, type_name

BUILTINS = {}


def builtin_assignment_message(name):
    """Builtins are read-only; the same words are used by both engines and the checker."""
    return f"cannot assign to the builtin '{name}' (declare your own with let {name} = ...)"


def builtin(name, arity):
    """Decorator: register a Python function as the Mustard builtin `name`."""

    def register(impl):
        BUILTINS[name] = Builtin(name, arity, impl)
        return impl

    return register


def need(value, kinds, fn, what):
    """Insist that an argument has one of the given Python types."""
    if type(value) not in kinds:
        wanted = " or ".join(TYPE_NAMES[k] for k in kinds)
        raise MustardRuntimeError(f"{fn} expects {what} to be a {wanted}, not {type_name(value)}")
    return value


@builtin("len", 1)
def _len(call, x):
    return len(need(x, (list, str, dict), "len", "its argument"))


@builtin("append", 2)
def _append(call, xs, value):
    need(xs, (list,), "append", "its first argument").append(value)
    return None


@builtin("str", 1)
def _str(call, value):
    return show(value)


@builtin("int", 1)
def _int(call, value):
    if type(value) is int:
        return value
    if type(value) is float:
        if value != value or value in (float("inf"), float("-inf")):
            raise MustardRuntimeError(f"int cannot convert {show(value)}")
        return int(value)  # toward zero: int(-2.5) is -2
    text = need(value, (str,), "int", "its argument").strip()
    digits = text[1:] if text[:1] in ("-", "+") else text
    if not digits or not all("0" <= ch <= "9" for ch in digits):
        raise MustardRuntimeError(f"int cannot convert \"{value}\" (only digits, with an optional sign)")
    return int(text)


@builtin("split", 2)
def _split(call, s, sep):
    need(s, (str,), "split", "its first argument")
    if need(sep, (str,), "split", "the separator") == "":
        raise MustardRuntimeError("split needs a non-empty separator")
    return s.split(sep)


@builtin("join", 2)
def _join(call, xs, sep):
    need(xs, (list,), "join", "its first argument")
    need(sep, (str,), "join", "the separator")
    for item in xs:
        need(item, (str,), "join", "every element")
    return sep.join(xs)


@builtin("lower", 1)
def _lower(call, s):
    return need(s, (str,), "lower", "its argument").lower()


@builtin("range", 2)
def _range(call, start, stop):
    need(start, (int,), "range", "its first argument")
    need(stop, (int,), "range", "its second argument")
    return list(range(start, stop))


@builtin("map", 2)
def _map(call, xs, f):
    return [call(f, [x]) for x in need(xs, (list,), "map", "its first argument")]


@builtin("filter", 2)
def _filter(call, xs, f):
    kept = []
    for x in need(xs, (list,), "filter", "its first argument"):
        verdict = call(f, [x])
        if verdict is not True and verdict is not False:
            raise MustardRuntimeError(f"filter's function must return a Bool, not {type_name(verdict)}")
        if verdict:
            kept.append(x)
    return kept


@builtin("reduce", 3)
def _reduce(call, xs, f, start):
    acc = start
    for x in need(xs, (list,), "reduce", "its first argument"):
        acc = call(f, [acc, x])
    return acc


@builtin("keys", 1)
def _keys(call, record):
    return list(need(record, (dict,), "keys", "its argument"))


@builtin("has", 2)
def _has(call, record, key):
    need(record, (dict,), "has", "its first argument")
    return need(key, (str,), "has", "the key") in record


@builtin("get", 3)
def _get(call, record, key, default):
    need(record, (dict,), "get", "its first argument")
    return record.get(need(key, (str,), "get", "the key"), default)
