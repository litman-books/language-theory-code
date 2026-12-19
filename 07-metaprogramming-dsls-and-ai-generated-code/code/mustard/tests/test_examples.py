"""Run every example program and the command line itself, end to end."""

import os
import unittest

from support import example_programs, run_cli, stem


class ExampleTests(unittest.TestCase):
    def test_every_example_prints_its_expected_output(self):
        programs = example_programs()
        self.assertTrue(programs, "no examples found")
        for path in programs:
            with self.subTest(example=os.path.basename(path)):
                status, out, err = run_cli(path)
                with open(stem(path) + ".expected", encoding="utf-8") as fh:
                    expected = fh.read()
                self.assertEqual((status, err), (0, ""))
                self.assertEqual(out, expected)


    def test_every_broken_example_reports_its_expected_errors(self):
        # examples/NAME.expected_error holds the exact error report; the file name is
        # given relative to the stage directory so the report is the same on every machine.
        for path in example_programs(".expected_error"):
            with self.subTest(example=os.path.basename(path)):
                status, out, err = run_cli(os.path.join("examples", os.path.basename(path)))
                with open(stem(path) + ".expected_error", encoding="utf-8") as fh:
                    expected = fh.read()
                self.assertEqual((status, out), (65, ""))
                self.assertEqual(err, expected)


class CommandLineTests(unittest.TestCase):
    def test_tokens_flag(self):
        status, out, _ = run_cli("--tokens", "-c", "print 1 + 2")
        self.assertEqual(status, 0)
        self.assertEqual(out.split(), ["1:1", "print", "1:7", "NUMBER", "1", "1:9", "+", "1:11", "NUMBER", "2", "1:12", "EOF"])

    def test_ast_flag_draws_the_tree_and_does_not_run(self):
        status, out, _ = run_cli("--ast", "-c", "print 1 / 0")
        self.assertEqual(status, 0)
        self.assertIn("Binary /", out)

    def test_exit_status_65_for_a_syntax_error(self):
        status, _, err = run_cli("-c", "print (")
        self.assertEqual(status, 65)
        self.assertIn("syntax error", err)

    def test_exit_status_70_for_a_runtime_error_with_caret(self):
        status, _, err = run_cli("-c", "print 1 / 0")
        self.assertEqual(status, 70)
        self.assertIn("<command>:1:9: runtime error: division by zero", err)
        self.assertIn("|         ^", err)

    def test_missing_file(self):
        status, _, _ = run_cli("no-such-file.mus")
        self.assertEqual(status, 66)

    def test_repl_echoes_expression_values_and_survives_errors(self):
        status, out, err = run_cli(stdin="1 + 2\nprint 4, 5\n1 / 0\n2 * 21\n")
        self.assertEqual(status, 0)
        self.assertIn("3\n", out)
        self.assertIn("4 5\n", out)
        self.assertIn("42\n", out)
        self.assertIn("division by zero", err)


class ScopeDemoTests(unittest.TestCase):
    def test_scope_demo_differs_under_dynamic_scope(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "scope_demo.mus")
        _, lexical, _ = run_cli(path)
        _, dynamic, _ = run_cli("--dynamic-scope", path)
        self.assertIn("show_x sees the global x", lexical.splitlines()[3])
        self.assertIn("show_x sees caller's own x", dynamic.splitlines()[3])
        self.assertIn("tripler(5) = 50", lexical)
        self.assertIn("tripler(5) = 15", dynamic)

    def test_repl_continues_an_open_brace_and_allows_redeclaration(self):
        status, out, err = run_cli(stdin="fn sq(n) {\n  return n * n\n}\nsq(7)\nlet a = 1\nlet a = 2\na\n")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("49\n", out)
        self.assertIn("2\n", out)

class TypeCheckCommandLineTests(unittest.TestCase):
    def test_check_flag_reports_and_does_not_run(self):
        status, out, _ = run_cli("--check", "-c", "print 1")
        self.assertEqual((status, out), (0, "no type errors\n"))

    def test_type_errors_stop_the_program_before_it_runs(self):
        status, out, err = run_cli("-c", 'print "first"\nlet x: Int = "no"')
        self.assertEqual((status, out), (65, ""))
        self.assertIn("type error", err)

    def test_no_check_runs_anyway(self):
        status, out, _ = run_cli("--no-check", "-c", 'print "first"\nlet x: Int = "no"')
        self.assertEqual((status, out), (0, "first\n"))

    def test_repl_remembers_types_between_inputs(self):
        status, _, err = run_cli(stdin='let x: Int = 1\nlet y: Str = x\n')
        self.assertIn("the value of 'y': expected Str, found Int", err)

if __name__ == "__main__":
    unittest.main()
