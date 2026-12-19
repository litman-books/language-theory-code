"""Tests for regex_to_dfa.py. Run from the stage3 directory: python3 -m unittest discover -s tests -v

The strongest test here is the oracle test: for every pattern in ORACLE_CASES, every
string up to length 6 over the pattern's alphabet (plus one foreign character) must get
the same verdict from our DFA, our NFA, and Python's own re.fullmatch. Agreement on tens
of thousands of strings is good evidence that parsing, Thompson's construction and the
subset construction are all right.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import io  # noqa: E402  (imports after the sys.path line on purpose)
import itertools  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402
from contextlib import redirect_stderr, redirect_stdout  # noqa: E402

from regex_to_dfa import (  # noqa: E402
    EPSILON, Alt, Char, Concat, Optional, Plus, RegexSyntaxError, Star,
    compile_regex, epsilon_closure, format_dfa_table, format_nfa, main, move,
    parse, subset_construction, thompson,
)

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "regex_to_dfa.py")
FOREIGN = "#"           # a character that appears in none of the test patterns
MAX_LENGTH = 6

# (pattern in our dialect, the same language written for Python's re).
# None means "Python reads the pattern exactly as we do". Our dialect is
# almost a subset of re, but stacked postfix operators are where they part:
#   *? and ??  are lazy quantifiers in re: same strings fully matched. Safe.
#   +?         is a lazy + in re, so re rejects "" where our (a+)? accepts it.
#   ?+ *+ ++   are possessive in re (3.11+): they never give characters back.
#   ** +* ?*   are errors in re ("multiple repeat").
# For those, the second column spells out our meaning with (?:...) groups.
ORACLE_CASES = [
    ("a", None),
    ("ab|a|abba", None),                    # alternatives of different lengths
    ("(a|b)*abb", None),                    # the textbook example
    ("(a|bc)*c", None),
    ("((a|b)(b|a))*", None),                # nested groups: even lengths only
    ("(a*b*)*", None),                      # star of something that matches ""
    ("((ab)*c|b+)?a", None),
    ("(((a)))+b", None),
    ("x?y?z?", None),
    ("(a|b)*a(a|b)(a|b)", None),            # third symbol from the end is a
    (r"a\*b", None),                        # escaped metacharacters ...
    (r"\(a\)*", None),
    (r"a\||\\", None),                      # "a|" or a single backslash
    (r"\?\+*", None),
    ("a*?", None),                          # stacked: lazy in re, same strings
    ("(ab)??c", None),
    ("a+?b", "(?:a+)?b"),                   # stacked: re would reject "b"
    ("a?+b", "(?:a?)+b"),                   # stacked: possessive in re
    ("a**b?*", "(?:a*)*(?:b?)*"),           # stacked: an error in re
    ("(ab)+*", "(?:(?:ab)+)*"),
]


def all_strings(letters, max_length):
    """Every string over `letters` of length 0 .. max_length."""
    for length in range(max_length + 1):
        for chars in itertools.product(letters, repeat=length):
            yield "".join(chars)


class OracleTests(unittest.TestCase):
    def test_dfa_nfa_and_python_re_agree_on_every_short_string(self):
        self.assertGreaterEqual(len(ORACLE_CASES), 12)
        for pattern, oracle in ORACLE_CASES:
            with self.subTest(pattern=pattern):
                nfa = thompson(parse(pattern))
                dfa = subset_construction(nfa)
                self.assertNotIn(FOREIGN, dfa.alphabet)
                python_re = re.compile(oracle if oracle is not None else pattern)
                wrong = [s for s in all_strings(dfa.alphabet + [FOREIGN], MAX_LENGTH)
                         if not (dfa.accepts(s) == nfa.accepts(s)
                                 == (python_re.fullmatch(s) is not None))]
                self.assertEqual(wrong[:5], [], f"first disagreements for {pattern!r}")

    def test_the_stacked_postfix_difference_is_real(self):
        # Why the oracle needs a second column: Python's re says no, we say yes.
        self.assertIsNone(re.fullmatch("a+?", ""))
        self.assertTrue(compile_regex("a+?").accepts(""))


class ParserTests(unittest.TestCase):
    def test_precedence_postfix_then_concat_then_alt(self):
        self.assertEqual(parse("ab*|c"),
                         Alt(Concat(Char("a"), Star(Char("b"))), Char("c")))

    def test_concatenation_nests_to_the_left(self):
        self.assertEqual(parse("abc"),
                         Concat(Concat(Char("a"), Char("b")), Char("c")))

    def test_stacked_postfix_means_nested_groups(self):
        self.assertEqual(parse("a*?"), Optional(Star(Char("a"))))
        self.assertEqual(parse("a+?"), parse("(a+)?"))
        self.assertEqual(parse("a?+*"), Star(Plus(Optional(Char("a")))))

    def test_escapes_are_literal_characters(self):
        self.assertEqual(parse(r"\*\("), Concat(Char("*"), Char("(")))
        self.assertEqual(parse("\\\\"), Char("\\"))

    def test_syntax_errors_name_the_position_and_what_was_expected(self):
        cases = [  # (pattern, 0-based position, words the message must contain)
            ("", 0, "empty regex"),
            ("a|", 2, "empty alternative"),
            ("|a", 0, "empty alternative"),
            ("a||b", 2, "empty alternative"),
            ("(a|)", 3, "empty alternative"),
            ("()", 1, "empty group"),
            ("(a", 2, "expected ')' to close the '(' at position 0"),
            ("((a)", 4, "expected ')' to close the '(' at position 0"),
            ("a)", 1, "unmatched ')'"),
            (")", 0, "unmatched ')'"),
            ("*a", 0, "nothing before it to repeat"),
            ("a|+b", 2, "nothing before it to repeat"),
            ("(?a)", 1, "nothing before it to repeat"),
            ("ab\\", 2, "trailing '\\'"),
            ("\\", 0, "trailing '\\'"),
        ]
        for pattern, position, words in cases:
            with self.subTest(pattern=pattern):
                with self.assertRaises(RegexSyntaxError) as caught:
                    parse(pattern)
                err = caught.exception
                self.assertEqual(err.position, position)
                self.assertIn(f"position {position}", str(err))
                self.assertIn("expected", str(err))
                self.assertIn(words, str(err))


class ConstructionTests(unittest.TestCase):
    def test_textbook_example_gives_five_dfa_states(self):
        # The classic compiler-textbook ("Dragon Book") result for (a|b)*abb is
        # five DFA states, A..E. That book's NFA has 11 states because its
        # concatenation merges one fragment's accept state with the next one's
        # start; we glue with an ε-edge instead, so our NFA has 14 states and
        # the sets have different members, but the count is still five.
        # Traced by hand from the edges format_nfa prints:
        #   D0 = closure({0})                    = {0,1,2,4,7,8}
        #   D1 = closure(move(D0, a) = {3,9})    = {1,2,3,4,6,7,8,9,10}
        #   D2 = closure(move(D0, b) = {5})      = {1,2,4,5,6,7,8}
        #   D3 = closure(move(D1, b) = {5,11})   = {1,2,4,5,6,7,8,11,12}
        #   D4 = closure(move(D3, b) = {5,13})   = {1,2,4,5,6,7,8,13}
        # Every other move is {3,9} on a (back to D1) or {5} on b (back to D2).
        # Only D4 holds the accept state 13. D0 and D2 behave identically (a to
        # D1, b to D2, both rejecting), so a minimizer would merge them into
        # four states; the subset construction alone does not minimize.
        nfa = thompson(parse("(a|b)*abb"))
        dfa = subset_construction(nfa)
        self.assertEqual((nfa.num_states, nfa.start, nfa.accept), (14, 0, 13))
        self.assertEqual(dfa.num_states, 5)
        self.assertEqual(dfa.states, [frozenset(s) for s in (
            {0, 1, 2, 4, 7, 8}, {1, 2, 3, 4, 6, 7, 8, 9, 10}, {1, 2, 4, 5, 6, 7, 8},
            {1, 2, 4, 5, 6, 7, 8, 11, 12}, {1, 2, 4, 5, 6, 7, 8, 13})])
        self.assertEqual(dfa.transitions, {
            (0, "a"): 1, (0, "b"): 2, (1, "a"): 1, (1, "b"): 3,
            (2, "a"): 1, (2, "b"): 2, (3, "a"): 1, (3, "b"): 4,
            (4, "a"): 1, (4, "b"): 2})
        self.assertEqual(dfa.accepting, frozenset({4}))

    def test_epsilon_closure_and_move(self):
        nfa = thompson(parse("(a|b)*abb"))
        start = epsilon_closure(nfa, {nfa.start})
        self.assertEqual(start, frozenset({0, 1, 2, 4, 7, 8}))
        self.assertEqual(move(nfa, start, "a"), frozenset({3, 9}))   # no closure
        self.assertEqual(move(nfa, start, "z"), frozenset())

    def test_thompson_single_character(self):
        nfa = thompson(Char("a"))
        self.assertEqual((nfa.num_states, nfa.start, nfa.accept), (2, 0, 1))
        self.assertEqual(nfa.edges, [[("a", 1)], []])
        self.assertIsNone(EPSILON)

    def test_dfa_can_be_exponentially_larger(self):
        # "n-th symbol from the end is a": the NFA grows by 6 states per step,
        # the DFA doubles (2**n, plus the unminimized start state).
        for n in range(1, 7):
            with self.subTest(n=n):
                nfa = thompson(parse("(a|b)*a" + "(a|b)" * (n - 1)))
                self.assertEqual(nfa.num_states, 6 * n + 4)
                self.assertEqual(subset_construction(nfa).num_states, 2 ** n + 1)


class FormatTests(unittest.TestCase):
    ROW = re.compile(r"^(->)?\s*(\*)?\s*D(\d+)\s")

    def test_table_has_markers_and_one_row_per_state(self):
        dfa = compile_regex("(a|b)*abb")
        lines = format_dfa_table(dfa).splitlines()
        self.assertEqual(len(lines), 1 + dfa.num_states)      # header + rows
        self.assertIn("->", format_dfa_table(dfa))
        self.assertIn("*", format_dfa_table(dfa))
        for i, line in enumerate(lines[1:]):
            m = self.ROW.match(line)
            self.assertIsNotNone(m, line)
            self.assertEqual(int(m.group(3)), i)
            self.assertEqual(m.group(1) is not None, i == dfa.start)
            self.assertEqual(m.group(2) is not None, i in dfa.accepting)
        self.assertTrue(lines[1].rstrip().endswith("{0,1,2,4,7,8}"))

    def test_table_shows_dash_for_missing_and_both_marks_together(self):
        lines = format_dfa_table(compile_regex("ab")).splitlines()
        self.assertEqual(lines[1].split()[:4], ["->", "D0", "D1", "-"])
        self.assertTrue(format_dfa_table(compile_regex("a*")).splitlines()[1]
                        .startswith("-> * D0"))

    def test_nfa_listing_shows_epsilon_and_labelled_edges(self):
        text = format_nfa(thompson(parse("a|b")))
        self.assertIn("--eps-->", text)
        self.assertIn("--a-->", text)


class CommandLineTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(argv)
        return status, out.getvalue(), err.getvalue()

    def test_accept_and_reject_lines(self):
        status, out, _ = self.run_main(["(a|b)*abb", "abb", "aabb", "abab", ""])
        self.assertEqual(status, 0)
        lines = out.splitlines()
        for expected in ["ACCEPT  abb", "ACCEPT  aabb", "REJECT  abab", 'REJECT  ""']:
            self.assertIn(expected, lines)
        self.assertIn("NFA:     14 states", out)
        self.assertNotIn("WARNING", out)

    def test_nfa_flag_prints_the_edges(self):
        _, out, _ = self.run_main(["--nfa", "ab", "ab"])
        self.assertIn("0 --a--> 1", out)
        self.assertIn("ACCEPT  ab", out)

    def test_syntax_error_prints_caret_and_returns_2(self):
        status, out, err = self.run_main(["(ab"])
        self.assertEqual(status, 2)
        self.assertEqual(out, "")
        lines = err.splitlines()
        self.assertTrue(lines[0].startswith("error: at position 3:"))
        self.assertEqual(lines[1], "  (ab")
        self.assertEqual(lines[2], "  " + " " * 3 + "^")    # just past the 'b'

    def test_script_runs_as_a_program(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        ok = subprocess.run([sys.executable, SCRIPT, r"a\*b", "a*b", "ab"],
                            capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("ACCEPT  a*b", ok.stdout.splitlines())
        self.assertIn("REJECT  ab", ok.stdout.splitlines())
        bad = subprocess.run([sys.executable, SCRIPT, "a|"],
                             capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("error: at position 2", bad.stderr)


if __name__ == "__main__":
    unittest.main()
