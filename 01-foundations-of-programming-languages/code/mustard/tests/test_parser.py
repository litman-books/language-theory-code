"""Tests for the recursive-descent parser: tokens -> tree."""

import unittest

from support import parse, parse_expr, sexpr, tokenize

from ast_nodes import dump
from errors import ParseError


class PrecedenceTests(unittest.TestCase):
    def check(self, source, expected):
        self.assertEqual(sexpr(parse_expr(source)), expected)

    def test_multiplication_binds_tighter_than_addition(self):
        self.check("1 + 2 * 3", "(+ 1 (* 2 3))")

    def test_parentheses_override_precedence(self):
        self.check("(1 + 2) * 3", "(* (+ 1 2) 3)")

    def test_left_associativity(self):
        self.check("10 - 3 - 2", "(- (- 10 3) 2)")
        self.check("8 / 4 / 2", "(/ (/ 8 4) 2)")

    def test_unary_minus(self):
        self.check("-2 * -3", "(* (- 2) (- 3))")
        self.check("--4", "(- (- 4))")

    def test_newline_after_operator_continues_the_expression(self):
        self.check("1 +\n 2", "(+ 1 2)")


class StatementTests(unittest.TestCase):
    def test_print_with_several_values(self):
        stmt = parse(tokenize("print 1, 2 + 3")).body[0]
        self.assertEqual([sexpr(v) for v in stmt.values], ["1", "(+ 2 3)"])

    def test_semicolon_separates_statements(self):
        self.assertEqual(len(parse(tokenize("print 1; print 2;; 3")).body), 3)

    def test_dump_draws_a_tree(self):
        self.assertEqual(dump(parse(tokenize("print 1 + 2"))),
                         "Program\n└─ Print\n   └─ Binary +\n      ├─ Number 1\n      └─ Number 2")


class ErrorTests(unittest.TestCase):
    def error(self, source):
        with self.assertRaises(ParseError) as ctx:
            parse(tokenize(source))
        return ctx.exception

    def test_missing_close_paren(self):
        err = self.error("print (1 + 2")
        self.assertEqual((err.line, err.col), (1, 13))
        self.assertIn("')'", err.message)

    def test_dangling_operator(self):
        err = self.error("print 1 +")
        self.assertIn("expected an expression", err.message)

    def test_two_expressions_on_one_line(self):
        err = self.error("print 1 2")
        self.assertEqual((err.line, err.col), (1, 9))
        self.assertIn("newline or ';'", err.message)


if __name__ == "__main__":
    unittest.main()
