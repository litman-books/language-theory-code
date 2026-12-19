#!/usr/bin/env python3
"""mustard.py -- the command line for Mustard (stage 3).

    python3 mustard.py                       start the REPL (Ctrl-D quits)
    python3 mustard.py program.mus           run a program
    python3 mustard.py -c "print 1 + 2"      run a program given on the command line
    python3 mustard.py --tokens program.mus  show the tokens, then stop
    python3 mustard.py --ast program.mus     show the syntax tree, then stop
    python3 mustard.py --dynamic-scope program.mus
                                             look names up in the CALLER's scope instead
                                             of the scope where the function was written

--tokens and --ast may be combined. In the REPL they print each stage for every input and
THEN the value, which turns the REPL into a pipeline explorer. In the REPL an input that
leaves a { open continues on the next line, and `let` may re-declare a top-level name.

Errors found before running are collected, not just the first: the table-driven lexer and
the Pratt parser both recover and keep going, and every error is printed in source order.

Exit status: 0 success, 65 an error found before running (lexical or syntax),
70 an error while running, 66 the file could not be read. (65, 66 and 70 are the
Unix sysexits codes for bad input data, missing input and an internal failure.)
"""

import argparse
import sys

from ast_nodes import ExprStmt, Program, dump
from errors import ErrorList, MustardError, MustardRuntimeError, format_error
from interpreter import Interpreter
from lexer import format_tokens, tokenize
from parser import parse
from values import show

EXIT_OK, EXIT_STATIC, EXIT_NO_INPUT, EXIT_RUNTIME = 0, 65, 66, 70
STAGE = 3


def build_arg_parser():
    ap = argparse.ArgumentParser(prog="mustard.py", description=f"Mustard, stage {STAGE}.")
    ap.add_argument("file", nargs="?", help="a .mus program (omit it for the REPL)")
    ap.add_argument("-c", dest="command", metavar="CODE", help="run CODE instead of a file")
    ap.add_argument("--tokens", action="store_true", help="print the token list")
    ap.add_argument("--ast", action="store_true", help="print the abstract syntax tree")
    ap.add_argument("--dynamic-scope", action="store_true", help="use dynamic instead of lexical scope")
    return ap


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    if args.command is not None:
        return run_source(args.command, "<command>", args)
    if args.file is None:
        return repl(args)
    try:
        with open(args.file, encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        print(f"mustard: cannot read {args.file}: {exc.strerror}", file=sys.stderr)
        return EXIT_NO_INPUT
    return run_source(source, args.file, args)


def run_source(source, filename, args, out=None):
    """Run the whole pipeline on one program and return an exit status."""
    out = out or sys.stdout
    try:
        program = front_end(source, args, out)
        if args.tokens or args.ast:
            return EXIT_OK
        Interpreter(out, dynamic_scope=args.dynamic_scope).run(program)
    except MustardError as err:
        print(format_error(err, source, filename), file=sys.stderr)
        return EXIT_RUNTIME if isinstance(err, MustardRuntimeError) else EXIT_STATIC
    except RecursionError:
        print(f"{filename}: error: the program is nested too deeply for this implementation", file=sys.stderr)
        return EXIT_RUNTIME
    return EXIT_OK


def front_end(source, args, out):
    """Lex and parse, printing --tokens / --ast if asked. Raises every static error at once."""
    errors = []
    tokens = tokenize(source, errors)
    if args.tokens:
        print(format_tokens(tokens), file=out)
    program = parse(tokens, errors)
    if errors:
        raise ErrorList(errors)
    if args.ast:
        print(dump(program), file=out)
    return program


def read_input():
    """Read one REPL input: keep reading lines while a '{' is still open."""
    source = input("mustard> ")
    while True:
        try:
            kinds = [t.kind for t in tokenize(source)]
        except MustardError:
            return source  # let the real pipeline report it
        if kinds.count("{") <= kinds.count("}"):
            return source
        source += "\n" + input("     ... ")


def repl(args):
    print(f"Mustard stage {STAGE}. Type an expression or a statement; Ctrl-D quits.")
    interp = Interpreter(dynamic_scope=args.dynamic_scope, repl=True)
    while True:
        try:
            source = read_input()
        except EOFError:
            print()
            return EXIT_OK
        except KeyboardInterrupt:
            print()
            continue
        try:
            program = front_end(source, args, sys.stdout)
            # Run every statement; if the last one is a bare expression, echo its value.
            body = program.body
            echo = body and isinstance(body[-1], ExprStmt)
            interp.run(Program(body[:-1] if echo else body))
            if echo:
                print(show(interp.evaluate(body[-1].expr, interp.globals)))
        except MustardError as err:
            print(format_error(err, source, "<repl>"), file=sys.stderr)
        except RecursionError:
            print("error: the input is nested too deeply for this implementation", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
