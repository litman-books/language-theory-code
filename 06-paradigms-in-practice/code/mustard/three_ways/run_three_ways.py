"""run_three_ways.py -- run all six programs and check they print the same report.

    python3 run_three_ways.py          (from this directory or anywhere)

Each Mustard version runs on the tree-walker (object_style and functional use closures,
which the VM does not support yet); procedural.mus also runs on the VM. Every output is
compared with expected_output.txt. Exit status 0 means all of them matched.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MUSTARD = os.path.join(os.path.dirname(HERE), "mustard.py")
STYLES = ["procedural", "object_style", "functional"]


def runs():
    """(label, command) for every program to run."""
    for style in STYLES:
        yield f"{style}.mus", [sys.executable, MUSTARD, os.path.join(HERE, style + ".mus")]
        yield f"{style}.py", [sys.executable, os.path.join(HERE, style + ".py")]
    yield "procedural.mus --vm", [sys.executable, MUSTARD, "--vm", os.path.join(HERE, "procedural.mus")]


def main():
    with open(os.path.join(HERE, "expected_output.txt"), encoding="utf-8") as fh:
        expected = fh.read()
    failures = 0
    for label, command in runs():
        proc = subprocess.run(command, capture_output=True, text=True, timeout=60)
        ok = proc.returncode == 0 and proc.stdout == expected
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(proc.stdout + proc.stderr)
    print(f"{failures} failure(s)" if failures else "all versions print the same report")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
