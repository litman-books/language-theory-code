#!/usr/bin/env python3
"""mustard.py -- the command line for Mustard (stage 7).

    python3 mustard.py                       start the REPL (Ctrl-D quits)
    python3 mustard.py program.mus           run a program
    python3 mustard.py -c "print 1 + 2"      run a program given on the command line
    python3 mustard.py --tokens program.mus  show the tokens, then stop
    python3 mustard.py --ast program.mus     show the syntax tree, then stop
    python3 mustard.py --dynamic-scope program.mus
                                             look names up in the CALLER's scope instead
                                             of the scope where the function was written
    python3 mustard.py --check program.mus   run the static type checker only
    python3 mustard.py --no-check program.mus
                                             run without type checking first
    python3 mustard.py --vm program.mus      compile to bytecode and run it on the stack VM
    python3 mustard.py --dis program.mus     show the bytecode (disassembly), then stop
    python3 mustard.py -O --vm program.mus   optimize first (constant folding, dead
                                             branches, jump threading)
    python3 mustard.py --expand program.mus  print the program after macro expansion, then stop
    python3 mustard.py --no-hygiene program.mus
                                             expand macros WITHOUT renaming their variables
                                             (to see variable capture happen)
    python3 mustard.py machine.fsm           a state machine in the .fsm language (fsm.py),
                                             compiled to a Mustard program and run

The tree-walking interpreter stays the default: it is the reference semantics, and the
VM is tested against it. -O also applies the tree optimizations to the tree-walker.
Stage 7: macros are expanded right after parsing, before the checker and either engine.
Stage 6: the VM runs a SUBSET of the language. Closures (anonymous functions and functions
declared inside other functions) are a compile error under --vm that names the feature.

By default a program is type-checked and runs only if the checker finds no errors. The
checker assumes lexical scope, so --dynamic-scope skips it (unless --check is given).

--tokens and --ast may be combined. In the REPL they print each stage for every input and
THEN the value, which turns the REPL into a pipeline explorer. In the REPL an input that
leaves a { open continues on the next line, and `let` may re-declare a top-level name.

Errors found before running are collected, not just the first: the table-driven lexer and
the Pratt parser both recover and keep going, and every error is printed in source order.

Exit status: 0 success, 65 an error found before running (lexical, syntax, type or compile),
70 an error while running, 66 the file could not be read. (65, 66 and 70 are the
Unix sysexits codes for bad input data, missing input and an internal failure.)
"""

import argparse
import sys

from ast_nodes import ExprStmt, Program, Return, dump
from bytecode import disassemble
from compiler import compile_program
from errors import ErrorList, MustardError, MustardRuntimeError, format_error
from fsm import compile_fsm, fsm_tokens
from interpreter import Interpreter
from lexer import format_tokens, tokenize
from macros import Expander
from optimizer import optimize_tree, thread_jumps
from parser import parse
from typecheck import TypeChecker
from unparse import unparse
from values import show
from vm import VM

EXIT_OK, EXIT_STATIC, EXIT_NO_INPUT, EXIT_RUNTIME = 0, 65, 66, 70
STAGE = 7


def build_arg_parser():
    ap = argparse.ArgumentParser(prog="mustard.py", description=f"Mustard, stage {STAGE}.")
    ap.add_argument("file", nargs="?", help="a .mus program or a .fsm machine (omit it for the REPL)")
    ap.add_argument("-c", dest="command", metavar="CODE", help="run CODE instead of a file")
    ap.add_argument("--tokens", action="store_true", help="print the token list")
    ap.add_argument("--ast", action="store_true", help="print the abstract syntax tree")
    ap.add_argument("--dynamic-scope", action="store_true", help="use dynamic instead of lexical scope")
    ap.add_argument("--check", action="store_true", help="type-check only; do not run")
    ap.add_argument("--no-check", action="store_true", help="skip the type checker")
    ap.add_argument("--vm", action="store_true", help="run on the bytecode VM instead of the tree-walker")
    ap.add_argument("--dis", action="store_true", help="print the bytecode and stop")
    ap.add_argument("-O", dest="optimize", action="store_true", help="optimize before running")
    ap.add_argument("--expand", action="store_true", help="print the program after macro expansion and stop")
    ap.add_argument("--no-hygiene", action="store_true", help="expand macros without renaming their variables")
    return ap


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    if args.dynamic_scope and (args.vm or args.dis):
        print("mustard: the VM implements lexical scope only; drop --dynamic-scope or --vm", file=sys.stderr)
        return EXIT_STATIC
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
        program = front_end(source, args, out, Expander(hygiene=not args.no_hygiene), filename)
        if args.tokens or args.ast or args.expand:
            return EXIT_OK
        if wants_check(args):
            type_check(program, TypeChecker())
        if args.check:
            print("no type errors", file=out)
            return EXIT_OK
        if args.optimize:
            optimize_tree(program)
        if args.vm or args.dis:
            script = compile_bytecode(program, args)
            if args.dis:
                print(disassemble(script), file=out)
                return EXIT_OK
            VM(out).run(script)
        else:
            Interpreter(out, dynamic_scope=args.dynamic_scope).run(program)
    except MustardError as err:
        print(format_error(err, source, filename), file=sys.stderr)
        return EXIT_RUNTIME if isinstance(err, MustardRuntimeError) else EXIT_STATIC
    except RecursionError:
        print(f"{filename}: error: the program is nested too deeply for this implementation", file=sys.stderr)
        return EXIT_RUNTIME
    return EXIT_OK


def front_end(source, args, out, expander, filename=""):
    """Lex, parse and expand macros, printing --tokens / --ast / --expand if asked.

    A .fsm file goes through fsm.py instead of the Mustard parser; what comes out is a
    Mustard syntax tree either way. Raises every static error at once.
    """
    if filename.endswith(".fsm"):
        if args.tokens:
            print(format_tokens(fsm_tokens(source)), file=out)
        program = compile_fsm(source)
    else:
        errors = []
        tokens = tokenize(source, errors)
        if args.tokens:
            print(format_tokens(tokens), file=out)
        program = parse(tokens, errors)
        if errors:
            raise ErrorList(errors)
    if args.ast:
        print(dump(program), file=out)
    program = expander.expand_program(program)
    if args.expand:
        print(unparse(program), end="", file=out)
    return program


def compile_bytecode(program, args):
    script = compile_program(program)
    if args.optimize:
        thread_jumps(script)
    return script


def wants_check(args):
    return args.check or not (args.no_check or args.dynamic_scope)


def type_check(program, checker):
    """Run the static checker; raise every type error at once."""
    errors = checker.check(program)
    if errors:
        raise ErrorList(errors)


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
    vm = VM(repl=True)
    checker = TypeChecker(repl=True)  # remembers the types of earlier inputs
    expander = Expander(hygiene=not args.no_hygiene, repl=True)  # and the macros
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
            program = front_end(source, args, sys.stdout, expander)
            if wants_check(args):
                type_check(program, checker)
            if args.optimize:
                optimize_tree(program)
            # Run every statement; if the last one is a bare expression, echo its value.
            body = program.body
            echo = body and isinstance(body[-1], ExprStmt)
            if args.vm:
                if echo:  # compile the last expression as the script's return value
                    body[-1] = Return(body[-1].expr, line=body[-1].line, col=body[-1].col)
                value = vm.run(compile_bytecode(program, args))
                if echo:
                    print(show(value))
            else:
                interp.run(Program(body[:-1] if echo else body))
                if echo:
                    print(show(interp.evaluate(body[-1].expr, interp.globals)))
        except MustardError as err:
            print(format_error(err, source, "<repl>"), file=sys.stderr)
        except RecursionError:
            print("error: the input is nested too deeply for this implementation", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
