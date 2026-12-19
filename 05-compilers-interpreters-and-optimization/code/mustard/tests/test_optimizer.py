"""The optimizer must change speed, never meaning."""

import contextlib
import io
import os
import unittest

from support import STAGE_DIR, parse, tokenize

from ast_nodes import dump
from bytecode import JUMP
from compiler import compile_program
from optimizer import optimize_tree, thread_jumps


def optimized(source):
    return dump(optimize_tree(parse(tokenize(source))))


class FoldingTests(unittest.TestCase):
    def test_arithmetic_is_folded(self):
        self.assertIn("Number 86400", optimized("print 60 * 60 * 24"))

    def test_folding_uses_mustard_semantics(self):
        self.assertIn("Number -4", optimized("print -7 / 2"))
        self.assertIn('String "ab"', optimized('print "a" + "b"'))
        self.assertIn("Bool false", optimized("print 1 == 2"))

    def test_errors_are_not_folded_away(self):
        tree = optimized("print 1 / 0")
        self.assertIn("Binary /", tree)
        self.assertIn("Number 0", tree)

    def test_partial_folding(self):
        tree = optimized("print x + 2 * 3")
        self.assertIn("Name x", tree)
        self.assertIn("Number 6", tree)

    def test_logical_folding_keeps_strictness(self):
        self.assertIn("Bool false", optimized("print false and x"))
        self.assertIn("Logical and", optimized("print true and x"))  # x may not be a Bool


class DeadBranchTests(unittest.TestCase):
    def test_if_true_keeps_only_the_then_block(self):
        tree = optimized('if 1 < 2 { print "yes" } else { print "no" }')
        self.assertIn('String "yes"', tree)
        self.assertNotIn('String "no"', tree)
        self.assertIn("Block", tree)  # still a block: its variables keep their scope

    def test_if_false_without_else_disappears(self):
        self.assertEqual(optimized("if false { print 1 }"), "Program []")

    def test_while_false_disappears(self):
        self.assertEqual(optimized("while 2 < 1 { print 1 }"), "Program []")

    def test_non_bool_constant_condition_is_kept(self):
        self.assertIn("If", optimized("if 1 { print 1 }"))


class PeepholeTests(unittest.TestCase):
    def test_jump_to_jump_is_threaded(self):
        source = "let i = 0\nwhile i < 3 {\n  i = i + 1\n  if i == 2 { print i } else { print 0 }\n}"
        script = compile_program(parse(tokenize(source)))
        self.assertEqual(thread_jumps(script), 1)
        code = script.chunk.code
        for op, target in code:
            if op == JUMP and target < len(code):
                self.assertNotEqual(code[target][0], JUMP)


class BenchTests(unittest.TestCase):
    def test_bench_quick_run(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("bench", os.path.join(STAGE_DIR, "bench.py"))
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = bench.main(["--quick", "--warmup", "0", "--repeat", "2"])
        self.assertEqual(status, 0)
        self.assertIn("machine:", out.getvalue())
        self.assertEqual(out.getvalue().count("vm -O"), 4)  # one row per program


if __name__ == "__main__":
    unittest.main()
