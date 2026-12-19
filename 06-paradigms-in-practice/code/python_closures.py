"""python_closures.py -- how Python answers the questions Mustard answers in Week 6.

    python3 python_closures.py

1. Closures in a loop: Python's comprehension variable is ONE variable, so every
   lambda sees its last value (Mustard's shared i). A default argument copies the
   value at creation time (capture by value, done by hand).
2. Where a captured variable lives: CPython moves it into a CELL object shared by the
   function that made it and every closure that uses it.
3. Pattern matching (Python 3.10+): match a record's SHAPE and bind its parts.
"""

shared = [lambda: i for i in range(3)]
by_value = [lambda i=i: i for i in range(3)]
print("one shared i:     ", [f() for f in shared])
print("copied by default:", [f() for f in by_value])


def make_counter():
    count = 0

    def step():
        nonlocal count
        count += 1
        return count

    return step


c = make_counter()
c()
c()
print("free variables:", c.__code__.co_freevars)
print("the cell holds:", c.__closure__[0].cell_contents)


def describe(order):
    match order:
        case {"qty": 0}:
            return "nothing to order"
        case {"name": name, "qty": qty} if qty >= 20:
            return f"{name}: bulk order of {qty}"
        case {"name": name, "qty": qty}:
            return f"{name}: order {qty}"
        case _:
            return "not an order"


for o in [{"name": "widget", "qty": 21}, {"name": "gizmo", "qty": 9}, {"name": "gadget", "qty": 0}, "oops"]:
    print(describe(o))
