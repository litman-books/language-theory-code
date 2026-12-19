"""Run every example program and the command line itself, end to end."""

import os
import unittest

from support import example_programs, run_cli


class ExampleTests(unittest.TestCase):
    def test_every_example_prints_its_expected_output(self):
        programs = example_programs()
        self.assertTrue(programs, "no examples found")
        for path in programs:
            with self.subTest(example=os.path.basename(path)):
                status, out, err = run_cli(path)
                with open(path[:-4] + ".expected", encoding="utf-8") as fh:
                    expected = fh.read()
                self.assertEqual((status, err), (0, ""))
                self.assertEqual(out, expected)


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


if __name__ == "__main__":
    unittest.main()
