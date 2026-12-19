"""Tests for heap_sim.py. Run from the stage4 directory: python3 -m unittest discover -s tests -v"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import contextlib
import io
import random
import unittest
from collections import Counter

from heap_sim import HeapError, MarkSweepHeap, RefCountHeap, main, run_script, unreachable

CYCLE = "new A\nnew B\nroot A\nlink A B\nlink B A\nunroot A\ncollect\n"


def both(*commands):
    """Apply the same commands to a fresh reference-counting heap and a fresh
    mark-and-sweep heap, and return (rc, ms)."""
    rc, ms = RefCountHeap(), MarkSweepHeap()
    for command in commands:
        op, *args = command.split()
        for heap in (rc, ms):
            getattr(heap, op)(*args)
    return rc, ms


def reachable_from_roots(heap):
    """The test's own traversal, independent of the code under test."""
    seen, frontier = set(), list(heap.roots)
    while frontier:
        name = frontier.pop()
        if name not in seen:
            seen.add(name)
            frontier.extend(heap.objects[name].refs)
    return seen


class CollectorTests(unittest.TestCase):
    def test_chain_freed_by_both(self):
        rc, ms = both("new A", "new B", "new C", "root A", "link A B", "link B C", "unroot A")
        self.assertEqual(rc.live(), set())  # freed at once, by the cascade
        self.assertEqual(ms.live(), {"A", "B", "C"})  # waits for collect
        self.assertEqual(unreachable(ms), {"A", "B", "C"})
        self.assertEqual(ms.collect(), ([], ["A", "B", "C"]))
        self.assertEqual(ms.live(), set())

    def test_cycle_leaked_by_rc_collected_by_mark_sweep(self):
        rc, ms = both(*CYCLE.splitlines())
        self.assertEqual(rc.live(), {"A", "B"})
        self.assertEqual((rc.refcount("A"), rc.refcount("B")), (1, 1))
        self.assertEqual(unreachable(rc), {"A", "B"})
        self.assertEqual(ms.live(), set())
        self.assertEqual(unreachable(ms), set())
        out = run_script(CYCLE)
        self.assertIn("swept: A, B", out)
        self.assertIn("leaked by reference counting: A, B (a cycle no root can reach)", out)

    def test_self_loop(self):
        rc, ms = both("new A", "root A", "link A A", "unroot A", "collect")
        self.assertTrue(rc.is_live("A"))
        self.assertEqual(rc.refcount("A"), 1)  # its own reference keeps it alive
        self.assertEqual(unreachable(rc), {"A"})
        self.assertEqual(ms.live(), set())

    def test_removing_a_self_reference_frees(self):
        rc, _ = both("new A", "link A A", "unlink A A")
        self.assertFalse(rc.is_live("A"))
        self.assertEqual(rc.refcount("A"), 0)

    def test_duplicate_references_count_twice(self):
        rc, _ = both("new A", "new B", "root A", "link A B", "link A B")
        self.assertEqual(rc.refcount("B"), 2)
        self.assertEqual(rc.objects["A"].refs, ["B", "B"])
        rc.unlink("A", "B")
        self.assertEqual((rc.refcount("B"), rc.is_live("B")), (1, True))
        rc.unlink("A", "B")
        self.assertFalse(rc.is_live("B"))
        rc.root("A")  # a second root reference: A now has count 2
        rc.unroot("A")
        self.assertTrue(rc.is_live("A"))

    def test_new_object_lives_until_a_decrement_reaches_zero(self):
        rc, ms = both("new A")
        self.assertEqual((rc.refcount("A"), rc.is_live("A")), (0, True))
        self.assertEqual(unreachable(rc), {"A"})  # count 0 is not enough to free it
        self.assertEqual(ms.collect(), ([], ["A"]))  # mark-and-sweep sweeps it
        rc.root("A")
        rc.unroot("A")  # the count falls from 1 to 0: now it is freed
        self.assertFalse(rc.is_live("A"))
        out = run_script("new A\n")
        self.assertIn("A (never referenced, and only a decrement frees)", out)
        self.assertIn("mark-and-sweep frees A at the next collect", out)

    def test_verdict_explains_each_kind_of_leak(self):
        # Two separate cycles (A-B, E-F), C hanging off the first, and two
        # objects (D, G) that were never referenced at all.
        out = run_script("new A\nnew B\nnew C\nnew D\nnew E\nnew F\nroot A\nlink A B\n"
                         "link B A\nlink B C\nnew G\nlink E F\nlink F E\nunroot A\n")
        self.assertIn("leaked by reference counting: A, B, C, D, E, F, G "
                      "(A, B, E, F: cycles no root can reach; "
                      "C: held only by other leaked objects; "
                      "D, G: never referenced, and only a decrement frees)", out)

    def test_mark_order_is_depth_first_in_link_order(self):
        _, ms = both("new A", "new B", "new C", "new D", "root A",
                     "link A B", "link A C", "link B D", "link D A")
        self.assertEqual(ms.collect(), (["A", "B", "D", "C"], []))

    def test_long_chain_frees_without_recursion_error(self):
        n = 10_000
        self.assertGreater(n, sys.getrecursionlimit())  # recursion would fail here
        names = [f"N{i}" for i in range(n)]
        rc, ms = RefCountHeap(), MarkSweepHeap()
        for heap in (rc, ms):
            for name in names:
                heap.new(name)
            heap.root(names[0])
            for src, dst in zip(names, names[1:]):
                heap.link(src, dst)
        self.assertEqual(len(ms.collect()[0]), n)  # mark walks the whole chain
        self.assertEqual(unreachable(rc), set())
        rc.unroot(names[0])
        ms.unroot(names[0])
        self.assertEqual(rc.live(), set())  # one decrement cascaded through all
        self.assertEqual(len(unreachable(ms)), n)
        self.assertEqual(len(ms.collect()[1]), n)


class ErrorTests(unittest.TestCase):
    def test_unlink_of_missing_reference_is_an_error(self):
        rc = RefCountHeap()
        rc.new("A")
        rc.new("B")
        with self.assertRaisesRegex(HeapError, "A has no reference to B"):
            rc.unlink("A", "B")
        with self.assertRaisesRegex(HeapError, "A is not a root"):
            rc.unroot("A")
        with self.assertRaisesRegex(HeapError, "Z was never allocated"):
            rc.link("A", "Z")
        with self.assertRaisesRegex(HeapError, "already exists"):
            rc.new("A")

    def test_using_a_freed_object_is_an_error(self):
        rc, ms = both("new A", "new B", "root A", "unroot A", "collect")
        with self.assertRaisesRegex(HeapError, "A was freed by reference counting"):
            rc.link("B", "A")
        with self.assertRaisesRegex(HeapError, "A was freed by mark-and-sweep"):
            ms.root("A")
        self.assertEqual((rc.objects["B"].refs, rc.refcount("B")), ([], 0))  # nothing changed

    def test_script_error_names_the_line_and_the_collector(self):
        # After the collect, mark-and-sweep has freed the cycle but reference
        # counting has not, so the script must stop before touching either heap.
        with self.assertRaises(HeapError) as caught:
            run_script(CYCLE + "link A B\n")
        self.assertIn("line 8: link A B: A was freed by mark-and-sweep", str(caught.exception))
        self.assertIn("[line 7] collect", caught.exception.transcript)

    def test_parser_rejects_unknown_command_with_line_number(self):
        with self.assertRaisesRegex(HeapError, r"^line 3: unknown command 'frobnicate'"):
            run_script("new A\n# a comment\nfrobnicate A\n")
        with self.assertRaisesRegex(HeapError, r"^line 2: link takes 2 name\(s\), got 1"):
            run_script("new A\nlink A\n")


class RandomizedTest(unittest.TestCase):
    def test_mark_sweep_never_frees_anything_reachable(self):
        rng = random.Random(4)  # fixed seed: the same run every time
        rc, ms = RefCountHeap(), MarkSweepHeap()
        made = collects = leaked = 0
        for _ in range(3000):
            usable = [n for n in rc.objects if rc.is_live(n) and ms.is_live(n)]
            roll = rng.random()
            if roll < 0.15 or len(usable) < 2:
                op, args = "new", [f"O{made}"]
                made += 1
            elif roll < 0.30:
                op, args = "root", [rng.choice(usable)]
            elif roll < 0.45 and rc.roots:
                op, args = "unroot", [rng.choice(rc.roots)]
            elif roll < 0.75:
                op, args = "link", [rng.choice(usable), rng.choice(usable)]
            elif roll < 0.92:
                edges = [(s, d) for s in usable for d in rc.objects[s].refs]
                if not edges:
                    continue
                op, args = "unlink", list(rng.choice(edges))
            else:
                op, args = "collect", []
            for heap in (rc, ms):
                getattr(heap, op)(*args)
            reach = reachable_from_roots(ms)
            self.assertLessEqual(reach, ms.live())  # nothing reachable is ever freed
            self.assertEqual(reachable_from_roots(rc), reach)
            # Every live count equals its incoming references (roots + links).
            incoming = Counter(rc.roots)
            for name in rc.live():
                incoming.update(rc.objects[name].refs)
            self.assertEqual({n: rc.refcount(n) for n in rc.live()},
                             {n: incoming[n] for n in rc.live()})
            if op == "collect":
                collects += 1
                self.assertEqual(ms.live(), reach)  # exactly the reachable set
                self.assertLessEqual(reach, rc.live())  # RC keeps a superset
                leaked += len(rc.live() - reach)
        self.assertGreater(collects, 10)  # the test really exercised collect
        self.assertGreater(leaked, 0)  # ...and really saw reference counting leak


class MainTest(unittest.TestCase):
    def test_demos_run_and_print_three_verdicts(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main([]), 0)
        out = buffer.getvalue()
        self.assertEqual(out.count("verdict: "), 3)
        self.assertIn("verdict: leaked by reference counting: nothing", out)
        self.assertIn("leaked by reference counting: A, B (a cycle no root can reach)", out)
        self.assertIn("leaked by reference counting: A (a cycle no root can reach)", out)
        self.assertIn("mark order: A, B, C", out)


if __name__ == "__main__":
    unittest.main()
