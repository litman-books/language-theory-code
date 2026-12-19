#!/usr/bin/env python3
"""heap_sim.py -- reference counting versus mark-and-sweep on a toy heap. (Stage 4, standalone.)

Runs one sequence of heap operations against two toy heaps side by side, one managed by
reference counting and one by mark-and-sweep, and prints a table after every step so
you can see exactly where the two collectors disagree:

    python3 heap_sim.py                 the built-in demonstrations
    python3 heap_sim.py --script FILE   your own sequence of heap operations

Standard library only.

The heap is the memory where a program keeps objects whose lifetime is not
tied to one function call.  A reference is a pointer to an object, held by
another object or by the program itself.  The root set is the references the
program uses directly (stack variables, globals).  An object is reachable if a
chain of references leads to it from a root; one that is not can never be
used again, so a collector may free it.

Reference counting stores in each object how many references point at it,
from roots or from other objects: creating a reference increments the target's
count and destroying one decrements it.  At zero nothing can reach the object,
so it is freed at once; that destroys its outgoing references, which
decrements their targets and may free them too (a cascade).  The cost is
spread across every pointer write rather than arriving as one pause.  But a
cycle (A points to B, B points to A) holds both counts at one or more, so when
the last outside reference goes away neither reaches zero and both leak.

Mark-and-sweep does no work on pointer writes.  When the collector runs
(typically when memory runs short; here, at `collect`), it follows references
from the roots and marks everything it reaches, then sweeps the whole heap and
frees whatever is unmarked.  Reachability, not counting, decides what lives,
so cycles are reclaimed.  The price: a simple collector pauses the program
while it runs; marking visits every reachable object, sweeping every object.

Real systems combine the ideas.  CPython frees most objects by reference
counting and runs a separate cycle detector (the gc module) for unreachable
cycles.  Many JVMs and JavaScript engines use tracing collectors, usually
generational ones that trace young objects often and old ones rarely.

Simulator rules (each is tested): `new` does not root the object, and its
count starts at 0.  Only a decrement to zero frees, so it lives until its count
first falls from 1 to 0 (forever, if never referenced); mark-and-sweep frees it
at any `collect` that cannot reach it.  A root is one incoming reference, and
repeats count: `link A B` twice is two references, and each `unlink` removes
one.  Names are never reused; naming a freed object raises HeapError.
"""

import argparse
import sys
import textwrap
from dataclasses import dataclass, field

# The script language: each command and how many names it takes.
OPERATIONS = {"new": 1, "root": 1, "unroot": 1, "link": 2, "unlink": 2, "collect": 0}


class HeapError(Exception):
    """A refused operation; run_script() keeps the output before it in `transcript`."""
    transcript = ""


@dataclass
class HeapObject:
    """One heap object.  Like a real object header, it holds a count and a mark bit."""
    name: str
    refs: list[str] = field(default_factory=list)  # outgoing, in link order
    count: int = 0  # the reference count; used only by RefCountHeap
    marked: bool = False  # the mark bit; used only by MarkSweepHeap
    freed: bool = False


class Heap:
    """Objects, roots and pointer operations shared by both heaps.  Subclasses
    differ only in _gained/_lost (a reference created/destroyed) and collect()."""
    kind = "a heap"  # names the collector in "A was freed by ..." messages

    def __init__(self):
        self.objects: dict[str, HeapObject] = {}  # insertion order = allocation order
        self.roots: list[str] = []  # a multiset: two `root A` need two `unroot A`
        self.last_marked: list[str] = []  # for display: what the last mark reached

    def is_live(self, name):
        return name in self.objects and not self.objects[name].freed

    def live(self):
        return {name for name, obj in self.objects.items() if not obj.freed}

    def check(self, op, args):
        """Raise HeapError if `op args` is illegal here; change nothing.  This
        lets the driver run an operation on both heaps or on neither."""
        if op == "new":
            if args[0] in self.objects:
                raise HeapError(f"{args[0]} already exists (names are never reused)")
            return
        for name in args:
            if name not in self.objects:
                raise HeapError(f"{name} was never allocated")
            if self.objects[name].freed:
                raise HeapError(f"{name} was freed by {self.kind}")
        if op == "unroot" and args[0] not in self.roots:
            raise HeapError(f"{args[0]} is not a root")
        if op == "unlink" and args[1] not in self.objects[args[0]].refs:
            raise HeapError(f"{args[0]} has no reference to {args[1]}")

    def new(self, name):
        self.check("new", [name])
        self.objects[name] = HeapObject(name)

    def root(self, name):
        self.check("root", [name])
        self.roots.append(name)
        self._gained(name)

    def unroot(self, name):
        self.check("unroot", [name])
        self.roots.remove(name)  # removes one occurrence
        self._lost(name)

    def link(self, src, dst):
        self.check("link", [src, dst])
        self.objects[src].refs.append(dst)
        self._gained(dst)

    def unlink(self, src, dst):
        self.check("unlink", [src, dst])
        # Remove the edge BEFORE the count changes: in `unlink A A` the count may
        # hit zero and free A, and the cascade must not decrement this edge again.
        self.objects[src].refs.remove(dst)
        self._lost(dst)

    def collect(self):
        """Return (mark order, swept names).  The base heap never traces."""
        return [], []

    def _gained(self, name):
        """Hook: a reference to `name` was just created."""

    def _lost(self, name):
        """Hook: a reference to `name` was just destroyed."""


class RefCountHeap(Heap):
    """Frees an object the instant its count drops to zero.  No cycle detector."""
    kind = "reference counting"

    def refcount(self, name):
        return self.objects[name].count

    def _gained(self, name):
        self.objects[name].count += 1

    def _lost(self, name):
        obj = self.objects[name]
        obj.count -= 1
        if obj.count == 0:  # only a decrement frees; see the module docstring
            self._free_cascade(name)

    def _free_cascade(self, first):
        # Freeing an object destroys its outgoing references, which may drop
        # more counts to zero, and so on.  Written recursively (free B from
        # inside free A), each link of a chain costs one call frame, so a chain
        # longer than about 1000 objects (Python's default recursion limit, see
        # sys.getrecursionlimit()) raises RecursionError.  A worklist does not.
        worklist = [first]
        while worklist:
            obj = self.objects[worklist.pop()]
            obj.freed = True
            for target in obj.refs:
                self.objects[target].count -= 1
                if self.objects[target].count == 0:
                    worklist.append(target)
            obj.refs.clear()  # a freed object holds no references


class MarkSweepHeap(Heap):
    """Ignores pointer writes entirely; frees garbage only in collect()."""
    kind = "mark-and-sweep"

    def collect(self):
        # Mark: depth-first from the roots with an explicit stack (deep chains,
        # as in _free_cascade).  The mark bit doubles as the "visited" flag, so
        # tracing a cycle stops instead of looping forever.
        order = []
        stack = list(reversed(self.roots))  # reversed: the first root is traced first
        while stack:
            obj = self.objects[stack.pop()]
            if not obj.marked:
                obj.marked = True
                order.append(obj.name)
                stack.extend(reversed(obj.refs))  # reversed: children in link order
        # Sweep: visit every object in the heap, reachable or not.
        swept = []
        for obj in self.objects.values():
            if obj.marked:
                obj.marked = False  # a survivor; clear the bit for the next collect
            elif not obj.freed:
                obj.freed = True  # unmarked means unreachable: free it
                obj.refs.clear()
                swept.append(obj.name)
        self.last_marked = order
        return order, swept


def reachable(heap, starts=None):
    """Names reachable from `starts` (default: the roots), starts included."""
    seen, stack = set(), list(heap.roots if starts is None else starts)
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(heap.objects[name].refs)
    return seen


def unreachable(heap) -> set:
    """Live objects no chain of references from a root reaches: garbage.
    For a RefCountHeap these are exactly the objects it has leaked."""
    return heap.live() - reachable(heap)


def _leak_reason(heap, leaked):
    """Say why reference counting kept the leaked objects alive."""
    # n is on a cycle exactly when n can be reached from its own targets.
    cyc = [n for n in leaked if n in reachable(heap, heap.objects[n].refs)]
    one = all(cyc[0] in reachable(heap, [n]) and n in reachable(heap, [cyc[0]]) for n in cyc)
    zero = [n for n in leaked if heap.objects[n].count == 0]
    groups = [(names, why) for names, why in [
        (cyc, "a cycle no root can reach" if one else "cycles no root can reach"),
        ([n for n in leaked if n not in cyc + zero], "held only by other leaked objects"),
        (zero, "never referenced, and only a decrement frees")] if names]
    if len(groups) == 1:
        return f" ({groups[0][1]})"
    return " (" + "; ".join(", ".join(names) + ": " + why for names, why in groups) + ")"


def _verdict(rc, ms):
    garbage, pending = unreachable(rc), unreachable(ms)
    leaked = [n for n in rc.objects if n in garbage]  # allocation order
    text = "leaked by reference counting: "
    text += (", ".join(leaked) + _leak_reason(rc, leaked)) if leaked else "nothing"
    waiting = ", ".join(n for n in ms.objects if n in pending)
    return text + "; mark-and-sweep " + (
        f"frees {waiting} at the next collect" if waiting else "holds no garbage")


def _table(rc, ms):
    """One row per object ever allocated; both heaps use the same names."""
    width = max([3] + [len(name) for name in rc.objects])
    lines = ["    " + "obj".ljust(width) + "  count  RC     MS      refs"]
    for name in rc.objects:
        r, m = rc.objects[name], ms.objects[name]
        rc_status = "freed" if r.freed else "live"
        ms_status = "freed" if m.freed else ("marked" if name in ms.last_marked else "live")
        refs = ", ".join(m.refs if r.freed else r.refs) or "-"  # same where both live
        lines.append(f"    {name:<{width}}  {r.count:>5}  {rc_status:<6} {ms_status:<7} {refs}")
    lines.append("    roots: " + (", ".join(rc.roots) or "(none)"))
    return lines


def parse_script(text):
    """Parse every line first, so a typo on line 40 is reported before line 1
    runs.  Returns a list of (line number, command, [names])."""
    steps = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        words = raw.split("#", 1)[0].split()  # drop any comment, then split
        if not words:
            continue
        op, args = words[0], words[1:]
        if op not in OPERATIONS:
            expected = ", ".join(OPERATIONS)
            raise HeapError(f"line {lineno}: unknown command {op!r}; expected one of: {expected}")
        if len(args) != OPERATIONS[op]:
            raise HeapError(f"line {lineno}: {op} takes {OPERATIONS[op]} name(s), got {len(args)}")
        steps.append((lineno, op, args))
    return steps


def run_script(text) -> str:
    """Run a script on a fresh RefCountHeap and MarkSweepHeap; return the transcript."""
    steps = parse_script(text)
    rc, ms = RefCountHeap(), MarkSweepHeap()
    out = ["key: RC = reference counting, MS = mark-and-sweep; "
           "marked = reached by the last collect"]
    for lineno, op, args in steps:
        command = " ".join([op] + args)
        try:
            for heap in (rc, ms):  # both heaps accept the operation, or neither runs it
                heap.check(op, args)
        except HeapError as err:
            error = HeapError(f"line {lineno}: {command}: {err}")
            error.transcript = "\n".join(out) + "\n"
            raise error from None
        out.append(f"[line {lineno}] {command}")
        was_live = rc.live()
        getattr(rc, op)(*args)
        result = getattr(ms, op)(*args)  # only collect returns something
        freed = [n for n in rc.objects if n in was_live and not rc.is_live(n)]
        if freed:
            out.append("    reference counting freed: " + ", ".join(freed))
        if op == "collect":
            marked, swept = result
            out.append("    mark order: " + (", ".join(marked) or "(nothing reachable)"))
            out.append("    swept: " + (", ".join(swept) or "nothing"))
        out.extend(_table(rc, ms))
    out.append("verdict: " + _verdict(rc, ms))
    return "\n".join(out) + "\n"


DEMOS = [
    ("Demo 1: a chain",
     "The root points to A, A to B, and B to C. When the root lets go, both collectors "
     "free all three: reference counting at once, mark-and-sweep only at collect.",
     "new A\nnew B\nnew C\nroot A\nlink A B\nlink B C\ncollect\nunroot A\ncollect\n"),
    ("Demo 2: a cycle",
     "The root points to A, and A and B point to each other. When the root lets go, "
     "each still holds the other's count at 1, so only mark-and-sweep frees them.",
     "new A\nnew B\nroot A\nlink A B\nlink B A\ncollect\nunroot A\ncollect\n"),
    ("Demo 3: a self-loop",
     "A points to itself and is otherwise held only by the root. When the root lets "
     "go, A's own reference keeps its count at 1, so only mark-and-sweep frees it.",
     "new A\nroot A\nlink A A\ncollect\nunroot A\ncollect\n"),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reference counting vs mark-and-sweep.")
    parser.add_argument("--script", metavar="FILE", help="run your own heap operations "
                        "(new, root, unroot, link, unlink, collect; # starts a comment)")
    args = parser.parse_args(argv)
    try:
        if args.script:
            with open(args.script, encoding="utf-8") as handle:
                print(run_script(handle.read()), end="")
        else:
            for number, (title, why, script) in enumerate(DEMOS):
                print(("\n" if number else "") + f"== {title} ==")
                print(textwrap.fill(why, width=78) + "\n")
                print(run_script(script), end="")
    except (HeapError, OSError) as err:  # a clean message, not a traceback
        print(getattr(err, "transcript", ""), end="", flush=True)  # before stderr
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
