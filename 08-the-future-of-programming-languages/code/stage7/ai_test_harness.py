#!/usr/bin/env python3
"""ai_test_harness.py -- measure how many generated programs are correct. (Stage 7.)

Runs a directory of generated Mustard programs, compares what each one prints with an
expected-output file, and reports a pass/fail/error table:

    python3 ai_test_harness.py candidates/
    python3 ai_test_harness.py candidates/ --expected-dir expected/ --timeout 5 --vm
    python3 ai_test_harness.py candidates/ --json results.json   (also save the results)

Standard library only. It makes no network calls.

The experiment.  Give a code-generating model nothing but Mustard's
specification, ask it for programs, save them as `*.mus` files, and write the
output each one SHOULD print in a matching `*.expected` file.  The model has
never seen Mustard source code or example programs, so every misunderstanding
it shows is a place where the specification was silent, ambiguous or wrong.
The pass rate therefore measures the clarity of the specification as much as
the skill of the model.  When a program fails, ask first whether the spec
actually said what the program got wrong.

Each program runs in its own process with a time limit.  Generated code can
loop forever, recurse until the stack runs out or crash the interpreter.  A
separate process means one bad program cannot hang or take down the harness,
and the timeout guarantees that the run finishes.

Output is compared exactly.  The only normalization is: CRLF line endings
become LF, and newlines at the very end are dropped (editors disagree about
whether a file ends with one).  Interior whitespace is never touched, because
`print a, b` printing "1  2" instead of "1 2" is a real disagreement with the
spec, and a lenient comparison would hide it.

A program that does not pass is labeled by what went wrong:
  FAIL     it ran to completion and printed the wrong thing.  The model wrote
           something Mustard accepts, but misread what some construct means.
  ERROR    it did not run to completion: Mustard rejected it before running
           (exit 65: a lexical, syntax, type or macro error), it failed while
           running (exit 70), or the interpreter itself crashed.
  TIMEOUT  it was still running when the time limit expired.
Keep the labels apart.  As a rule of thumb, static errors point at unclear
grammar, while FAILs and runtime errors point at unclear meaning; one combined
"wrong" count would hide which part of the specification needs work.  A
program with no expected file is listed as NO-EXPECTED, is never run, and is
left out of the pass rate, so it can neither raise nor lower it.

A caution: ten programs is a small sample.  One program more or less moves the
rate by ten points, so treat a pass rate on a handful of programs as an
anecdote, rerun the experiment with more programs before drawing conclusions,
and compare specifications using the same set of tasks.

The harness only starts local processes and reads and writes local files; it
makes no network calls of any kind.
"""

import argparse
import difflib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass

STATUSES = ("PASS", "FAIL", "ERROR", "TIMEOUT", "NO-EXPECTED")
EXIT_STATIC, EXIT_RUNTIME = 65, 70  # Mustard's exit statuses (see mustard.py)
NAME_WIDTH, DETAIL_WIDTH = 28, 64   # table columns; longer text is cut with "..."


@dataclass
class Result:
    """What happened to one candidate program."""

    name: str                 # file name, e.g. "fib.mus"
    status: str               # one of STATUSES
    seconds: float | None     # wall-clock time; None if it was never run
    detail: str = ""          # one line saying why it did not pass
    exit_code: int | None = None
    # Kept only for --verbose; never written to the JSON report.
    expected: str = ""
    stdout: str = ""
    stderr: str = ""


def normalize(text):
    """CRLF -> LF, then drop newlines at the very end. Nothing else changes."""
    return text.replace("\r\n", "\n").rstrip("\n")


def compare_output(expected, actual):
    """Return (ok, detail): detail describes the first difference, or is ""."""
    want, got = normalize(expected), normalize(actual)
    if want == got:
        return True, ""
    # split("\n"), not splitlines(): splitlines also breaks at \r, \f and other
    # characters, which would hide exactly the differences we want to show.
    want_lines = want.split("\n") if want else []
    got_lines = got.split("\n") if got else []
    for number, (w, g) in enumerate(zip(want_lines, got_lines), start=1):
        if w != g:
            # repr() puts quotes around each line and makes tabs and trailing spaces visible.
            return False, f"line {number}: expected {w!r} got {g!r}"
    shared = min(len(want_lines), len(got_lines))
    if len(want_lines) > len(got_lines):
        missing = len(want_lines) - shared
        first = want_lines[shared]
        return False, f"line {shared + 1}: output ended; {missing} expected line(s) missing, first {first!r}"
    extra = len(got_lines) - shared
    return False, f"line {shared + 1}: {extra} extra line(s) of output, first {got_lines[shared]!r}"


def find_candidates(directory):
    """Every *.mus file directly in `directory`, sorted by name (so runs are repeatable)."""
    names = sorted(n for n in os.listdir(directory) if n.endswith(".mus"))
    return [os.path.join(directory, n) for n in names if os.path.isfile(os.path.join(directory, n))]


def run_candidate(path, expected_text, mustard, timeout, use_vm=False):
    """Run one program in a fresh process and judge it against `expected_text`.

    `expected_text` of None means there is no expected file: the program is not run.
    """
    name = os.path.basename(path)
    if expected_text is None:
        return Result(name, "NO-EXPECTED", None, "no expected-output file; not run")
    # The child runs in the candidate's own directory, so any path the program
    # uses resolves next to it.  Because cwd changes, mustard.py needs an
    # absolute path, and the program is passed by its bare file name, which also
    # keeps error messages short: "fib.mus:3:9: syntax error: ...".
    command = [sys.executable, os.path.abspath(mustard)]
    if use_vm:
        command.append("--vm")  # only when asked: stage 2 does not have --vm
    command.append(name)
    started = time.perf_counter()  # the time includes starting the interpreter
    try:
        proc = subprocess.run(
            command,
            cwd=os.path.dirname(os.path.abspath(path)),
            stdin=subprocess.DEVNULL,  # a program that reads input must not wait on our keyboard
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            # Ask the child to write UTF-8 whatever the system's default is, so
            # non-ASCII strings compare the same on every platform.
            env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        # subprocess.run has already killed the child.  Partial output is
        # deliberately ignored: a program that never finished has no answer.
        return Result(name, "TIMEOUT", time.perf_counter() - started,
                      f"still running after {timeout:g} s; stopped", None, expected_text)
    seconds = time.perf_counter() - started
    if proc.returncode != 0:
        kind = {EXIT_STATIC: "static error", EXIT_RUNTIME: "runtime error"}.get(
            proc.returncode, f"crashed (exit {proc.returncode})")
        first = next((line for line in proc.stderr.splitlines() if line.strip()), "")
        detail = f"{kind}: {first}" if first else kind
        return Result(name, "ERROR", seconds, detail, proc.returncode, expected_text, proc.stdout, proc.stderr)
    ok, detail = compare_output(expected_text, proc.stdout)
    return Result(name, "PASS" if ok else "FAIL", seconds, detail, 0, expected_text, proc.stdout, proc.stderr)


def summarize(results):
    """Counts per status, and the pass rate over the programs that had an expected file."""
    counts = {status: 0 for status in STATUSES}
    for result in results:
        counts[result.status] += 1
    judged = len(results) - counts["NO-EXPECTED"]
    rate = round(100.0 * counts["PASS"] / judged, 1) if judged else None  # None: nothing judged
    return {"programs": len(results), "with_expected": judged, "counts": counts, "pass_rate": rate}


def clip(text, width):
    """Shorten `text` to `width` characters, marking the cut with '...'."""
    return text if len(text) <= width else text[: width - 3] + "..."


def format_table(results):
    """A fixed-width table: program, status, seconds, detail (one line per program)."""
    name_width = min(NAME_WIDTH, max([len("program")] + [len(r.name) for r in results]))
    row = f"{{:<{name_width}}}  {{:<11}}  {{:>7}}  {{}}"  # 11 = len("NO-EXPECTED")
    lines = [row.format("program", "status", "seconds", "detail"),
             row.format("-" * name_width, "-" * 11, "-" * 7, "-" * 6)]
    for r in results:
        seconds = "-" if r.seconds is None else f"{r.seconds:.2f}"
        lines.append(row.format(clip(r.name, name_width), r.status, seconds, clip(r.detail, DETAIL_WIDTH)).rstrip())
    return "\n".join(lines)


def format_totals(summary):
    counts = ", ".join(f"{n} {status}" for status, n in summary["counts"].items())
    if summary["pass_rate"] is None:
        rate = "pass rate n/a (no program had an expected file)"
    else:
        rate = f"pass rate {summary['pass_rate']:.1f}% ({summary['counts']['PASS']} of {summary['with_expected']})"
    noun = "program" if summary["programs"] == 1 else "programs"
    return f"{summary['programs']} {noun}: {counts}; {rate}"


def verbose_report(results):
    """The full evidence behind each FAIL (a diff) and each ERROR (all of stderr)."""
    parts = []
    for r in results:
        if r.status == "FAIL":
            diff = difflib.unified_diff(normalize(r.expected).split("\n"), normalize(r.stdout).split("\n"),
                                        f"{r.name} expected", f"{r.name} actual", lineterm="")
            parts.append("\n".join(diff))
        elif r.status == "ERROR":
            parts.append(f"=== {r.name} stderr (exit {r.exit_code}) ===\n{r.stderr.rstrip()}")
    return "\n\n".join(parts)


def build_arg_parser():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(prog="ai_test_harness.py",
                                 description="Run generated Mustard programs and count how many are correct.")
    ap.add_argument("candidate_dir", help="directory of generated *.mus programs")
    ap.add_argument("--expected-dir", help="where NAME.expected files live (default: the candidate directory)")
    ap.add_argument("--timeout", type=float, default=10.0, help="seconds allowed per program (default 10)")
    ap.add_argument("--mustard", default=os.path.join(here, "mustard.py"), help="path to mustard.py")
    ap.add_argument("--vm", action="store_true", help="pass --vm to mustard.py (stages with a bytecode VM)")
    ap.add_argument("--verbose", action="store_true", help="show a diff for each FAIL and stderr for each ERROR")
    ap.add_argument("--json", metavar="FILE", help="also write the results as JSON to FILE")
    return ap


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    expected_dir = args.expected_dir or args.candidate_dir
    # Usage problems return 2 (rather than raising) so a caller or a test can check them.
    problems = []
    if not os.path.isdir(args.candidate_dir):
        problems.append(f"not a directory: {args.candidate_dir}")
    if expected_dir != args.candidate_dir and not os.path.isdir(expected_dir):
        problems.append(f"--expected-dir is not a directory: {expected_dir}")
    if not os.path.isfile(args.mustard):
        problems.append(f"mustard.py not found: {args.mustard} (use --mustard PATH)")
    if args.timeout <= 0:
        problems.append("--timeout must be a positive number of seconds")
    candidates = [] if problems else find_candidates(args.candidate_dir)
    if not problems and not candidates:
        problems.append(f"no .mus files in {args.candidate_dir}")
    if problems:
        for problem in problems:
            print(f"ai_test_harness: {problem}", file=sys.stderr)
        return 2

    results = []
    for path in candidates:  # one at a time, so the timings do not compete for the CPU
        expected_path = os.path.join(expected_dir, os.path.basename(path)[:-4] + ".expected")
        expected = None
        if os.path.isfile(expected_path):
            # newline="" keeps CRLF as written; compare_output normalizes it on purpose.
            with open(expected_path, encoding="utf-8", newline="") as fh:
                expected = fh.read()
        results.append(run_candidate(path, expected, args.mustard, args.timeout, args.vm))

    summary = summarize(results)
    print(format_table(results))
    print()
    print(format_totals(summary))
    if args.verbose and any(r.status in ("FAIL", "ERROR") for r in results):
        print()
        print(verbose_report(results))
    if args.json:
        records = [{"name": r.name, "status": r.status,
                    "seconds": None if r.seconds is None else round(r.seconds, 3),
                    "detail": r.detail, "exit_code": r.exit_code} for r in results]
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"results": records, "totals": summary}, fh, indent=2)
            fh.write("\n")
    if summary["with_expected"] == 0:
        # Nothing was measured, which usually means --expected-dir was forgotten.
        # No judged program failed, so the exit status is still 0; the warning
        # and the "n/a" rate are what tell the user.
        sys.stdout.flush()  # so the warning appears after the table, not before it
        print("ai_test_harness: warning: no program had an expected file (is --expected-dir right?)", file=sys.stderr)
    return 0 if summary["counts"]["PASS"] == summary["with_expected"] else 1


if __name__ == "__main__":
    sys.exit(main())
