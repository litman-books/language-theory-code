"""rc_cycle.py -- CPython's own reference counting leaks a cycle until gc runs. (Chapter 4.)

    python3 rc_cycle.py

Standard library only. The printed messages come from weakref.finalize, which runs
the moment an object is reclaimed.
"""
import gc
import sys
import weakref


class Node:
    def __init__(self, name):
        self.name, self.other = name, None


gc.disable()                                   # reference counting only, for now
a, b = Node("A"), Node("B")
a.other, b.other = b, a                        # A -> B and B -> A: a cycle
weakref.finalize(a, print, "  A reclaimed")
weakref.finalize(b, print, "  B reclaimed")
print("references to A:", sys.getrefcount(a) - 1)  # minus getrefcount's own argument
del a, b                                       # the program can no longer reach either
print("after del a, b: nothing reclaimed (each count is still 1)")
print("running gc.collect():")
gc.collect()                                   # the cycle detector finds the pair
print("done")
