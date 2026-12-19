"""Tests for the static type checker (typecheck.py)."""

import unittest

from support import parse, tokenize

from typecheck import ANY, FLOAT, INT, STR, FnType, check_program, consistent


def errors(source):
    return [(e.line, e.message) for e in check_program(parse(tokenize(source)))]


class ConsistencyTests(unittest.TestCase):
    def test_any_fits_both_ways(self):
        for t in (INT, STR, FnType((INT,), INT)):
            self.assertTrue(consistent(ANY, t))
            self.assertTrue(consistent(t, ANY))

    def test_int_widens_to_float_but_not_back(self):
        self.assertTrue(consistent(INT, FLOAT))
        self.assertFalse(consistent(FLOAT, INT))

    def test_function_parameters_are_contravariant_results_covariant(self):
        int_to_int = FnType((INT,), INT)
        self.assertTrue(consistent(FnType((FLOAT,), INT), int_to_int))
        self.assertFalse(consistent(FnType((INT,), INT), FnType((FLOAT,), INT)))
        self.assertTrue(consistent(FnType((INT,), INT), FnType((INT,), FLOAT)))
        self.assertFalse(consistent(FnType((INT, INT), INT), int_to_int))


class AcceptTests(unittest.TestCase):
    def test_unannotated_programs_check(self):
        self.assertEqual(errors("fn f(x) { return x + 1 }\nlet y = f(2)\nprint y + 3"), [])

    def test_typed_program(self):
        source = "fn add(a: Int, b: Int) -> Int { return a + b }\nlet s: Int = add(1, 2)\nlet f: Float = s"
        self.assertEqual(errors(source), [])

    def test_hoisting_in_the_checker(self):
        self.assertEqual(errors("print g(1)\nfn g(n: Int) -> Int { return n }"), [])

    def test_return_in_both_branches_counts(self):
        self.assertEqual(errors("fn f(n: Int) -> Int {\n if n > 0 { return 1 } else if n < 0 { return -1 } else { return 0 }\n}"), [])


class RejectTests(unittest.TestCase):
    def test_literals_clash_even_without_annotations(self):
        self.assertEqual(errors('print 1 + "a"'), [(1, "cannot apply '+' to Int and Str")])

    def test_let_annotation(self):
        self.assertEqual(errors('let x: Int = "five"'), [(1, "the value of 'x': expected Int, found Str")])

    def test_call_checks(self):
        source = 'fn add(a: Int, b: Int) -> Int { return a + b }\nadd(1)\nadd(1, "2")\nlet n: Int = 1\nn(2)'
        self.assertEqual(errors(source), [
            (2, "add expects 2 argument(s) but got 1"),
            (3, "argument 2 of add: expected Int, found Str"),
            (5, "cannot call a value of type Int"),
        ])

    def test_conditions(self):
        self.assertEqual([line for line, _ in errors('if 1 { }\nwhile "x" { }\nprint 1 or true')], [1, 2, 3])

    def test_returns(self):
        source = 'fn a() -> Int { return "x" }\nfn b() -> Int { return }\nfn c(n: Int) -> Str { if n > 0 { return "p" } }'
        self.assertEqual([line for line, _ in errors(source)], [1, 2, 3])

    def test_undefined_and_redeclared_names(self):
        self.assertEqual(errors("print nope\nlet a = 1\nlet a = 2"),
                         [(1, "undefined variable 'nope'"), (3, "'a' is already declared in this scope")])

    def test_errors_carry_columns(self):
        found = check_program(parse(tokenize('let ok: Int = 1\nlet x: Str = ok')))
        self.assertEqual((found[0].line, found[0].col), (2, 14))

    def test_every_error_is_reported_not_just_the_first(self):
        self.assertEqual(len(errors('let a: Int = "1"\nlet b: Str = 2\nlet c: Bool = nil')), 3)


class Stage6Tests(unittest.TestCase):
    """Lists, Records, anonymous functions and builtins in the checker."""

    def test_list_and_record_annotations(self):
        self.assertEqual(errors("let xs: List = [1, 2]\nlet r: Record = { a: xs }\nlet n: Int = xs[0]"), [])
        self.assertEqual(errors('let xs: List = "no"'), [(1, "the value of 'xs': expected List, found Str")])

    def test_impossible_indexing_and_fields(self):
        source = 'let n: Int = 5\nprint n[0]\nprint n.x\nlet s: Str = "abc"\ns[0] = "z"\nlet r: Record = {}\nr[1] = 2'
        self.assertEqual(errors(source), [
            (2, "cannot index a value of type Int"),
            (3, "cannot read field 'x' of a value of type Int"),
            (5, "cannot assign into a value of type Str (strings cannot be changed)"),
            (7, "a Record key must be a Str, found Int"),
        ])

    def test_indexing_a_string_gives_a_string(self):
        self.assertEqual(errors('let s: Str = "abc"\nlet c: Int = s[0]'), [(2, "the value of 'c': expected Int, found Str")])

    def test_lambda_types(self):
        self.assertEqual(errors("let f: fn(Int) -> Int = fn(x: Int) -> Int => x + 1"), [])
        self.assertEqual(errors("let f: fn(Int) -> Int = fn(x: Str) -> Str => x"),
                         [(1, "the value of 'f': expected fn(Int) -> Int, found fn(Str) -> Str")])
        self.assertEqual(errors("let g = fn(x: Int) -> Str => x"), [(1, "the return value: expected Str, found Int")])

    def test_nested_functions_are_checked(self):
        source = 'fn outer() -> Int {\n  fn inner(k: Int) -> Int { return k }\n  return inner("a")\n}'
        self.assertEqual(errors(source), [(3, "argument 1 of inner: expected Int, found Str")])

    def test_builtin_signatures(self):
        self.assertEqual(errors('print len(1, 2)\nprint split(1, ",")'), [
            (1, "len expects 1 argument(s) but got 2"),
            (2, "argument 1 of split: expected Str, found Int"),
        ])
        self.assertEqual(errors("print filter([1], fn(x: Int) -> Int => x)"),
                         [(1, "argument 2 of filter: expected fn(Any) -> Bool, found fn(Int) -> Int")])

    def test_unannotated_code_stays_unchecked(self):
        self.assertEqual(errors("let f = fn(x) => x\nprint f(1, 2)\nlet n = 5\nprint n[0]"), [])

    def test_a_builtin_name_can_be_shadowed_but_not_assigned(self):
        self.assertEqual(errors("let len: Int = 3\nprint len + 1"), [])
        self.assertEqual(errors("map = 1"), [(1, "cannot assign to the builtin 'map' (declare your own with let map = ...)")])


if __name__ == "__main__":
    unittest.main()
