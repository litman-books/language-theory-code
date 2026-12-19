"""The bytecode compiler and VM must agree with the tree-walker, output AND errors."""

import io
import unittest

from support import example_programs, parse, run, run_cli, run_vm, tokenize

from bytecode import disassemble
from compiler import CompileError, compile_program
from errors import MustardError, MustardRuntimeError
from vm import VM


def outcome(runner, source):
    """What a run produced: ('ok', output) or ('error', message, line, col)."""
    try:
        return ("ok", runner(source))
    except MustardError as err:
        return ("error", err.message, err.line, err.col)


ERROR_PROGRAMS = [
    "print 10 / (5 - 5)",
    "print 1 + true",
    'print "a" < 1',
    "if 3 { print 1 }",
    "let n = 0\nwhile n { n = n + 1 }",
    "print 1 == 1 and 7",
    "print false or nil",
    "print not 4",
    "print -true",
    "print missing",
    "nope = 1",
    "let a = 1\nlet a = 2",
    "fn f(a) { return a }\nprint f(1, 2)",
    "let x = 3\nprint x(1)",
    "fn f(n) {\n  return 10 / n\n}\nprint f(0)",
    "fn deep(n) { return deep(n + 1) }\ndeep(0)",
    "fn f() { }\nfn f() { }",
    "{ let y = 1 }\nprint y",
    # stage 6: lists, records and builtins
    "let xs = [1, 2]\nprint xs[2]",
    'let xs = [1]\nprint xs["a"]',
    "let r = { a: 1 }\nprint r.b",
    "print 3.x",
    'let s = "abc"\ns[0] = "x"',
    "let r = {}\nr[1] = 2",
    "print [1] + [2]",
    "print len(5)",
    "print append(1, 2)",
    'print int("12a")',
    "print range(1, 3)(0)",
    "fn bad(x) { return x / 0 }\nprint map([1], bad)",
    "fn yes(x) { return 1 }\nprint filter([1], yes)",
    "fn f(n) { return map([n], f) }\nf(0)",
    "print reduce([1, 2], len, 0)",
    "len = 5",
    "fn f() { len = 5 }\nf()",
]

# Examples that use closures (anonymous or nested functions), which the VM does not
# support yet: compiling them must fail with the "not supported" message instead.
VM_UNSUPPORTED = {"anonymous.mus", "closures.mus", "closures_in_a_loop.mus"}


class DifferentialTests(unittest.TestCase):
    def test_every_example_prints_the_same_in_every_mode(self):
        for path in example_programs():
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            fsm = path.endswith(".fsm")
            expected = run(source, fsm=fsm)
            name = path.rsplit("/", 1)[-1]
            with self.subTest(example=name):
                if name in VM_UNSUPPORTED:
                    with self.assertRaises(CompileError) as caught:
                        run_vm(source, fsm=fsm)
                    self.assertIn("not supported by the VM yet", caught.exception.message)
                    continue
                self.assertEqual(run_vm(source, fsm=fsm), expected)
                self.assertEqual(run_vm(source, optimize=True, fsm=fsm), expected)

    def test_errors_match_the_tree_walker_exactly(self):
        for source in ERROR_PROGRAMS:
            with self.subTest(source=source):
                expected = outcome(run, source)
                self.assertEqual(expected[0], "error")
                self.assertEqual(outcome(run_vm, source), expected)
                self.assertEqual(outcome(lambda s: run_vm(s, optimize=True), source), expected)

    def test_output_before_an_error_is_kept(self):
        out = io.StringIO()
        script = compile_program(parse(tokenize("print 1\nprint 2 / 0")))
        with self.assertRaises(MustardRuntimeError):
            VM(out).run(script)
        self.assertEqual(out.getvalue(), "1\n")


class CompilerTests(unittest.TestCase):
    def listing(self, source):
        return disassemble(compile_program(parse(tokenize(source))))

    def test_locals_use_slots_and_globals_use_names(self):
        text = self.listing("let g = 1\nfn f(a) { let b = a + g\n return b }")
        self.assertIn("DEFINE_GLOBAL", text)
        self.assertIn("GET_LOCAL", text)
        self.assertIn("GET_GLOBAL", text)
        self.assertIn("== f (1 params, 2 local slots) ==", text)

    def test_while_jumps_back_and_is_back_patched(self):
        script = compile_program(parse(tokenize("let i = 0\nwhile i < 3 { i = i + 1 }")))
        jumps = [(i, op, arg) for i, (op, arg) in enumerate(script.chunk.code) if op in (10, 11)]
        (cond_at, _, exit_to), (back_at, _, back_to) = jumps
        self.assertLess(back_to, cond_at)  # the JUMP goes backward to the condition
        self.assertEqual(exit_to, back_at + 1)  # JUMP_IF_FALSE was patched to just past the loop

    def test_block_scope_in_the_compiler(self):
        self.assertEqual(run_vm("let x = 1\n{ let x = 2\n print x }\nprint x"), "2\n1\n")

    def test_redeclaring_a_local_is_a_compile_error(self):
        with self.assertRaises(CompileError):
            compile_program(parse(tokenize("{ let a = 1\n let a = 2 }")))

    def test_deep_recursion_on_the_vm(self):
        self.assertEqual(run_vm("fn down(n) { if n == 0 { return 0 } return down(n - 1) }\nprint down(990)"), "0\n")


class VMSubsetTests(unittest.TestCase):
    """Stage 6: the VM runs lists, records, builtins and top-level functions as values,
    but not closures. Asking for one is a compile error that names the feature."""

    def compile_error(self, source):
        with self.assertRaises(CompileError) as caught:
            compile_program(parse(tokenize(source)))
        return caught.exception

    def test_anonymous_function_is_not_supported_yet(self):
        err = self.compile_error("let f = 1\nlet g = fn(x) => x")
        self.assertEqual(err.message, "not supported by the VM yet: anonymous functions (closures); run it without --vm")
        self.assertEqual((err.line, err.col), (2, 9))

    def test_nested_function_is_not_supported_yet(self):
        err = self.compile_error("fn outer() {\n  fn inner() { return 1 }\n  return inner()\n}")
        self.assertIn("the function 'inner' declared inside a block or function (closures)", err.message)
        self.assertEqual((err.line, err.col), (2, 3))

    def test_function_inside_a_top_level_block_is_not_supported_yet(self):
        err = self.compile_error("let x = 1\n{\n  let x = 2\n  fn f() { return x }\n  print f()\n}")
        self.assertIn("the function 'f' declared inside a block or function", err.message)
        self.assertEqual((err.line, err.col), (4, 3))

    def test_top_level_functions_are_values_on_the_vm(self):
        source = "fn sq(x) { return x * x }\nlet fs = [sq, len]\nprint fs[0](4), fs[1]([1, 2]), map([1, 2], sq)"
        self.assertEqual(run_vm(source), "16 2 [1, 4]\n")

    def test_builtin_callbacks_reenter_the_vm(self):
        source = "fn add(a, b) { return a + b }\nfn big(x) { return x > 2 }\nprint reduce(filter(range(0, 6), big), add, 0)"
        self.assertEqual(run_vm(source), "12\n")

    def test_cli_reports_unsupported_feature_with_exit_65(self):
        status, out, err = run_cli("--vm", "-c", "print map([1], fn(x) => x)")
        self.assertEqual((status, out), (65, ""))
        self.assertIn("compile error: not supported by the VM yet: anonymous functions", err)


class CommandLineTests(unittest.TestCase):
    def test_vm_flag(self):
        self.assertEqual(run_cli("--vm", "-c", "print 6 * 7")[:2], (0, "42\n"))

    def test_dis_flag_prints_bytecode_and_does_not_run(self):
        status, out, _ = run_cli("--dis", "-c", "print 1 / 0")
        self.assertEqual(status, 0)
        self.assertIn("BINARY", out)
        self.assertIn("PRINT", out)

    def test_vm_runtime_error_exit_status_and_position(self):
        status, _, err = run_cli("--vm", "-c", "print 1\nprint 2 % 0")
        self.assertEqual(status, 70)
        self.assertIn("<command>:2:9: runtime error: modulo by zero", err)

    def test_vm_refuses_dynamic_scope(self):
        self.assertEqual(run_cli("--vm", "--dynamic-scope", "-c", "print 1")[0], 65)

    def test_vm_repl_echoes(self):
        status, out, err = run_cli("--vm", stdin="let a = 20\na + 22\nfn f(x) {\n  return x * 2\n}\nf(4)\n")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("42\n", out)
        self.assertIn("8\n", out)


if __name__ == "__main__":
    unittest.main()
