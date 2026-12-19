#!/usr/bin/env python3
"""pratt_trace.py -- watch Mustard's Pratt loop make its decisions. (Chapter 3.)

    python3 pratt_trace.py "1 + 2 * 3 - 4"
    python3 pratt_trace.py "not 1 + 1 == 2 or false"

It wraps Parser.expression from mustard/parser.py for this run only (the file is not
changed) and prints every call: the min_bp it was given, the token it started at, what
it returned, and why it stopped -- the next token is not an operator, or it is one whose
left binding power is below min_bp, so it belongs to an enclosing, looser call.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mustard"))
import parser as mustard  # noqa: E402  (mustard/parser.py)
from ast_nodes import dump  # noqa: E402
from errors import MustardError, format_error  # noqa: E402
from lexer import tokenize  # noqa: E402


def sexpr(node):
    """(+ 1 (* 2 3)) for 1 + 2 * 3: the tree on one line."""
    kind = type(node).__name__
    if kind in ("Binary", "Logical"):
        return f"({node.op} {sexpr(node.left)} {sexpr(node.right)})"
    if kind == "Unary":
        return f"({node.op} {sexpr(node.operand)})"
    if kind == "Call":
        return "(call " + " ".join(sexpr(n) for n in [node.callee, *node.args]) + ")"
    if kind == "Name":
        return node.name
    if kind == "String":
        return '"' + node.value + '"'
    if kind in ("Bool", "Nil"):
        return "nil" if kind == "Nil" else str(node.value).lower()
    return repr(node.value)


def why_stop(tok, min_bp):
    if tok.kind in mustard.INFIX:
        return f"'{tok.text}' has left bp {mustard.INFIX[tok.kind][0]} < {min_bp}"
    return f"{mustard.describe(tok)} is not an infix operator"


original = mustard.Parser.expression
depth = 0


def traced(self, min_bp=0):
    global depth
    indent = "  " * depth
    print(f"{indent}expression(min_bp={min_bp}) starts at {mustard.describe(self.peek())}")
    depth += 1
    try:
        result = original(self, min_bp)
    finally:
        depth -= 1
    print(f"{indent}-> {sexpr(result)}   (stops: {why_stop(self.peek(), min_bp)})")
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.exit('usage: python3 pratt_trace.py "EXPRESSION"')
    mustard.Parser.expression = traced
    try:
        program = mustard.parse(tokenize(argv[0]))
    except MustardError as err:
        print(format_error(err, argv[0], "<expression>"))
        return 65
    print()
    print(dump(program))
    return 0


if __name__ == "__main__":
    sys.exit(main())
