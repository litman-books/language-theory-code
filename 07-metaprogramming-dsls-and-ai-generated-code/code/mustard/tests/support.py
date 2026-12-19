"""support.py -- helpers shared by the test files (it is not a test file itself).

Run the tests from the stage directory:

    python3 -m unittest discover -s tests -v
"""

import io
import os
import subprocess
import sys

STAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STAGE_DIR not in sys.path:
    sys.path.insert(0, STAGE_DIR)

from compiler import compile_program  # noqa: E402  (the path must be set up first)
from fsm import compile_fsm  # noqa: E402
from interpreter import Interpreter  # noqa: E402
from lexer import tokenize  # noqa: E402
from macros import Expander  # noqa: E402
from optimizer import optimize_tree, thread_jumps  # noqa: E402
from parser import parse  # noqa: E402
from vm import VM  # noqa: E402

EXAMPLES_DIR = os.path.join(STAGE_DIR, "examples")


def front(source, hygiene=True, fsm=False):
    """Source text -> a syntax tree with every macro expanded (fsm=True: a .fsm file)."""
    program = compile_fsm(source) if fsm else parse(tokenize(source))
    return Expander(hygiene).expand_program(program)


def run(source, dynamic_scope=False, hygiene=True, fsm=False):
    """Run Mustard source in this process and return everything it printed."""
    out = io.StringIO()
    Interpreter(out, dynamic_scope=dynamic_scope).run(front(source, hygiene, fsm))
    return out.getvalue()


def run_vm(source, optimize=False, fsm=False):
    """Compile Mustard source to bytecode, run it on the VM, return what it printed."""
    program = front(source, fsm=fsm)
    if optimize:
        optimize_tree(program)
    script = compile_program(program)
    if optimize:
        thread_jumps(script)
    out = io.StringIO()
    VM(out).run(script)
    return out.getvalue()


def run_cli(*args, stdin=None):
    """Run mustard.py as a separate process. Returns (exit status, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, os.path.join(STAGE_DIR, "mustard.py"), *args],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=STAGE_DIR,
        timeout=120,
    )
    return proc.returncode, proc.stdout, proc.stderr


def parse_expr(source):
    """Parse a one-expression program and return the expression's tree."""
    return parse(tokenize(source)).body[0].expr


def sexpr(node):
    """A compact Lisp-style picture of an expression tree: 1 + 2 * 3 -> (+ 1 (* 2 3))."""
    kind = type(node).__name__
    if kind == "Number":
        return repr(node.value)
    if kind == "String":
        return '"' + node.value + '"'
    if kind == "Bool":
        return "true" if node.value else "false"
    if kind == "Nil":
        return "nil"
    if kind == "Name":
        return node.name
    if kind == "Unary":
        return f"({node.op} {sexpr(node.operand)})"
    if kind in ("Binary", "Logical"):
        return f"({node.op} {sexpr(node.left)} {sexpr(node.right)})"
    if kind == "Call":
        return "(call " + " ".join(sexpr(n) for n in [node.callee, *node.args]) + ")"
    raise ValueError(f"sexpr does not know {kind}")


def example_programs(suffix=".expected"):
    """Every examples/*.mus or *.fsm file with a matching .expected (or .expected_error) file."""
    names = sorted(f for f in os.listdir(EXAMPLES_DIR) if f.endswith((".mus", ".fsm")))
    return [os.path.join(EXAMPLES_DIR, n) for n in names if os.path.exists(os.path.join(EXAMPLES_DIR, stem(n) + suffix))]


def stem(path):
    """examples/turnstile.fsm -> examples/turnstile"""
    return path.rsplit(".", 1)[0]
