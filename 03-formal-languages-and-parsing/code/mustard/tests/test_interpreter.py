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


class VariableAndScopeTests(unittest.TestCase):
    def test_let_and_assignment(self):
        self.assertEqual(run("let x = 1\nx = x + 41\nprint x"), "42\n")

    def test_block_scope_and_shadowing(self):
        self.assertEqual(run("let x = 1\n{ let x = 2; print x }\nprint x"), "2\n1\n")

    def test_assignment_reaches_the_outer_scope(self):
        self.assertEqual(run("let x = 1\n{ x = 2 }\nprint x"), "2\n")

    def test_block_variables_disappear_after_the_block(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("{ let y = 1 }\nprint y")
        self.assertEqual((ctx.exception.message, ctx.exception.line, ctx.exception.col), ("undefined variable 'y'", 2, 7))

    def test_redeclaration_in_the_same_scope_is_an_error(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("let x = 1\nlet x = 2")
        self.assertEqual(ctx.exception.line, 2)

    def test_assignment_to_an_undeclared_name(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("y = 1")
        self.assertIn("never declared", ctx.exception.message)

    def test_lexical_versus_dynamic_scope(self):
        program = 'let x = "global"\nfn show() { print x }\nfn caller() { let x = "local"; show() }\ncaller()'
        self.assertEqual(run(program), "global\n")
        self.assertEqual(run(program, dynamic_scope=True), "local\n")


class ControlFlowTests(unittest.TestCase):
    def test_if_else_chain(self):
        program = "fn f(n) { if n < 0 { return -1 } else if n == 0 { return 0 } else { return 1 } }\nprint f(-5), f(0), f(5)"
        self.assertEqual(run(program), "-1 0 1\n")

    def test_while(self):
        self.assertEqual(run("let i = 0\nlet s = 0\nwhile i < 5 { s = s + i; i = i + 1 }\nprint s"), "10\n")

    def test_short_circuit_skips_the_right_side(self):
        self.assertEqual(run("print false and 1 / 0 == 1, true or 1 / 0 == 1"), "false true\n")

    def test_conditions_must_be_bool(self):
        for source in ("if 1 { }", "while nil { }", "print 1 and true", "print not 0"):
            with self.subTest(source=source), self.assertRaises(MustardRuntimeError) as ctx:
                run(source)
            self.assertIn("must be a Bool", ctx.exception.message)

    def test_equality_across_kinds(self):
        self.assertEqual(run('print 1 == 1.0, true == 1, "1" == 1, nil == nil, nil == false'), "true false false true false\n")

    def test_string_concatenation_and_its_limit(self):
        self.assertEqual(run('print "ab" + "cd"'), "abcd\n")
        with self.assertRaises(MustardRuntimeError) as ctx:
            run('print "n = " + 3')
        self.assertEqual(ctx.exception.message, "cannot apply '+' to Str and Int")

    def test_comparing_strings_and_numbers_is_an_error(self):
        with self.assertRaises(MustardRuntimeError):
            run('print "a" < 1')


class FunctionTests(unittest.TestCase):
    def test_recursion(self):
        self.assertEqual(run("fn fib(n) { if n < 2 { return n } return fib(n - 1) + fib(n - 2) }\nprint fib(15)"), "610\n")

    def test_hoisting_allows_mutual_recursion_and_calls_before_the_declaration(self):
        program = "print even(10)\nfn even(n) { if n == 0 { return true } return odd(n - 1) }\nfn odd(n) { if n == 0 { return false } return even(n - 1) }"
        self.assertEqual(run(program), "true\n")

    def test_missing_return_gives_nil(self):
        self.assertEqual(run("fn f() { }\nprint f()"), "nil\n")

    def test_return_leaves_a_loop_immediately(self):
        self.assertEqual(run("fn f() { let i = 0\n while true { if i == 3 { return i } i = i + 1 } }\nprint f()"), "3\n")

    def test_wrong_number_of_arguments(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("fn f(a, b) { return a }\nprint f(1)")
        self.assertEqual((ctx.exception.message, ctx.exception.line, ctx.exception.col), ("f expects 2 argument(s) but got 1", 2, 7))

    def test_calling_a_non_function(self):
        with self.assertRaises(MustardRuntimeError):
            run("let x = 3\nx(1)")

    def test_deep_recursion_works_up_to_the_limit(self):
        self.assertEqual(run("fn down(n) { if n == 0 { return 0 } return down(n - 1) }\nprint down(990)"), "0\n")

    def test_runaway_recursion_is_a_mustard_error(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("fn forever(n) { return forever(n + 1) }\nforever(0)")
        self.assertIn("stack overflow", ctx.exception.message)

    def test_error_inside_a_function_points_inside_the_function(self):
        with self.assertRaises(MustardRuntimeError) as ctx:
            run("fn f(n) {\n  return 10 / n\n}\nprint f(0)")
        self.assertEqual((ctx.exception.line, ctx.exception.col), (2, 13))

if __name__ == "__main__":
    unittest.main()
