#!/usr/bin/env python3
"""names_vs_slots.py -- test a claim in compiler.py instead of believing it.

compiler.py says resolving local names to numbered slots at compile time is "the single
biggest reason bytecode runs faster than the tree-walker". This script runs the SAME loop
twice: once at the top level, where Mustard's VM keeps variables as globals looked up by
name (GET_GLOBAL), and once inside a function, where they are local slots (GET_LOCAL).
Both engines run both versions, with bench.py's own method (warm-up, repetitions,
median, IQR), after checking that all four runs print the same thing.

Read the result with its confound in mind: in vm.py's if/elif chain GET_LOCAL is tested
first and GET_GLOBAL / SET_GLOBAL much later, so the "names" row pays a longer dispatch
walk as well as a dictionary lookup. This script cannot tell those two costs apart.

    cd code && python3 names_vs_slots.py            (about half a minute)
    python3 names_vs_slots.py --size 20000          (a quicker, noisier run)
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mustard"))

import bench  # noqa: E402  (stage 5's benchmark harness, reused rather than retyped)

TOP_LEVEL = """
let total = 0
let i = 0
while i < SIZE {
  total = total + i
  i = i + 1
}
print total
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description="Globals by name versus locals by slot.")
    ap.add_argument("--size", type=int, default=200000)
    args = ap.parse_args(argv)
    cases = [
        ("top level (names)", TOP_LEVEL.replace("SIZE", str(args.size))),
        ("in a fn (slots)", bench.LOOP_SUM.replace("SIZE", str(args.size))),
    ]
    outputs = {bench.run_mustard(src, mode) for _, src in cases for mode in ("tree", "vm")}
    if len(outputs) != 1:
        print(f"error: the four runs disagree: {outputs}", file=sys.stderr)
        return 1
    print(f"machine: {bench.machine_info()}")
    print("method:  2 warm-up runs, 7 timed repetitions; median and IQR in ms")
    print(f"{'loop':<20}{'mode':<6}{'median':>8}{'IQR':>7}{'vs tree':>9}")
    for label, src in cases:
        tree = None
        for mode in ("tree", "vm"):
            median, iqr = bench.summarize(bench.measure(lambda: bench.run_mustard(src, mode), 2, 7))
            tree = tree or median
            print(f"{label:<20}{mode:<6}{median * 1000:>8.1f}{iqr * 1000:>7.1f}{tree / median:>8.2f}x")
            label = ""
    return 0


if __name__ == "__main__":
    sys.exit(main())
