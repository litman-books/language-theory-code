#!/usr/bin/env python3
"""run_compare.py -- time the classic problems: Mustard (tree-walker and VM) against CPython.

    python3 run_compare.py                  warm-up 1, 5 timed repetitions per cell
    python3 run_compare.py --quick          1 warm-up, 3 repetitions
    python3 run_compare.py --mustard ../../stage7 --repeat 9

The method is bench.py's, imported from the Mustard stage directory so the two cannot
drift apart: warm-up runs first, then repeated runs summarized by the MEDIAN and the
interquartile range (IQR), and the machine is printed with the results.

Before anything is timed, every program must print exactly its ../NAME.expected output
in every column; a fast wrong answer is not a result. What is timed, for each side:

  Mustard  lexing, parsing, macro expansion, compiling (VM column) and running, in this
           Python process; no type check.
  CPython  compiling the Python twin (compare/NAME.py) and running it, in this process.

So both columns include the work of reading the source. A cell shows "n/a" if a program
uses a feature the VM does not support (closures); none of the ten classics do.
"""

import argparse
import contextlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSICS = os.path.dirname(HERE)
PROBLEMS = [
    "sieve", "hanoi", "nqueens", "binary_search", "gcd_lcm",
    "merge_sort", "balanced_brackets", "bfs_shortest_path", "word_frequency", "fib_memo",
]


def load_mustard(stage_dir):
    """Import the Mustard implementation (and bench.py) from `stage_dir`."""
    sys.path.insert(0, os.path.abspath(stage_dir))
    import bench
    from compiler import CompileError, compile_program
    from interpreter import Interpreter
    from macros import Expander
    from parser import parse_source
    from vm import VM

    def run_mustard(source, mode):
        out = io.StringIO()
        program = Expander().expand_program(parse_source(source))
        if mode == "tree":
            Interpreter(out).run(program)
        else:
            VM(out).run(compile_program(program))
        return out.getvalue()

    return bench, run_mustard, CompileError


def run_python(source, filename):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(source, filename, "exec"), {"__name__": "__main__"})
    return out.getvalue()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Time the classics: Mustard tree-walker and VM vs CPython.")
    ap.add_argument("--mustard", default=os.path.join(CLASSICS, os.pardir, "stage7"),
                    help="the Mustard stage directory to use (default: ../../stage7)")
    ap.add_argument("--quick", action="store_true", help="1 warm-up and 3 repetitions")
    ap.add_argument("--warmup", type=int, default=None)
    ap.add_argument("--repeat", type=int, default=None)
    args = ap.parse_args(argv)
    warmup = args.warmup if args.warmup is not None else 1
    repeat = args.repeat if args.repeat is not None else (3 if args.quick else 5)
    bench, run_mustard, CompileError = load_mustard(args.mustard)

    print("Classics: Mustard (tree-walker, bytecode VM) vs CPython")
    print(f"machine: {bench.machine_info()}")
    print(f"method:  {warmup} warm-up run(s), then {repeat} timed repetitions per cell (bench.py);")
    print("         median milliseconds, IQR in parentheses; outputs checked against *.expected first")
    print()
    print(f"{'program':<19}{'tree':>16}{'vm':>16}{'python':>16}{'tree/py':>9}{'vm/py':>8}")
    failures = 0
    for name in PROBLEMS:
        mus = read(os.path.join(CLASSICS, name + ".mus"))
        py_path = os.path.join(HERE, name + ".py")
        py = read(py_path)
        expected = read(os.path.join(CLASSICS, name + ".expected"))
        runners = {
            "tree": lambda: run_mustard(mus, "tree"),
            "vm": lambda: run_mustard(mus, "vm"),
            "python": lambda: run_python(py, py_path),
        }
        cells, medians = [], {}
        for column, action in runners.items():
            try:
                output = action()
            except CompileError:
                cells.append("n/a")
                continue
            if output != expected:
                print(f"error: {name} ({column}) does not print {name}.expected", file=sys.stderr)
                failures += 1
                cells.append("WRONG")
                continue
            median, iqr = bench.summarize(bench.measure(action, warmup, repeat))
            medians[column] = median
            cells.append(f"{median * 1000:.1f} ({iqr * 1000:.1f})")
        ratios = [f"{medians[c] / medians['python']:.0f}x" if c in medians and "python" in medians else "n/a"
                  for c in ("tree", "vm")]
        print(f"{name:<19}{cells[0]:>16}{cells[1]:>16}{cells[2]:>16}{ratios[0]:>9}{ratios[1]:>8}")
    print()
    print("tree/py and vm/py: how many times longer than CPython (lower is better).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
