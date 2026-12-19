"""Tests for the recursive-descent parser: tokens -> tree."""

import unittest

from support import parse, parse_expr, sexpr, tokenize

from ast_nodes import dump
from errors import ErrorList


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
        with self.assertRaises(ErrorList) as ctx:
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


class StageTwoExpressionTests(unittest.TestCase):
    def check(self, source, expected):
        self.assertEqual(sexpr(parse_expr(source)), expected)

    def test_logic_precedence(self):
        self.check("a or b and c", "(or a (and b c))")
        self.check("not a == b", "(not (== a b))")  # not binds looser than comparison
        self.check("a < b + 1 and c", "(and (< a (+ b 1)) c)")

    def test_calls(self):
        self.check("f(1, g(2) + 3)", "(call f 1 (+ (call g 2) 3))")
        self.check("f()", "(call f)")

    def test_literals(self):
        self.check('"hi" + x', '(+ "hi" x)')
        self.check("true == nil", "(== true nil)")


class StageTwoStatementTests(unittest.TestCase):
    def body(self, source):
        return parse(tokenize(source)).body

    def test_else_may_start_the_next_line(self):
        stmt = self.body("if a {\n  print 1\n}\nelse if b {\n  print 2\n}\nelse {\n  print 3\n}")[0]
        self.assertEqual(type(stmt.else_).__name__, "If")
        self.assertEqual(type(stmt.else_.else_).__name__, "Block")

    def test_blocks_on_one_line_with_semicolons(self):
        stmt = self.body("while i < 3 { print i; i = i + 1 }")[0]
        self.assertEqual([type(s).__name__ for s in stmt.body.body], ["Print", "Assign"])

    def test_fn_declaration(self):
        fn = self.body("fn add(a, b) {\n return a + b\n}")[0]
        self.assertEqual((fn.name, [p.name for p in fn.params]), ("add", ["a", "b"]))


class StageTwoErrorTests(unittest.TestCase):
    def error(self, source):
        with self.assertRaises(ErrorList) as ctx:
            parse(tokenize(source))
        return ctx.exception

    def test_comparisons_do_not_chain(self):
        self.assertIn("cannot be chained", self.error("print 1 < 2 < 3").message)

    def test_let_needs_a_value(self):
        self.assertIn("'='", self.error("let x\n").message)

    def test_nested_functions_are_allowed_from_stage_6(self):
        outer = parse(tokenize("fn outer() {\n  fn inner() { return 1 }\n  return inner\n}")).body[0]
        self.assertEqual(type(outer.body.body[0]).__name__, "FnDecl")

    def test_return_outside_function(self):
        self.assertIn("outside a function", self.error("return 1").message)

    def test_only_names_can_be_assigned(self):
        self.assertIn("only a variable", self.error("1 + 2 = 3").message)

    def test_any_expression_can_be_called_from_stage_6(self):
        self.assertEqual(sexpr(parse_expr("f(1)(2)")), "(call (call f 1) 2)")

    def test_unclosed_block_names_where_it_opened(self):
        self.assertIn("opened at 1:6", self.error("if x {\n print 1\n").message)

class PrattTableTests(unittest.TestCase):
    def check(self, source, expected):
        self.assertEqual(sexpr(parse_expr(source)), expected)

    def test_binding_powers_are_ordered_like_the_grammar_layers(self):
        from parser import INFIX, PREFIX, CALL_BP
        self.assertLess(INFIX["or"][0], INFIX["and"][0])
        self.assertLess(INFIX["and"][0], PREFIX["not"])
        self.assertLess(PREFIX["not"], INFIX["<"][0])
        self.assertLess(INFIX["<"][0], INFIX["+"][0])
        self.assertLess(INFIX["+"][0], INFIX["*"][0])
        self.assertLess(INFIX["*"][0], PREFIX["-"])
        self.assertLess(PREFIX["-"], CALL_BP)
        for op, (left, right, _) in INFIX.items():
            self.assertEqual(right, left + 1, f"{op} should be left-associative")

    def test_mixed_expression(self):
        self.check("not a + 1 * -f(2) >= 3 or b and c", "(or (not (>= (+ a (* 1 (- (call f 2)))) 3)) (and b c))")

    def test_prefix_not_cannot_start_a_tighter_operand(self):
        with self.assertRaises(ErrorList) as ctx:
            parse(tokenize("print a == not b"))
        self.assertEqual(ctx.exception.message, "expected an expression, found 'not'")


class PanicModeRecoveryTests(unittest.TestCase):
    def errors(self, source):
        with self.assertRaises(ErrorList) as ctx:
            parse(tokenize(source))
        return [(e.line, e.col) for e in ctx.exception.errors]

    def test_several_errors_in_one_run(self):
        source = "let = 1\nprint 1 +\nlet ok = 2\nprint (3\nprint ok"
        # Line 2's dangling + continues onto line 3, so that error is reported AT the 'let';
        # recovery then resumes at that 'let', and `let ok = 2` parses normally.
        self.assertEqual(self.errors(source), [(1, 5), (3, 1), (5, 1)])

    def test_errors_inside_a_block_and_after_it(self):
        source = "fn f(x) {\n  let = 1\n  return x +\n}\nprint 1 2"
        self.assertEqual(self.errors(source), [(2, 7), (4, 1), (5, 9)])

    def test_balanced_braces_are_skipped_as_a_unit(self):
        # The bad condition is the only error: the { } after it is skipped whole.
        # (Stage 6: a { right after == would start a record, so the error here is a ')'.)
        self.assertEqual(self.errors("if x == ) { print 1 }\nprint 2"), [(1, 9)])

    def test_parse_returns_a_partial_tree_when_collecting(self):
        errors = []
        program = parse(tokenize("print 1\nlet = 2\nprint 3"), errors)
        self.assertEqual(len(errors), 1)
        self.assertEqual([type(s).__name__ for s in program.body], ["Print", "Print"])

    def test_error_count_is_capped(self):
        with self.assertRaises(ErrorList) as ctx:
            parse(tokenize("let = 1\n" * 100))
        self.assertLessEqual(len(ctx.exception.errors), 25)

class AnnotationTests(unittest.TestCase):
    def test_let_param_and_return_annotations(self):
        program = parse(tokenize("let x: Int = 1\nfn f(a: Str, b) -> fn(Int, Float) -> Bool { return nil }"))
        let, fn = program.body
        self.assertEqual(let.type.name, "Int")
        self.assertEqual([p.type.name if p.type else None for p in fn.params], ["Str", None])
        self.assertEqual(([t.name for t in fn.return_type.params], fn.return_type.result.name), (["Int", "Float"], "Bool"))

    def test_function_type_needs_a_result(self):
        with self.assertRaises(ErrorList) as ctx:
            parse(tokenize("let f: fn(Int) = g"))
        self.assertIn("'->'", ctx.exception.message)

if __name__ == "__main__":
    unittest.main()
