"""Tests for the tree-walking evaluator: tree -> value."""

import unittest

from support import run

from errors import MustardRuntimeError


class ArithmeticTests(unittest.TestCase):
    def test_precedence_and_print(self):
        self.assertEqual(run("print 1 + 2 * 3, (1 + 2) * 3"), "7 9\n")

    def test_integer_division_rounds_down(self):
        self.assertEqual(run("print 7 / 2, -7 / 2, 7 % 2, -7 % 2"), "3 -4 1 1\n")

    def test_division_identity_holds(self):
        for a in range(-9, 10):
            for b in (-4, -3, -1, 1, 2, 5):
                self.assertEqual(run(f"print ({a}) / ({b}) * ({b}) + ({a}) % ({b})"), f"{a}\n")

    def test_float_division(self):
        self.assertEqual(run("print 7.0 / 2, 7 / 2.0, 1.5 * 2"), "3.5 3.5 3.0\n")

    def test_big_integers(self):
        self.assertEqual(run("print 99999999999 * 99999999999"), "9999999999800000000001\n")

    def test_print_with_no_values_prints_an_empty_line(self):
        self.assertEqual(run("print"), "\n")

    def test_expression_statement_prints_nothing(self):
        self.assertEqual(run("1 + 2"), "")


class RuntimeErrorTests(unittest.TestCase):
    def test_division_by_zero_points_at_the_operator(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("print 1\nprint 10 / (5 - 5)")
        err = ctx.exception
        self.assertEqual((err.message, err.line, err.col), ("division by zero", 2, 10))

    def test_modulo_by_zero(self):
        with self.assertRaises(MustardRuntimeError):
            run("print 3 % 0")


if __name__ == "__main__":
    unittest.main()
