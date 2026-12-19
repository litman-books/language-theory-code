#!/usr/bin/env python3
"""bench.py -- an honest benchmark: tree-walker versus VM versus VM with -O. (Stage 5.)

    python3 bench.py                  the full run (takes a minute or so)
    python3 bench.py --quick          smaller inputs, fewer repetitions (a smoke test)
    python3 bench.py --repeat 15 --warmup 3

What makes a benchmark honest:
  * WARM-UP runs are done first and thrown away, so one-time costs (importing modules,
    filling caches, the CPU raising its clock) are not charged to whoever runs first.
  * Each measurement is REPEATED and summarized by the MEDIAN, which one unlucky run (the
    operating system doing something else) cannot drag around the way it drags a mean.
  * The spread is reported as the INTERQUARTILE RANGE (IQR: the middle half of the runs).
    If two medians differ by less than their IQRs, do not claim a difference.
  * The MACHINE is printed, because these numbers mean nothing on another machine.
  * Every mode must print the SAME output, checked before timing. A faster wrong answer
    is not an optimization.
  * What is timed is stated: here lexing, parsing, compiling and running, in this one
    Python process, with no type check (identical work in every mode) and the garbage
    collector left on, as a user would run it.
"""

import argparse
import io
import os
import platform
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from compiler import compile_program  # noqa: E402
from interpreter import Interpreter  # noqa: E402
from optimizer import optimize_tree, thread_jumps  # noqa: E402
from parser import parse_source  # noqa: E402
from vm import VM  # noqa: E402

FIB = """
fn fib(n) {
  if n < 2 { return n }
  return fib(n - 1) + fib(n - 2)
}
print fib(SIZE)
"""

LOOP_SUM = """
fn sum_to(limit) {
  let total = 0
  let i = 0
  while i < limit {
    total = total + i
    i = i + 1
  }
  return total
}
print sum_to(SIZE)
"""

PRIMES = """
fn is_prime(n) {
  if n < 2 { return false }
  let d = 2
  while d * d <= n {
    if n % d == 0 { return false }
    d = d + 1
  }
  return true
}
fn count(limit) {
  let primes = 0
  let others = 0
  let n = 1
  while n < limit {
    n = n + 1
    if is_prime(n) { primes = primes + 1 } else { others = others + 1 }
  }
  print "primes:", primes, "others:", others
}
count(SIZE)
"""

# A loop with a constant expression in it: the case constant folding exists for.
SECONDS = """
fn seconds_in(days) {
  let total = 0
  let d = 0
  while d < days {
    total = total + 24 * 60 * 60
    d = d + 1
  }
  return total
}
print seconds_in(SIZE)
"""

#            name, source, full size, quick size
PROGRAMS = [
    ("fib", FIB, 22, 15),
    ("loop_sum", LOOP_SUM, 200000, 5000),
    ("primes", PRIMES, 20000, 1000),
    ("seconds", SECONDS, 200000, 5000),
]
MODES = ["tree", "vm", "vm -O"]


def run_mustard(source, mode):
    """Lex, parse, (optimize,) compile and run one program; return what it printed."""
    out = io.StringIO()
    program = parse_source(source)
    if mode == "vm -O":
        optimize_tree(program)
    if mode == "tree":
        Interpreter(out).run(program)
    else:
        script = compile_program(program)
        if mode == "vm -O":
            thread_jumps(script)
        VM(out).run(script)
    return out.getvalue()


def measure(action, warmup, repeat):
    """Run `action` warmup times untimed, then `repeat` times timed; return seconds per run."""
    for _ in range(warmup):
        action()
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        action()
        times.append(time.perf_counter() - start)
    return times


def summarize(times):
    """(median, interquartile range) of a list of times."""
    if len(times) < 2:
        return times[0], 0.0
    q1, _, q3 = statistics.quantiles(times, n=4, method="inclusive")
    return statistics.median(times), q3 - q1


def machine_info():
    return (f"{platform.platform()} | {platform.machine()} | "
            f"{platform.python_implementation()} {platform.python_version()} | "
            f"{os.cpu_count()} logical CPUs")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Benchmark Mustard's tree-walker against its VM.")
    ap.add_argument("--quick", action="store_true", help="small inputs, 1 warm-up, 3 repetitions")
    ap.add_argument("--warmup", type=int, default=None)
    ap.add_argument("--repeat", type=int, default=None)
    args = ap.parse_args(argv)
    warmup = args.warmup if args.warmup is not None else (1 if args.quick else 2)
    repeat = args.repeat if args.repeat is not None else (3 if args.quick else 7)

    print("Mustard benchmark: tree-walker vs bytecode VM vs VM with -O")
    print(f"machine: {machine_info()}")
    print(f"method:  {warmup} warm-up run(s), then {repeat} timed repetitions per cell;")
    print("         times are lex + parse + compile + run, in milliseconds")
    print()
    print(f"{'program':<16}{'mode':<8}{'median ms':>11}{'IQR ms':>9}{'vs tree':>9}")
    for name, template, full, quick in PROGRAMS:
        size = quick if args.quick else full
        source = template.replace("SIZE", str(size))
        outputs = {mode: run_mustard(source, mode) for mode in MODES}
        if len(set(outputs.values())) != 1:
            print(f"error: the modes disagree on {name}: {outputs}", file=sys.stderr)
            return 1
        label = f"{name}({size})"
        tree_median = None
        for mode in MODES:
            median, iqr = summarize(measure(lambda: run_mustard(source, mode), warmup, repeat))
            tree_median = tree_median or median
            print(f"{label:<16}{mode:<8}{median * 1000:>11.1f}{iqr * 1000:>9.1f}{tree_median / median:>8.2f}x")
            label = ""
    return 0


if __name__ == "__main__":
    sys.exit(main())
