"""Tests for the scanner: characters -> tokens."""

import unittest

from support import tokenize  # support puts the stage directory on sys.path

from errors import LexError


def kinds(source):
    return [t.kind for t in tokenize(source)]


class LexerTests(unittest.TestCase):
    def test_numbers_and_operators(self):
        self.assertEqual(kinds("print 1 + 2.5"), ["print", "NUMBER", "+", "NUMBER", "EOF"])

    def test_number_values_keep_int_and_float_apart(self):
        toks = tokenize("12 12.5")
        self.assertEqual((toks[0].value, type(toks[0].value)), (12, int))
        self.assertEqual((toks[1].value, type(toks[1].value)), (12.5, float))

    def test_dot_without_digit_is_not_part_of_the_number(self):
        with self.assertRaises(LexError):  # stage 1 has no '.' token at all
            tokenize("1.")

    def test_line_and_column(self):
        toks = tokenize("print 1\n  print 22")
        self.assertEqual([(t.kind, t.line, t.col) for t in toks],
                         [("print", 1, 1), ("NUMBER", 1, 7), ("NEWLINE", 1, 8),
                          ("print", 2, 3), ("NUMBER", 2, 9), ("EOF", 2, 11)])

    def test_comments_and_spaces_are_skipped(self):
        self.assertEqual(kinds("1 // a comment\n2"), ["NUMBER", "NEWLINE", "NUMBER", "EOF"])

    def test_newline_inside_parentheses_is_dropped(self):
        self.assertEqual(kinds("(1 +\n 2)\n"), ["(", "NUMBER", "+", "NUMBER", ")", "NEWLINE", "EOF"])

    def test_keyword_versus_identifier(self):
        self.assertEqual(kinds("print printer"), ["print", "IDENT", "EOF"])

    def test_unexpected_character_reports_position(self):
        with self.assertRaises(LexError) as ctx:
            tokenize("1 +\n  $")
        self.assertEqual((ctx.exception.line, ctx.exception.col), (2, 3))

    def test_non_ascii_digits_are_not_numbers(self):
        with self.assertRaises(LexError):
            tokenize("\u0663")  # ARABIC-INDIC DIGIT THREE: str.isdigit() says yes, Mustard says no


class StageTwoLexerTests(unittest.TestCase):
    def test_strings_and_escapes(self):
        tok = tokenize(r'"a\tb\n\"q\" \\"')[0]
        self.assertEqual((tok.kind, tok.value), ("STRING", 'a\tb\n"q" \\'))

    def test_unterminated_string(self):
        with self.assertRaises(LexError) as ctx:
            tokenize('let s = "abc\nprint s')
        self.assertEqual((ctx.exception.line, ctx.exception.col), (1, 9))

    def test_unknown_escape(self):
        with self.assertRaises(LexError) as ctx:
            tokenize(r'"a\qb"')
        self.assertIn("unknown escape", ctx.exception.message)

    def test_maximal_munch_on_two_character_operators(self):
        self.assertEqual(kinds("a<=b==c!=d=e"), ["IDENT", "<=", "IDENT", "==", "IDENT", "!=", "IDENT", "=", "IDENT", "EOF"])

    def test_keywords(self):
        self.assertEqual(kinds("let fn if else while return true false nil and or not lettuce"),
                         ["let", "fn", "if", "else", "while", "return", "true", "false", "nil", "and", "or", "not", "IDENT", "EOF"])

    def test_newlines_kept_inside_braces_but_dropped_inside_parentheses(self):
        self.assertEqual(kinds("{\nf(1,\n2)\n}"), ["{", "NEWLINE", "IDENT", "(", "NUMBER", ",", "NUMBER", ")", "NEWLINE", "}", "EOF"])

    def test_bang_alone_is_not_an_operator_yet(self):
        with self.assertRaises(LexError):
            tokenize("!x")

if __name__ == "__main__":
    unittest.main()
