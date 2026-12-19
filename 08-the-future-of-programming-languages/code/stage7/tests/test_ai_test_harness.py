"""Tests for ai_test_harness.py. Run from the stage directory: python3 -m unittest discover -s tests -v

These tests run the real mustard.py that sits next to ai_test_harness.py.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import contextlib
import io
import json
import tempfile
import unittest

from ai_test_harness import Result, compare_output, find_candidates, format_table, main, run_candidate, summarize

STAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUSTARD = os.path.join(STAGE_DIR, "mustard.py")

# name -> (program, expected output as bytes, or None for "no expected file").
# Expected files are written as bytes so the CRLF one really contains "\r\n".
MIXED = {
    "a_pass.mus": ("print 1 + 2\n", b"3\n"),
    "b_wrong.mus": ("print 1\nprint 2\nprint 21\n", b"1\n2\n13\n"),
    "c_syntax.mus": ("print (\n", b"0\n"),
    "d_runtime.mus": ("print 1 / 0\n", b"0\n"),
    "e_loop.mus": ("while true { }\n", b"\n"),
    "f_orphan.mus": ("print 1\n", None),
    "g_crlf.mus": ('let x = 1\nprint x\nprint "a"\n', b"1\r\na\r\n"),
}


def require_mustard():
    if not os.path.isfile(MUSTARD):
        raise AssertionError(f"these tests need mustard.py next to ai_test_harness.py; not found: {MUSTARD}")


def write_programs(directory, programs, expected_dir=None):
    """Write NAME.mus and (if given) NAME.expected files; expected ones may go elsewhere."""
    for name, (source, expected) in programs.items():
        with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
            fh.write(source)
        if expected is not None:
            with open(os.path.join(expected_dir or directory, name[:-4] + ".expected"), "wb") as fh:
                fh.write(expected)


def run_main(*argv):
    """Call main() and return (exit status, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = main(list(argv))
    return status, out.getvalue(), err.getvalue()


class CompareOutputTests(unittest.TestCase):
    def test_identical_output_passes_with_no_detail(self):
        self.assertEqual(compare_output("3\n", "3\n"), (True, ""))

    def test_crlf_and_trailing_newlines_are_normalized(self):
        self.assertEqual(compare_output("3\r\n4\r\n", "3\n4\n"), (True, ""))
        self.assertEqual(compare_output("3", "3\n\n\n"), (True, ""))

    def test_interior_whitespace_is_never_normalized(self):
        self.assertEqual(compare_output("3 \n", "3\n"), (False, "line 1: expected '3 ' got '3'"))
        self.assertFalse(compare_output("1 2\n", "1  2\n")[0])
        self.assertFalse(compare_output("1\n\n2\n", "1\n2\n")[0])

    def test_detail_names_the_first_differing_line(self):
        self.assertEqual(compare_output("1\n2\n13\n4\n", "1\n2\n21\n5\n"), (False, "line 3: expected '13' got '21'"))

    def test_missing_and_extra_lines(self):
        ok, detail = compare_output("1\n2\n3\n", "1\n")
        self.assertFalse(ok)
        self.assertEqual(detail, "line 2: output ended; 2 expected line(s) missing, first '2'")
        ok, detail = compare_output("1\n", "1\n2\n3\n")
        self.assertFalse(ok)
        self.assertEqual(detail, "line 2: 2 extra line(s) of output, first '2'")

    def test_empty_expected_versus_some_output(self):
        self.assertEqual(compare_output("", ""), (True, ""))
        self.assertEqual(compare_output("", "3\n"), (False, "line 1: 1 extra line(s) of output, first '3'"))
        self.assertEqual(compare_output("3\n", ""),
                         (False, "line 1: output ended; 1 expected line(s) missing, first '3'"))


class FormatTableTests(unittest.TestCase):
    def test_columns_dashes_and_truncation(self):
        long_detail = "line 1: expected '" + "x" * 200 + "'"
        table = format_table([Result("long.mus", "FAIL", 0.5, long_detail, 0),
                              Result("none.mus", "NO-EXPECTED", None, "not run")])
        header, rule, fail_row, none_row = table.splitlines()
        self.assertEqual(header.split(), ["program", "status", "seconds", "detail"])
        self.assertTrue(set(rule) <= {"-", " "})
        self.assertIn("0.50", fail_row)
        self.assertTrue(fail_row.endswith("..."))
        self.assertLess(len(fail_row), 120)
        self.assertEqual(none_row.split()[:3], ["none.mus", "NO-EXPECTED", "-"])

    def test_summarize_with_nothing_judged_has_no_rate(self):
        totals = summarize([Result("a.mus", "NO-EXPECTED", None)])
        self.assertEqual((totals["with_expected"], totals["pass_rate"]), (0, None))


class MixedDirectoryTests(unittest.TestCase):
    """One harness run over every kind of outcome, shared by all the tests in this class
    (the infinite loop costs the whole timeout, so it runs only once)."""

    @classmethod
    def setUpClass(cls):
        require_mustard()
        cls.tmp = tempfile.TemporaryDirectory()
        cands = os.path.join(cls.tmp.name, "cands")
        os.mkdir(cands)
        write_programs(cands, MIXED)
        json_path = os.path.join(cls.tmp.name, "report.json")
        cls.status, cls.out, cls.err = run_main(cands, "--timeout", "2", "--json", json_path)
        with open(json_path, encoding="utf-8") as fh:
            cls.report = json.load(fh)
        cls.by_name = {r["name"]: r for r in cls.report["results"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_each_program_gets_the_right_status(self):
        statuses = {name: r["status"] for name, r in self.by_name.items()}
        self.assertEqual(statuses, {
            "a_pass.mus": "PASS", "b_wrong.mus": "FAIL", "c_syntax.mus": "ERROR", "d_runtime.mus": "ERROR",
            "e_loop.mus": "TIMEOUT", "f_orphan.mus": "NO-EXPECTED", "g_crlf.mus": "PASS"})

    def test_results_are_sorted_by_name(self):
        self.assertEqual([r["name"] for r in self.report["results"]], sorted(MIXED))

    def test_fail_detail_shows_the_first_differing_line(self):
        self.assertEqual(self.by_name["b_wrong.mus"]["detail"], "line 3: expected '13' got '21'")
        self.assertEqual(self.by_name["b_wrong.mus"]["exit_code"], 0)

    def test_error_detail_names_the_kind_from_the_exit_status(self):
        syntax, runtime = self.by_name["c_syntax.mus"], self.by_name["d_runtime.mus"]
        self.assertEqual(syntax["exit_code"], 65)
        self.assertTrue(syntax["detail"].startswith("static error: c_syntax.mus:"), syntax["detail"])
        self.assertEqual(runtime["exit_code"], 70)
        self.assertTrue(runtime["detail"].startswith("runtime error: d_runtime.mus:"), runtime["detail"])

    def test_timeout_and_no_expected_have_no_exit_code(self):
        loop, orphan = self.by_name["e_loop.mus"], self.by_name["f_orphan.mus"]
        self.assertIsNone(loop["exit_code"])
        self.assertGreaterEqual(loop["seconds"], 1.5)
        self.assertLess(loop["seconds"], 30)
        self.assertIsNone(orphan["exit_code"])
        self.assertIsNone(orphan["seconds"])  # it was never run

    def test_counts_pass_rate_and_exit_status(self):
        totals = self.report["totals"]
        self.assertEqual(totals["counts"], {"PASS": 2, "FAIL": 1, "ERROR": 2, "TIMEOUT": 1, "NO-EXPECTED": 1})
        self.assertEqual((totals["programs"], totals["with_expected"], totals["pass_rate"]), (7, 6, 33.3))
        self.assertEqual(self.status, 1)

    def test_table_and_totals_line_are_printed(self):
        self.assertEqual(self.out.splitlines()[0].split(), ["program", "status", "seconds", "detail"])
        for name in MIXED:
            self.assertIn(name, self.out)
        totals = "7 programs: 2 PASS, 1 FAIL, 2 ERROR, 1 TIMEOUT, 1 NO-EXPECTED; pass rate 33.3% (2 of 6)"
        self.assertIn(totals, self.out)

    def test_json_records_have_exactly_the_documented_fields(self):
        for record in self.report["results"]:
            self.assertEqual(set(record), {"name", "status", "seconds", "detail", "exit_code"})


class RunTests(unittest.TestCase):
    """Smaller runs, each in its own temporary directory."""

    def setUp(self):
        require_mustard()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # realpath: a temporary directory may sit behind a symlink, and relpath() works on the text.
        self.dir = os.path.realpath(self.tmp.name)

    def test_run_candidate_returns_a_result(self):
        write_programs(self.dir, {"ok.mus": ('print "hi"\n', None)})
        result = run_candidate(os.path.join(self.dir, "ok.mus"), "hi\n", MUSTARD, timeout=10)
        self.assertIsInstance(result, Result)
        self.assertEqual((result.name, result.status, result.exit_code, result.detail), ("ok.mus", "PASS", 0, ""))

    def test_all_passing_with_a_separate_expected_dir_exits_0(self):
        cands, expected = os.path.join(self.dir, "cands"), os.path.join(self.dir, "expected")
        os.mkdir(cands)
        os.mkdir(expected)
        write_programs(cands, {"one.mus": ("print 1 + 2\n", b"3\n"), "two.mus": ("print 2 + 4\n", b"6\n")}, expected)
        self.assertEqual(find_candidates(cands), [os.path.join(cands, "one.mus"), os.path.join(cands, "two.mus")])
        status, out, _ = run_main(cands, "--expected-dir", expected)
        self.assertEqual(status, 0)
        self.assertIn("pass rate 100.0% (2 of 2)", out)

    def test_relative_paths_work_even_though_the_child_changes_directory(self):
        os.mkdir(os.path.join(self.dir, "cands"))
        write_programs(os.path.join(self.dir, "cands"), {"one.mus": ("print 1 + 2\n", b"3\n")})
        with contextlib.chdir(self.dir):
            status, out, err = run_main("cands", "--mustard", os.path.relpath(MUSTARD, self.dir))
        self.assertEqual(status, 0, out + err)

    def test_verbose_shows_a_diff_for_fail_and_stderr_for_error(self):
        write_programs(self.dir, {"bad.mus": ("print 21\n", b"13\n"), "boom.mus": ("print 1 / 0\n", b"0\n")})
        status, out, _ = run_main(self.dir, "--verbose")
        self.assertEqual(status, 1)
        self.assertIn("--- bad.mus expected", out)
        self.assertIn("+++ bad.mus actual", out)
        self.assertIn("-13", out)
        self.assertIn("+21", out)
        self.assertIn("boom.mus stderr (exit 70)", out)
        self.assertIn("runtime error", out)

    def test_vm_flag_is_passed_only_when_asked(self):
        # Stage 2 has no --vm, so a stand-in mustard.py that prints its arguments checks the command line.
        stub = os.path.join(self.dir, "echo_args.py")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write('import sys\nprint(" ".join(sys.argv[1:]))\n')
        write_programs(self.dir, {"prog.mus": ("print 1\n", None)})
        program = os.path.join(self.dir, "prog.mus")
        self.assertEqual(run_candidate(program, "--vm prog.mus\n", stub, 10, use_vm=True).status, "PASS")
        self.assertEqual(run_candidate(program, "prog.mus\n", stub, 10, use_vm=False).status, "PASS")

    def test_no_expected_files_at_all_warns(self):
        write_programs(self.dir, {"one.mus": ("print 1\n", None)})
        status, out, err = run_main(self.dir)
        self.assertEqual(status, 0)  # no judged program failed; the warning carries the news
        self.assertIn("pass rate n/a", out)
        self.assertIn("--expected-dir", err)


class UsageTests(unittest.TestCase):
    def test_missing_directory_returns_2(self):
        status, _, err = run_main(os.path.join(tempfile.gettempdir(), "no-such-dir-for-harness-tests"))
        self.assertEqual(status, 2)
        self.assertIn("not a directory", err)

    def test_directory_without_programs_returns_2(self):
        with tempfile.TemporaryDirectory() as empty:
            status, _, err = run_main(empty, "--mustard", MUSTARD)
        self.assertEqual(status, 2)
        self.assertIn("no .mus files", err)

    def test_missing_mustard_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_programs(tmp, {"one.mus": ("print 1\n", b"1\n")})
            status, _, err = run_main(tmp, "--mustard", os.path.join(tmp, "missing.py"))
        self.assertEqual(status, 2)
        self.assertIn("mustard.py not found", err)


if __name__ == "__main__":
    unittest.main()
