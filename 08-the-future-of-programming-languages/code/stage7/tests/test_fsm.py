"""Stage 7: the .fsm state-machine language (fsm.py), an external DSL compiled to Mustard."""

import os
import unittest

from support import EXAMPLES_DIR, front, run, run_cli, run_vm, tokenize

from errors import ErrorList
from fsm import FsmError, compile_fsm, fsm_tokens
from typecheck import check_program

PARITY = '''machine parity
states even, odd
start even
accept even
even on "1" -> odd
odd on "1" -> even
even on "0" -> even
odd on "0" -> odd
test "", "1", "11", "1011"
'''


def fsm_errors(source):
    try:
        compile_fsm(source)
    except ErrorList as errs:
        return [(e.line, e.kind, e.message) for e in errs.errors]
    return []


class LexingTests(unittest.TestCase):
    def test_same_lexer_loop_different_table_and_keywords(self):
        kinds = [t.kind for t in fsm_tokens('locked on coin -> unlocked\ntest "a", "b" // note')]
        self.assertEqual(kinds, ["IDENT", "on", "IDENT", "->", "IDENT", "NEWLINE", "test", "STRING", ",", "STRING", "EOF"])

    def test_the_two_languages_keep_their_keywords_apart(self):
        self.assertEqual(fsm_tokens("let")[0].kind, "IDENT")  # Mustard's keyword is a name here
        self.assertEqual(tokenize("states")[0].kind, "IDENT")  # and the reverse
        self.assertEqual(run("let states = 2\nlet on = 3\nprint states * on"), "6\n")


class RunTests(unittest.TestCase):
    def test_character_machine(self):
        self.assertEqual(run(PARITY, fsm=True), (
            "machine parity: 2 states, 4 transitions, reads characters\n"
            '"" -> even: accept\n"1" -> odd: reject\n"11" -> even: accept\n"1011" -> odd: reject\n'))

    def test_word_machine_and_a_stuck_input(self):
        source = 'machine door\nstates shut, open\nstart shut\naccept shut\nshut on push -> open\nopen on pull -> shut\ntest "push pull", "pull"\n'
        self.assertEqual(run(source, fsm=True).splitlines()[1:], [
            '"push pull" -> shut: accept', '"pull" -> stuck in shut on pull: reject'])

    def test_generated_program_type_checks_and_runs_on_the_vm(self):
        self.assertEqual(check_program(front(PARITY, fsm=True)), [])
        self.assertEqual(run_vm(PARITY, fsm=True), run(PARITY, fsm=True))

    def test_no_accepting_states_means_everything_is_rejected(self):
        source = 'machine none\nstates s\nstart s\ns on a -> s\ntest "a"\n'
        self.assertIn('"a" -> s: reject', run(source, fsm=True))


class ErrorTests(unittest.TestCase):
    def test_nondeterminism_is_rejected(self):
        errors = fsm_errors(PARITY + 'even on "1" -> even\n')
        self.assertEqual(errors, [(10, "fsm error",
                                   "'even' on 1 already goes to 'odd' (line 5); two choices would make the machine nondeterministic")])

    def test_unknown_states_and_missing_lines(self):
        errors = fsm_errors("states a\na on x -> b\naccept c\n")
        self.assertEqual([m for _, _, m in errors], [
            "missing 'machine NAME' line",
            "missing 'start STATE' line",
            "unknown state 'b' (declare it on the states line)",
            "unknown accepting state 'c'",
        ])

    def test_syntax_errors_recover_line_by_line(self):
        errors = fsm_errors("machine m\nstates a\nstart a\na on x\na x -> a\ntest 5\n")
        self.assertEqual([(line, kind) for line, kind, _ in errors],
                         [(4, "syntax error"), (5, "syntax error"), (6, "lexical error"), (6, "syntax error")])

    def test_errors_are_fsm_errors(self):
        with self.assertRaises(ErrorList) as caught:
            compile_fsm("machine m\nstates a\nstart b\n")
        self.assertIsInstance(caught.exception.errors[0], FsmError)


class CommandLineTests(unittest.TestCase):
    def test_runs_by_extension(self):
        status, out, _ = run_cli(os.path.join(EXAMPLES_DIR, "divisible_by_3.fsm"))
        self.assertEqual(status, 0)
        self.assertIn('"1001" -> r0: accept', out)

    def test_expand_shows_the_generated_mustard(self):
        status, out, _ = run_cli("--expand", os.path.join(EXAMPLES_DIR, "turnstile.fsm"))
        self.assertEqual(status, 0)
        self.assertTrue(out.startswith("fn step(state, event) {\n"))

    def test_static_errors_exit_65(self):
        status, _, err = run_cli(os.path.join("examples", "broken.fsm"))
        self.assertEqual(status, 65)
        self.assertIn("nondeterministic", err)


if __name__ == "__main__":
    unittest.main()
