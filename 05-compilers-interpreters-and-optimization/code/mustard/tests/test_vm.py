"""The bytecode compiler and VM must agree with the tree-walker, output AND errors."""

import io
import unittest

from support import example_programs, parse, run, run_cli, tokenize

from bytecode import disassemble
from compiler import CompileError, compile_program
from errors import MustardError, MustardRuntimeError
from optimizer import optimize_tree, thread_jumps
from vm import VM


def run_vm(source, optimize=False):
    program = parse(tokenize(source))
    if optimize:
        optimize_tree(program)
    script = compile_program(program)
    if optimize:
        thread_jumps(script)
    out = io.StringIO()
    VM(out).run(script)
    return out.getvalue()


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
]


class DifferentialTests(unittest.TestCase):
    def test_every_example_prints_the_same_in_every_mode(self):
        for path in example_programs():
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            expected = run(source)
            with self.subTest(example=path.rsplit("/", 1)[-1]):
                self.assertEqual(run_vm(source), expected)
                self.assertEqual(run_vm(source, optimize=True), expected)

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
