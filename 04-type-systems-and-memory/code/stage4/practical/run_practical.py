#!/usr/bin/env python3
"""run_practical.py -- score a type checker against the Week 4 practical's corpus.

    python3 practical/run_practical.py                          the starter (default)
    python3 practical/run_practical.py --checker typecheck.py   the reference checker
    python3 practical/run_practical.py --checker my_checker.py  any file with the same API

The checker file must define
    check_program(program) -> list of errors (each with .line, .col, .message)
    format_type_error(err, source, filename) -> str

Scoring, per file:
  accept/NAME.mus   PASS when the checker reports no errors.
  reject/NAME.mus   The first line says `// reject line N: why`. PASS when
                      1. the checker reports at least one error (DETECTED),
                      2. one of those errors is on line N (LINE), and
                      3. format_type_error renders that error as
                         FILENAME:N:COL: type error: MESSAGE, followed by the source line
                         and a caret under column COL (FORMAT).

The exit status is 0 when every file passes, 1 otherwise.
"""

import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE_DIR = os.path.dirname(HERE)
sys.path.insert(0, STAGE_DIR)

from parser import parse_source  # noqa: E402

REJECT_HEADER = re.compile(r"^//\s*reject line (\d+):\s*(.*)$")


def load_checker(path):
    """Import a checker module from a file path."""
    spec = importlib.util.spec_from_file_location("checker_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("check_program", "format_type_error"):
        if not hasattr(module, name):
            sys.exit(f"run_practical: {path} does not define {name}()")
    return module


def format_ok(text, err, source, filename):
    """Does the rendered error have the required first line, source line and aligned caret?"""
    lines = text.splitlines()
    if not lines or lines[0] != f"{filename}:{err.line}:{err.col}: type error: {err.message}":
        return False
    source_line = source.splitlines()[err.line - 1]
    for i, line in enumerate(lines[1:-1], start=1):
        if line.endswith(source_line) and lines[i + 1].endswith("^"):
            offset = len(line) - len(source_line)
            return lines[i + 1].index("^") - offset == err.col - 1
    return False


def score_file(checker, path, expect_reject):
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    name = os.path.relpath(path, HERE)
    program = parse_source(source)  # the corpus is syntactically valid; a crash here is a corpus bug
    errors = checker.check_program(program)
    if not expect_reject:
        ok = not errors
        detail = "no errors" if ok else f"{len(errors)} unexpected error(s), first: line {errors[0].line}: {errors[0].message}"
        return {"name": name, "ok": ok, "detail": detail}
    header = REJECT_HEADER.match(source.splitlines()[0])
    if not header:
        return {"name": name, "ok": False, "detail": "corpus file lacks a '// reject line N:' header"}
    line = int(header.group(1))
    on_line = [e for e in errors if e.line == line]
    formatted = bool(on_line) and format_ok(checker.format_type_error(on_line[0], source, name), on_line[0], source, name)
    result = {"name": name, "detected": bool(errors), "line": bool(on_line), "format": formatted}
    result["ok"] = result["detected"] and result["line"] and result["format"]
    if not errors:
        result["detail"] = f"not detected (expected an error on line {line}: {header.group(2)})"
    elif not on_line:
        result["detail"] = f"error reported on line {errors[0].line}, expected line {line}"
    elif not formatted:
        result["detail"] = "detected on the right line; message format incomplete"
    else:
        result["detail"] = on_line[0].message
    return result


def corpus(folder):
    directory = os.path.join(HERE, folder)
    return [os.path.join(directory, n) for n in sorted(os.listdir(directory)) if n.endswith(".mus")]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Score a type checker against the practical's corpus.")
    ap.add_argument("--checker", default=os.path.join(HERE, "typecheck_starter.py"),
                    help="path to the checker module (default: practical/typecheck_starter.py)")
    args = ap.parse_args(argv)
    checker = load_checker(os.path.abspath(args.checker))

    results = [score_file(checker, p, False) for p in corpus("accept")]
    results += [score_file(checker, p, True) for p in corpus("reject")]
    width = max(len(r["name"]) for r in results)
    print(f"checker: {os.path.relpath(os.path.abspath(args.checker))}")
    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']:<{width}}  {r['detail']}")

    accepts = [r for r in results if "detected" not in r]
    rejects = [r for r in results if "detected" in r]
    print()
    print(f"accept: {sum(r['ok'] for r in accepts)}/{len(accepts)} accepted")
    for key in ("detected", "line", "format"):
        print(f"reject: {sum(r[key] for r in rejects)}/{len(rejects)} {key}")
    passed = sum(r["ok"] for r in results)
    print(f"TOTAL: {passed}/{len(results)} files pass")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
