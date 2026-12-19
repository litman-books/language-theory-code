"""The Week 4 practical: the corpus, the starter, and the reference checker."""

import contextlib
import io
import os
import unittest

from support import STAGE_DIR

import importlib.util

PRACTICAL = os.path.join(STAGE_DIR, "practical")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def score(checker_path):
    runner = load("run_practical", os.path.join(PRACTICAL, "run_practical.py"))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = runner.main(["--checker", checker_path])
    return status, out.getvalue()


class PracticalTests(unittest.TestCase):
    def test_corpus_is_big_enough(self):
        for folder in ("accept", "reject"):
            files = [n for n in os.listdir(os.path.join(PRACTICAL, folder)) if n.endswith(".mus")]
            self.assertGreaterEqual(len(files), 10, folder)

    def test_every_reject_file_names_its_expected_error(self):
        folder = os.path.join(PRACTICAL, "reject")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                self.assertRegex(fh.readline(), r"^// reject line \d+: \S")

    def test_the_reference_checker_passes_every_file(self):
        status, out = score(os.path.join(STAGE_DIR, "typecheck.py"))
        self.assertEqual(status, 0, out)
        self.assertIn("TOTAL: 28/28 files pass", out)

    def test_the_starter_runs_and_fails_exactly_the_files_its_holes_cover(self):
        status, out = score(os.path.join(PRACTICAL, "typecheck_starter.py"))
        self.assertEqual(status, 1)
        self.assertIn("accept: 12/12 accepted", out)  # the skeleton never rejects a good program
        undetected = sorted(line.split()[1] for line in out.splitlines() if "not detected" in line)
        self.assertEqual(undetected, [
            "reject/r04_if_condition.mus", "reject/r05_while_condition.mus",  # hole (b)
            "reject/r06_call_arity.mus", "reject/r07_call_argument_type.mus",  # hole (a) ...
            "reject/r08_return_type.mus", "reject/r09_missing_return.mus",
            "reject/r13_function_argument_type.mus", "reject/r15_call_non_function.mus",
            "reject/r16_return_without_value.mus",
        ])
        self.assertIn("reject: 0/16 format", out)  # hole (c)

    def test_starter_marks_its_holes(self):
        with open(os.path.join(PRACTICAL, "typecheck_starter.py"), encoding="utf-8") as fh:
            text = fh.read()
        for hole in ("(a)", "(b)", "(c)"):
            self.assertIn("TODO(practical) " + hole, text)

    def test_every_accept_file_also_runs(self):
        from support import run_cli
        folder = os.path.join(PRACTICAL, "accept")
        for name in sorted(os.listdir(folder)):
            with self.subTest(name=name):
                status, _, err = run_cli(os.path.join(folder, name))
                self.assertEqual((status, err), (0, ""))


if __name__ == "__main__":
    unittest.main()
