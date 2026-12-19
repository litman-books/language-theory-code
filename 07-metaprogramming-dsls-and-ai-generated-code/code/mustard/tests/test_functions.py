"""Stage 6: first-class functions, anonymous functions and closures (tree-walker)."""

import unittest

from support import parse, parse_expr, run, tokenize

from ast_nodes import Lambda
from errors import MustardError, MustardRuntimeError


class AnonymousFunctionParsingTests(unittest.TestCase):
    def test_arrow_lambda_is_a_function_returning_one_expression(self):
        node = parse_expr("fn(x, y) => x + y")
        self.assertIsInstance(node, Lambda)
        self.assertTrue(node.arrow)
        self.assertEqual([p.name for p in node.params], ["x", "y"])
        self.assertEqual(type(node.body.body[0]).__name__, "Return")

    def test_block_lambda_with_types(self):
        node = parse_expr("fn(n: Int) -> Int { return n }")
        self.assertFalse(node.arrow)
        self.assertEqual(node.return_type.name, "Int")

    def test_fn_name_at_statement_start_is_still_a_declaration(self):
        stmt = parse(tokenize("fn f() { return 1 }")).body[0]
        self.assertEqual(type(stmt).__name__, "FnDecl")

    def test_return_inside_a_lambda_is_allowed_but_not_at_top_level(self):
        parse(tokenize("let f = fn() { return 1 }"))
        with self.assertRaises(MustardError) as caught:
            parse(tokenize("return 1"))
        self.assertIn("'return' outside a function", caught.exception.message)


class FirstClassFunctionTests(unittest.TestCase):
    def test_named_functions_are_values(self):
        self.assertEqual(run("fn sq(x) { return x * x }\nlet f = sq\nprint f(5), f == sq"), "25 true\n")

    def test_functions_print_by_name(self):
        self.assertEqual(run("fn sq(x) { return x }\nprint sq, fn(x) => x, len"), "<fn sq> <fn> <builtin len>\n")

    def test_call_a_call_and_an_index(self):
        source = "fn k(a) { return fn(b) => a * 10 + b }\nlet fs = [k(1), k(2)]\nprint k(4)(2), fs[1](3)"
        self.assertEqual(run(source), "42 23\n")

    def test_immediately_called_lambda(self):
        self.assertEqual(run("print (fn(x) => x + 1)(41)"), "42\n")

    def test_lambda_arity_error_names_the_anonymous_function(self):
        with self.assertRaises(MustardRuntimeError) as caught:
            run("let f = fn(a) => a\nf(1, 2)")
        self.assertIn("the anonymous function expects 1 argument(s) but got 2", caught.exception.message)


class ClosureTests(unittest.TestCase):
    def test_counter_keeps_its_own_state(self):
        source = """
fn make_counter() {
    let count = 0
    return fn() {
        count = count + 1
        return count
    }
}
let a = make_counter()
let b = make_counter()
a()
a()
print a(), b()
"""
        self.assertEqual(run(source), "3 1\n")

    def test_closure_outlives_the_call_that_made_it(self):
        self.assertEqual(run("fn adder(n) { return fn(x) => x + n }\nlet add5 = adder(5)\nprint add5(10)"), "15\n")

    def test_nested_named_function_sees_its_enclosing_scope(self):
        source = "fn outer(n) {\n  fn inner(k) { return n * k }\n  return inner(3)\n}\nprint outer(7)"
        self.assertEqual(run(source), "21\n")

    def test_nested_function_can_recurse(self):
        source = "fn go() {\n  fn fact(n) { if n < 2 { return 1 } return n * fact(n - 1) }\n  return fact(5)\n}\nprint go()"
        self.assertEqual(run(source), "120\n")

    def test_two_closures_share_one_variable(self):
        source = """
fn pair() {
    let n = 0
    return { inc: fn() { n = n + 1 }, get: fn() => n }
}
let p = pair()
p.inc()
p.inc()
print p.get()
"""
        self.assertEqual(run(source), "2\n")


class ClosuresInALoopTests(unittest.TestCase):
    """The classic puzzle: closures made in a loop.

    A closure captures VARIABLES, not values. A variable declared once outside the loop
    is shared by every closure, so they all see its final value. A `let` inside the loop
    body is a new variable on every iteration (each run of a block makes a fresh
    environment), so each closure keeps its own.
    """

    SOURCE = """
let shared = []
let fresh = []
let i = 0
while i < 3 {
    let j = i
    append(shared, fn() => i)
    append(fresh, fn() => j)
    i = i + 1
}
print shared[0](), shared[1](), shared[2]()
print fresh[0](), fresh[1](), fresh[2]()
"""

    def test_loop_variable_is_shared(self):
        self.assertEqual(run(self.SOURCE).splitlines()[0], "3 3 3")

    def test_fresh_let_per_iteration_is_captured_separately(self):
        self.assertEqual(run(self.SOURCE).splitlines()[1], "0 1 2")

    def test_dynamic_scope_breaks_closures(self):
        # Under --dynamic-scope a function looks names up in its CALLER's environment,
        # so the closures made in the loop cannot find j at all once the loop is over.
        with self.assertRaises(MustardRuntimeError) as caught:
            run(self.SOURCE, dynamic_scope=True)
        self.assertIn("'j'", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
