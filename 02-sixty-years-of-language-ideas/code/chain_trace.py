#!/usr/bin/env python3
"""chain_trace.py -- watch the environment chain while a Mustard (stage 2) program runs.

    python3 chain_trace.py PROGRAM.mus NAME [NAME ...] [--dynamic-scope]

Every time the program READS one of the watched names, this prints the chain of frames
the lookup walks, innermost first, and stars the frame where the name was found:

    [read x]  show_x() -> caller() * -> globals

It reuses the stage-2 interpreter in ./mustard unchanged. It only labels each new frame
(with the function that made it, or "block") and reports lookups, so the program's own
output is exactly what mustard.py prints.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mustard"))

from errors import MustardError, MustardRuntimeError, format_error  # noqa: E402
from interpreter import Interpreter  # noqa: E402
from lexer import tokenize  # noqa: E402
from parser import parse  # noqa: E402


class TracingInterpreter(Interpreter):
    def __init__(self, watch, **kwargs):
        super().__init__(**kwargs)
        self.watch = set(watch)
        self.pending = None  # the function whose call frame is about to start
        self.globals.label = "globals"

    def call(self, fn, args, caller_env):
        self.pending = getattr(fn, "name", None)
        try:
            return super().call(fn, args, caller_env)
        finally:
            self.pending = None  # the frame has been named (or the call failed)

    def execute_block(self, statements, env):
        if not hasattr(env, "label"):  # a frame we have not seen: name it
            env.label = f"{self.pending}()" if self.pending else "block"
            self.pending = None
        return super().execute_block(statements, env)

    def eval_Name(self, node, env):
        if node.name in self.watch:
            chain, frame, found = [], env, False
            while frame is not None:
                here = not found and node.name in frame.values
                found = found or here
                chain.append(frame.label + (" *" if here else ""))
                frame = frame.parent
            print(f"    [read {node.name}]  " + " -> ".join(chain), file=self.out)
        return super().eval_Name(node, env)


def main(argv):
    dynamic = "--dynamic-scope" in argv
    rest = [a for a in argv if a != "--dynamic-scope"]
    if len(rest) < 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    path, watch = rest[0], rest[1:]
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    print(f"scope rule: {'DYNAMIC' if dynamic else 'LEXICAL'}; watching {', '.join(watch)}")
    try:
        TracingInterpreter(watch, dynamic_scope=dynamic).run(parse(tokenize(source)))
    except MustardError as err:
        sys.stdout.flush()
        print(format_error(err, source, path), file=sys.stderr)
        return 70 if isinstance(err, MustardRuntimeError) else 65
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
