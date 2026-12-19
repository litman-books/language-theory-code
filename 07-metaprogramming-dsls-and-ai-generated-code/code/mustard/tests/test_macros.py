"""Stage 7: macros -- expansion, tree parameters, hygiene (gensym), errors, positions."""

import unittest

from support import front, parse, run, run_cli, run_vm, tokenize

from errors import ErrorList, MustardError, MustardRuntimeError
from macros import Expander, MacroError, walk
from typecheck import check_program

SWAP = "macro swap(a, b) {\n  let tmp = a\n  a = b\n  b = tmp\n}\n"
REPEAT = "macro repeat(n, body) {\n  let i = 0\n  while i < n {\n    body\n    i = i + 1\n  }\n}\n"


def macro_errors(source):
    """[(line, col, message)] for every macro error in `source`."""
    try:
        front(source)
    except ErrorList as errs:
        return [(e.line, e.col, e.message) for e in errs.errors]
    except MustardError as err:
        return [(err.line, err.col, err.message)]
    return []


class ExpansionTests(unittest.TestCase):
    def test_expression_macro_substitutes_trees_not_text(self):
        # A text macro would give a + 1 * a + 1 = 9 for a = 4; the tree keeps the grouping.
        self.assertEqual(run("macro square(e) => e * e\nlet a = 4\nprint square!(a + 1)"), "25\n")

    def test_statement_macro_with_trailing_block(self):
        source = "macro unless(c, body) {\n  if not c { body }\n}\nunless!(1 > 2) { print \"yes\" }\nunless!(2 > 1) { print \"no\" }"
        self.assertEqual(run(source), "yes\n")

    def test_arguments_are_not_evaluated_first(self):
        # The argument is a TREE, copied to every place it is used, so it runs twice.
        source = 'macro twice(e) {\n  e\n  e\n}\nfn hello() { print "hi" }\ntwice!(hello())'
        self.assertEqual(run(source), "hi\nhi\n")

    def test_swap_works_on_variables_elements_and_fields(self):
        source = SWAP + 'let x = 1\nlet y = 2\nswap!(x, y)\nlet xs = [1, 2]\nswap!(xs[0], xs[1])\nlet r = { a: "A", b: "B" }\nswap!(r.a, r.b)\nprint x, y, xs, r'
        self.assertEqual(run(source), '2 1 [2, 1] {a: "B", b: "A"}\n')

    def test_a_macro_may_be_used_before_its_definition_and_inside_another(self):
        source = "print double!(quad!(1))\nmacro quad(x) => double!(double!(x))\nmacro double(x) => x + x"
        self.assertEqual(run(source), "8\n")

    def test_expansion_removes_every_macro_node(self):
        program = front(SWAP + REPEAT + "let x = 1\nlet y = 2\nswap!(x, y)\nrepeat!(2) { print x }")
        kinds = {type(n).__name__ for n in walk(program)}
        self.assertFalse(kinds & {"MacroDef", "MacroCall"})

    def test_no_node_is_shared_between_two_places(self):
        program = front("macro square(e) => e * e\nprint square!(1 + 2)")
        nodes = list(walk(program))
        self.assertEqual(len(nodes), len({id(n) for n in nodes}))

    def test_the_vm_runs_expanded_programs(self):
        source = REPEAT + "let total = 0\nrepeat!(4) { total = total + 5 }\nprint total"
        self.assertEqual(run_vm(source), "20\n")
        self.assertEqual(run(source), "20\n")


class HygieneTests(unittest.TestCase):
    SWAP_CAPTURE = SWAP + 'let tmp = "first"\nlet other = "second"\nswap!(tmp, other)\nprint tmp, other'
    REPEAT_CAPTURE = REPEAT + "let i = 7\nrepeat!(3) { print i }"

    def test_swap_is_correct_with_hygiene(self):
        self.assertEqual(run(self.SWAP_CAPTURE), "second first\n")

    def test_swap_variable_is_captured_without_hygiene(self):
        # { let tmp = tmp; tmp = other; other = tmp } swaps nothing.
        self.assertEqual(run(self.SWAP_CAPTURE, hygiene=False), "first second\n")

    def test_repeat_counter_is_captured_without_hygiene(self):
        self.assertEqual(run(self.REPEAT_CAPTURE), "7\n7\n7\n")
        self.assertEqual(run(self.REPEAT_CAPTURE, hygiene=False), "0\n1\n2\n")

    def test_gensyms_avoid_every_name_in_the_program(self):
        program = front(SWAP + "let tmp_1 = 1\nlet b = 2\nswap!(tmp_1, b)")
        declared = [n.name for n in walk(program) if type(n).__name__ == "Let"]
        self.assertEqual(declared, ["tmp_1", "b", "tmp_2"])

    def test_each_expansion_gets_its_own_names(self):
        program = front(SWAP + "let a = 1\nlet b = 2\nswap!(a, b)\nswap!(a, b)")
        declared = [n.name for n in walk(program) if type(n).__name__ == "Let"]
        self.assertEqual(declared, ["a", "b", "tmp_1", "tmp_2"])

    def test_lambda_parameters_in_a_template_are_renamed_too(self):
        source = "macro apply_twice(f, v) => f(f(v))\nmacro add_x(n) => fn(x) => x + n\nlet x = 100\nprint apply_twice!(add_x!(x), 1)"
        self.assertEqual(run(source), "201\n")  # the template's x must not capture the caller's x


class ErrorTests(unittest.TestCase):
    def test_undefined_macro(self):
        self.assertEqual(macro_errors("print nope!(1)"), [(1, 7, "undefined macro 'nope'")])

    def test_wrong_number_of_arguments_counts_the_block(self):
        errs = macro_errors(REPEAT + "repeat!(1, 2) { print 1 }")
        self.assertIn("macro 'repeat' expects 2 argument(s) but got 3 (the { block } after the call counts", errs[0][2])

    def test_statement_macro_inside_an_expression(self):
        errs = macro_errors(SWAP + "let a = 1\nlet b = 2\nprint swap!(a, b)")
        self.assertEqual(errs[0][2], "macro 'swap' expands to statements, so it cannot be used inside an expression")

    def test_assigning_to_a_non_variable_argument_is_reported_at_the_argument(self):
        errs = macro_errors(SWAP + "swap!(1, 2)")
        self.assertEqual(errs[0][:2], (6, 7))
        self.assertIn("must be a variable, an element xs[i] or a field r.name", errs[0][2])

    def test_recursive_macro_stops_with_an_error(self):
        errs = macro_errors("macro forever(x) => forever!(x + 1)\nprint forever!(0)")
        self.assertIn("expanded more than 50 levels deep", errs[0][2])

    def test_duplicate_definition(self):
        errs = macro_errors("macro m(x) => x\nmacro m(x) => x + 1")
        self.assertEqual(errs, [(2, 1, "macro 'm' is already defined")])

    def test_a_template_may_not_declare_its_own_parameter(self):
        source = "macro m(x) {\n  let x = 1\n}\nm!(5)"
        expected = [(4, 1, "macro 'm' declares its own parameter 'x'")]
        self.assertEqual(macro_errors(source), expected)
        with self.assertRaises(ErrorList) as caught:
            front(source, hygiene=False)  # the rule does not depend on hygiene
        self.assertEqual(caught.exception.message, expected[0][2])

    def test_several_errors_are_reported_together(self):
        self.assertEqual(len(macro_errors("print a!(1)\nprint b!(2)")), 2)

    def test_macros_only_at_top_level_and_without_types(self):
        with self.assertRaises(MustardError) as caught:
            parse(tokenize("fn f() {\n  macro m(x) => x\n}"))
        self.assertIn("macros can only be defined at the top level", caught.exception.message)
        with self.assertRaises(MustardError) as caught:
            parse(tokenize("macro m(x: Int) => x"))
        self.assertIn("cannot have a type", caught.exception.message)

    def test_macro_errors_are_macro_errors(self):
        with self.assertRaises(ErrorList) as caught:
            front("print nope!(1)")
        self.assertIsInstance(caught.exception.errors[0], MacroError)


class PositionTests(unittest.TestCase):
    def test_runtime_error_in_template_code_points_at_the_call(self):
        with self.assertRaises(MustardRuntimeError) as caught:
            run("macro inverse(e) => 1 / e\nlet z = 0\nprint inverse!(z)")
        self.assertEqual((caught.exception.line, caught.exception.col), (3, 7))

    def test_runtime_error_in_an_argument_points_at_the_argument(self):
        with self.assertRaises(MustardRuntimeError) as caught:
            run("macro twice(e) => e + e\nprint twice!(1 / 0)")
        self.assertEqual((caught.exception.line, caught.exception.col), (2, 16))

    def test_the_type_checker_sees_the_expansion(self):
        errors = check_program(front('macro inc(x) => x + 1\nprint inc!("a")'))
        self.assertEqual([(e.line, e.message) for e in errors], [(2, "cannot apply '+' to Str and Int")])


class CommandLineTests(unittest.TestCase):
    def test_expand_prints_the_expanded_program_and_stops(self):
        status, out, _ = run_cli("--expand", "-c", SWAP + "let a = 1\nlet b = 2\nswap!(a, b)\nprint 1 / 0")
        self.assertEqual(status, 0)
        self.assertEqual(out, "let a = 1\nlet b = 2\n{\n    let tmp_1 = a\n    a = b\n    b = tmp_1\n}\nprint 1 / 0\n")

    def test_no_hygiene_flag(self):
        source = SWAP + 'let tmp = "first"\nlet other = "second"\nswap!(tmp, other)\nprint tmp, other'
        self.assertEqual(run_cli("-c", source)[1], "second first\n")
        self.assertEqual(run_cli("--no-hygiene", "-c", source)[1], "first second\n")

    def test_macro_error_exit_status(self):
        status, _, err = run_cli("-c", "print nope!(1)")
        self.assertEqual(status, 65)
        self.assertIn("<command>:1:7: macro error: undefined macro 'nope'", err)

    def test_repl_remembers_macros(self):
        status, out, err = run_cli(stdin="macro sq(e) => e * e\nsq!(7)\n")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("49\n", out)

    def test_expander_keeps_macros_between_repl_inputs(self):
        expander = Expander(repl=True)
        expander.expand_program(parse(tokenize("macro m(x) => x")))
        expander.expand_program(parse(tokenize("macro m(x) => x + 1")))  # redefining is fine in the REPL
        self.assertEqual(len(expander.expand_program(parse(tokenize("print m!(1)"))).body), 1)


if __name__ == "__main__":
    unittest.main()
