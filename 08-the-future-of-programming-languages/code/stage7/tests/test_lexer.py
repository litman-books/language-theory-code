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
        self.assertEqual(kinds("1.x"), ["NUMBER", ".", "IDENT", "EOF"])  # stage 6: '.' is field access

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

    def test_bang_is_a_token_from_stage_7_and_bang_equals_stays_whole(self):
        self.assertEqual(kinds("m!(x) a != b"), ["IDENT", "!", "(", "IDENT", ")", "IDENT", "!=", "IDENT", "EOF"])

class TableDrivenLexerTests(unittest.TestCase):
    def test_keywords_are_looked_up_after_matching_ident(self):
        self.assertEqual(kinds("letter let while_ whilex"), ["IDENT", "let", "IDENT", "IDENT", "EOF"])

    def test_longest_match_beats_table_order(self):
        from lexer import longest_match
        self.assertEqual(longest_match("<= 1", 0), ("<=", "<="))
        self.assertEqual(longest_match("// note", 0), ("COMMENT", "// note"))
        self.assertEqual(longest_match("12.5.", 0), ("NUMBER", "12.5"))
        self.assertEqual(longest_match('"ab"', 0), ("STRING", '"ab"'))  # beats UNTERMINATED by one character

    def test_every_operator_row_matches_exactly_its_own_text(self):
        from lexer import TOKEN_TABLE, longest_match
        for kind, _ in TOKEN_TABLE:
            if kind.isupper():
                continue  # token classes such as NUMBER, not single operators
            with self.subTest(kind=kind):
                self.assertEqual(longest_match(kind, 0), (kind, kind))

    def test_errors_are_collected_and_scanning_continues(self):
        errors = []
        toks = tokenize('print 1 $ 2 @\nprint "open', errors)
        self.assertEqual([(e.line, e.col) for e in errors], [(1, 9), (1, 13), (2, 7)])
        self.assertEqual([t.kind for t in toks][:4], ["print", "NUMBER", "NUMBER", "NEWLINE"])

    def test_backslash_at_end_of_line_is_unterminated(self):
        with self.assertRaises(LexError) as ctx:
            tokenize('"abc\\\nx')
        self.assertIn("unterminated", ctx.exception.message)

class AnnotationTokenTests(unittest.TestCase):
    def test_arrow_and_colon(self):
        self.assertEqual(kinds("x: Int -> - >"), ["IDENT", ":", "IDENT", "->", "-", ">", "EOF"])

if __name__ == "__main__":
    unittest.main()
