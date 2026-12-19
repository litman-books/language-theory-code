"""grammar.ebnf must agree with the lexer and be well formed.

These checks are cheap and catch the commonest drift: an operator added to the lexer
but not the grammar (or the reverse), or a rule used but never defined.
"""

import os
import re
import unittest

from support import STAGE_DIR

from lexer import KEYWORDS, TOKEN_TABLE

TOKEN_CLASSES = {"NUMBER", "STRING", "IDENT", "NEWLINE", "EOF"}


def read_grammar():
    with open(os.path.join(STAGE_DIR, "grammar.ebnf"), encoding="utf-8") as fh:
        text = fh.read()
    return re.sub(r"\(\*.*?\*\)", " ", text, flags=re.S)  # drop (* comments *)


def rules(text):
    """{rule name: right-hand side} for every `name = ... ;` in the grammar."""
    out = {}
    for match in re.finditer(r"([a-z_]+)\s*=(.*?);\s*(?=[a-z_]+\s*=|$)", text, flags=re.S):
        out[match.group(1)] = match.group(2)
    return out


class GrammarTests(unittest.TestCase):
    def setUp(self):
        self.text = read_grammar()
        self.rules = rules(self.text)

    def test_terminals_match_the_lexer_exactly(self):
        terminals = set(re.findall(r'"([^"]+)"', self.text))
        operators = {kind for kind, _ in TOKEN_TABLE if not kind.isupper()}
        self.assertEqual(terminals, KEYWORDS | operators)

    def test_every_rule_used_is_defined_and_every_rule_is_used(self):
        used = set()
        for rhs in self.rules.values():
            rhs = re.sub(r'"[^"]*"', " ", rhs)
            used |= set(re.findall(r"\b[A-Za-z_]+\b", rhs))
        self.assertEqual({u for u in used if u.isupper()} - TOKEN_CLASSES, set())
        lowercase = {u for u in used if not u.isupper()}
        self.assertEqual(lowercase - set(self.rules), set(), "used but not defined")
        self.assertEqual(set(self.rules) - lowercase - {"program"}, set(), "defined but never used")

    def test_the_grammar_has_the_rules_the_parser_has(self):
        for name in ("program", "statement", "let_stmt", "fn_decl", "if_stmt", "while_stmt", "block",
                     "return_stmt", "print_stmt", "assign_or_expr", "expression", "comparison", "primary"):
            self.assertIn(name, self.rules)


if __name__ == "__main__":
    unittest.main()
