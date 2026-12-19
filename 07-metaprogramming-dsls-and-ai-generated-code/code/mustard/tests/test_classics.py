"""The classic problems in ../classics (if present) must print their .expected output on
both engines, and their Python twins in ../classics/compare must print the same."""

import os
import subprocess
import sys
import unittest

from support import STAGE_DIR, run, run_vm

CLASSICS = os.path.join(os.path.dirname(STAGE_DIR), "classics")


@unittest.skipUnless(os.path.isdir(CLASSICS), "the classics/ directory is not next to this stage")
class ClassicsTests(unittest.TestCase):
    def programs(self):
        names = sorted(f[:-4] for f in os.listdir(CLASSICS) if f.endswith(".mus"))
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            with open(os.path.join(CLASSICS, name + ".mus"), encoding="utf-8") as fh:
                source = fh.read()
            with open(os.path.join(CLASSICS, name + ".expected"), encoding="utf-8") as fh:
                expected = fh.read()
            yield name, source, expected

    def test_every_classic_on_both_engines(self):
        for name, source, expected in self.programs():
            with self.subTest(classic=name):
                self.assertEqual(run(source), expected)
                self.assertEqual(run_vm(source), expected)

    def test_every_python_twin_prints_the_same(self):
        for name, _, expected in self.programs():
            with self.subTest(classic=name):
                twin = os.path.join(CLASSICS, "compare", name + ".py")
                proc = subprocess.run([sys.executable, twin], capture_output=True, text=True, timeout=120)
                self.assertEqual((proc.returncode, proc.stdout), (0, expected))

    def test_run_compare_quick(self):
        script = os.path.join(CLASSICS, "compare", "run_compare.py")
        proc = subprocess.run([sys.executable, script, "--warmup", "0", "--repeat", "1"],
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("fib_memo", proc.stdout)
        self.assertNotIn("WRONG", proc.stdout)


if __name__ == "__main__":
    unittest.main()
