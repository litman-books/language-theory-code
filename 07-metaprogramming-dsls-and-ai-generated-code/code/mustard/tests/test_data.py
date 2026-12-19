"""Stage 6: Lists, Records and the builtins, on BOTH engines (tree-walker and VM)."""

import unittest

from support import parse_expr, run, run_vm, sexpr

from errors import MustardRuntimeError
from prelude import BUILTINS
from typecheck import BUILTIN_TYPES
from values import show


class BothEngines(unittest.TestCase):
    """assertPrints runs the source on the tree-walker and on the VM and wants the same text."""

    def assertPrints(self, source, expected):
        self.assertEqual(run(source), expected)
        self.assertEqual(run_vm(source), expected)

    def assertFails(self, source, message):
        for runner in (run, run_vm):
            with self.assertRaises(MustardRuntimeError) as caught:
                runner(source)
            self.assertEqual(caught.exception.message, message)


class ListTests(BothEngines):
    def test_literal_index_and_len(self):
        self.assertPrints("let xs = [10, 20, 30]\nprint xs, xs[0], xs[2], len(xs), len([])", "[10, 20, 30] 10 30 3 0\n")

    def test_append_and_index_assignment_change_the_list(self):
        self.assertPrints("let xs = [1]\nappend(xs, 2)\nxs[0] = 9\nprint xs", "[9, 2]\n")

    def test_lists_are_shared_references(self):
        self.assertPrints("let a = [1]\nlet b = a\nappend(b, 2)\nprint a", "[1, 2]\n")

    def test_nested_lists_and_equality(self):
        self.assertPrints("let m = [[1, 2], [3, 4]]\nprint m[1][0], m == [[1, 2], [3, 4]], [1] == [1.0], [1] == [2]", "3 true true false\n")

    def test_strings_inside_lists_are_quoted(self):
        self.assertPrints('print ["a, b", "c"], "plain"', '["a, b", "c"] plain\n')

    def test_a_list_literal_may_span_lines(self):
        self.assertPrints("let xs = [\n  1,\n  2,\n]\nprint xs", "[1, 2]\n")

    def test_index_errors(self):
        self.assertFails("print [1, 2][2]", "index 2 is out of range for a List of length 2")
        self.assertFails("print [1, 2][-1]", "index -1 is out of range for a List of length 2")
        self.assertFails('print [1][true]', "a List index must be an Int, not Bool")
        self.assertFails("let n = 5\nprint n[0]", "cannot index a value of type Int")

    def test_strings_can_be_indexed_but_not_changed(self):
        self.assertPrints('print "abc"[1]', "b\n")
        self.assertFails('let s = "abc"\ns[0] = "z"', "cannot assign into a value of type Str")


class RecordTests(BothEngines):
    def test_literal_and_field_access(self):
        self.assertPrints('let p = { name: "Ada", born: 1815 }\nprint p.name, p.born, p', 'Ada 1815 {name: "Ada", born: 1815}\n')

    def test_field_assignment_sets_or_adds(self):
        self.assertPrints("let r = { a: 1 }\nr.a = 2\nr.b = 3\nprint r", "{a: 2, b: 3}\n")

    def test_string_keys_with_brackets(self):
        self.assertPrints('let r = {}\nr["two words"] = 1\nr["k"] = 2\nprint r["k"], r', '2 {"two words": 1, k: 2}\n')

    def test_records_compare_by_contents(self):
        self.assertPrints("print { a: 1, b: 2 } == { a: 1, b: 2 }, { a: 1 } == { a: 1, b: 2 }", "true false\n")

    def test_field_errors(self):
        self.assertFails("let r = { a: 1 }\nprint r.b", "record has no field 'b'")
        self.assertFails("print [1].a", "cannot read field 'a' of a value of type List")
        self.assertFails("let r = {}\nr[1] = 2", "a Record key must be a Str, not Int")

    def test_a_brace_at_statement_start_is_a_block_not_a_record(self):
        self.assertPrints("{ print 1 }\nlet e = {}\nprint e", "1\n{}\n")


class BuiltinTests(BothEngines):
    def test_every_builtin_has_a_type_for_the_checker(self):
        self.assertEqual(set(BUILTINS), set(BUILTIN_TYPES))
        for name, fn in BUILTINS.items():
            self.assertEqual(fn.arity, len(BUILTIN_TYPES[name].params), name)

    def test_str_and_int(self):
        self.assertPrints('print str(42) + "!", str([1, "a"]), int("-17") + 1, int(3.9), int(-3.9), int(7)', '42! [1, "a"] -16 3 -3 7\n')
        self.assertFails('print int("4.5")', 'int cannot convert "4.5" (only digits, with an optional sign)')

    def test_split_join_lower(self):
        self.assertPrints('print split("a,b,,c", ","), join(["x", "y"], "-"), lower("MiXeD")', '["a", "b", "", "c"] x-y mixed\n')
        self.assertFails('print split("abc", "")', "split needs a non-empty separator")

    def test_range_keys_has_get(self):
        self.assertPrints('let r = { a: 1 }\nprint range(2, 5), range(3, 3), keys(r), has(r, "a"), get(r, "z", 0)', '[2, 3, 4] [] ["a"] true 0\n')

    def test_map_filter_reduce_with_named_functions(self):
        source = """
fn double(x) { return 2 * x }
fn odd(x) { return x % 2 == 1 }
fn plus(a, b) { return a + b }
let xs = range(1, 6)
print map(xs, double), filter(xs, odd), reduce(xs, plus, 100)
"""
        self.assertPrints(source, "[2, 4, 6, 8, 10] [1, 3, 5] 115\n")

    def test_builtins_are_values_and_can_be_passed(self):
        self.assertPrints('print map(["ab", "c", ""], len), map([1, 2], str)', '[2, 1, 0] ["1", "2"]\n')

    def test_a_program_may_shadow_a_builtin(self):
        self.assertPrints("let len = 3\nprint len + 1", "4\n")
        self.assertPrints("let len = 3\nlen = 4\nprint len", "4\n")  # its own len, not the builtin

    def test_builtins_are_read_only(self):
        message = "cannot assign to the builtin 'len' (declare your own with let len = ...)"
        self.assertFails("len = 5", message)
        self.assertFails("fn f() { len = 5 }\nf()", message)
        self.assertPrints("print len([1, 2])", "2\n")  # and the next program still has len

    def test_builtin_argument_errors(self):
        self.assertFails("print len(5)", "len expects its argument to be a List or Str or Record, not Int")
        self.assertFails("print len()", "len expects 1 argument(s) but got 0")
        self.assertFails("fn same(x) { return x }\nprint filter([1], same)", "filter's function must return a Bool, not Int")

    def test_an_error_inside_a_callback_is_reported_where_it_happened(self):
        source = "fn inv(x) {\n  return 1 / x\n}\nprint map([1, 0], inv)"
        for runner in (run, run_vm):
            with self.assertRaises(MustardRuntimeError) as caught:
                runner(source)
            self.assertEqual((caught.exception.line, caught.exception.col), (2, 12))

    def test_show_of_functions(self):
        self.assertEqual(show(BUILTINS["map"]), "<builtin map>")


class PostfixParsingTests(unittest.TestCase):
    def test_calls_index_and_fields_chain_left_to_right(self):
        node = parse_expr("a.b[1](2)")
        self.assertEqual(type(node).__name__, "Call")
        self.assertEqual(type(node.callee).__name__, "Index")
        self.assertEqual(type(node.callee.target).__name__, "Field")

    def test_postfix_binds_tighter_than_unary_minus(self):
        node = parse_expr("-xs[0]")
        self.assertEqual(type(node).__name__, "Unary")
        self.assertEqual(type(node.operand).__name__, "Index")

    def test_call_of_a_call(self):
        self.assertEqual(sexpr(parse_expr("f(1)(2)")), "(call (call f 1) 2)")


if __name__ == "__main__":
    unittest.main()
