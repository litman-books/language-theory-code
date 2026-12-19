"""Stage 7: unparse.py must print source that parses back to the very same tree."""

import os
import unittest

from support import example_programs, front, parse, run, tokenize

from ast_nodes import dump
from unparse import unparse

TRICKY = [
    "print (1 + 2) * 3",
    "print 1 - (2 - 3)",
    "print 1 - 2 - 3",
    "print (1 < 2) == true",
    "print not a == b",
    "print (not a) == b",
    "print not (a and b) or c",
    "print -(-x), - -3, -(1 + 2), -f(1)",
    'print "quote \\" backslash \\\\ newline \\n tab \\t"',
    "print 2.5, 10, 0.1, 100000000000000000000.0, 0.0000001",
    "({a: 1}).a",
    "({a: [1]}).a[0] = 2",
    "print (fn(x) => x)(1)",
    "print 1 + (fn(x) => x)(2)",
    "let f = fn(x) {\n  if x { return 1 }\n  return 2\n}",
    "print map([1], fn(x) { let y = x\n return y * 2 })",
    "let g = fn(a) => fn(b) => a + b",
    "print xs[0].f(1)[2]",
    "let t: fn(Int) -> Int = fn(n: Int) -> Int => n",
    "fn h(a: Int, b) -> Str { return \"s\" }",
    "if a { print 1 } else if b { print 2 } else { print 3 }",
    "while false { }",
    "{ let local = 1 }",
    "print",
    "let r = {}\nlet e = []",
]


def same_tree_after_round_trip(test, program):
    text = unparse(program)
    again = parse(tokenize(text))
    test.assertEqual(dump(again), dump(program), "unparsed text:\n" + text)
    return text


class RoundTripTests(unittest.TestCase):
    def test_tricky_cases_round_trip(self):
        for source in TRICKY:
            with self.subTest(source=source):
                same_tree_after_round_trip(self, parse(tokenize(source)))

    def test_every_example_round_trips_and_still_prints_the_same(self):
        for path in example_programs():
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            fsm = path.endswith(".fsm")
            with self.subTest(example=os.path.basename(path)):
                expanded = front(source, fsm=fsm)
                text = same_tree_after_round_trip(self, expanded)
                self.assertEqual(run(text), run(source, fsm=fsm))

    def test_parentheses_only_where_needed(self):
        self.assertEqual(unparse(parse(tokenize("print (a * b) + c, a * (b + c)"))), "print a * b + c, a * (b + c)\n")

    def test_layout(self):
        source = "fn f(n) {\nif n > 0 { return 1 } else { return 0 }\n}"
        self.assertEqual(unparse(parse(tokenize(source))),
                         "fn f(n) {\n    if n > 0 {\n        return 1\n    } else {\n        return 0\n    }\n}\n")


if __name__ == "__main__":
    unittest.main()
