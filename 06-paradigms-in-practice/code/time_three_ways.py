"""time_three_ways.py -- time the three styles of the reorder report on a BIGGER store.

    python3 time_three_ways.py               2000 items, 2 warm-ups, 7 timed runs
    python3 time_three_ways.py --items 500 --repeat 5

The programs in mustard/three_ways/ carry a five-item DATA string. This script swaps in
a generated store of --items items (the same store for all six programs), checks that
every version prints the SAME report, and only then times them with the median and
interquartile range from Week 5's bench.py. Mustard runs on the tree-walker (two of the
three styles need closures); Python runs in this same process for comparison.
"""

import argparse
import contextlib
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "mustard")
sys.path.insert(0, KIT)

from bench import machine_info, measure, run_mustard, summarize  # noqa: E402

STYLES = ["procedural", "object_style", "functional"]


def make_store(n):
    rows = []
    for k in range(n):
        reorder_at = 10 + k % 15
        rows.append(f"item{k},{(k * 7) % 40},{reorder_at},{reorder_at + 20},{50 + (k * 37) % 2000}")
    return ";".join(rows)


def with_data(source, data, prefix):
    """Replace the program's one DATA line with the generated store."""
    return re.sub(rf'^{prefix}DATA = ".*"$', f'{prefix}DATA = "{data}"', source, count=1, flags=re.M)


def run_python(source):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(source, "<three_ways>", "exec"), {"__name__": "__three_ways__"})
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=int, default=2000)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--repeat", type=int, default=7)
    args = ap.parse_args()
    data = make_store(args.items)
    jobs = []
    for style in STYLES:
        for ext, prefix, runner in ((".mus", "let ", run_mustard), (".py", "", run_python)):
            with open(os.path.join(KIT, "three_ways", style + ext), encoding="utf-8") as fh:
                source = with_data(fh.read(), data, prefix)
            # s=source and r=runner copy the values NOW: a bare lambda would capture the
            # loop variables themselves and see only their last values (section 6.4).
            if ext == ".mus":
                jobs.append((style + ext, lambda s=source, r=runner: r(s, "tree")))
            else:
                jobs.append((style + ext, lambda s=source, r=runner: r(s)))
    reports = {name: action() for name, action in jobs}
    if len(set(reports.values())) != 1:
        print("error: the versions disagree; fix that before timing anything", file=sys.stderr)
        return 1
    first = next(iter(reports.values())).splitlines()
    print(f"store: {args.items} items; report: {first[-2]}, {first[-1]}")
    print(f"machine: {machine_info()}")
    print(f"method:  {args.warmup} warm-up run(s), then {args.repeat} timed runs; median and IQR in ms")
    print(f"{'program':<20}{'median ms':>10}{'IQR ms':>9}")
    for name, action in jobs:
        median, iqr = summarize(measure(action, args.warmup, args.repeat))
        print(f"{name:<20}{median * 1000:>10.1f}{iqr * 1000:>9.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
