MUSTARD, STAGE 4: TYPES
=======================

Stage 4 adds optional type annotations and a static type checker. Annotate as much or
as little as you like (gradual typing): unannotated names have type Any, which fits
everywhere, so every stage-3 program still checks and runs. The checker runs before the
program and reports every error it finds, with line and column. Types are then erased:
the interpreter never looks at them.

Also here for Week 4: heap_sim.py (reference counting versus mark-and-sweep on a toy
heap) and practical/, the take-home type-checker practical.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


FILES
-----
  mustard.py        the command line; NEW --check and --no-check
  typecheck.py      NEW: the static type checker (gradual: Any for unannotated code)
  grammar.ebnf      the complete grammar, now with type annotations
  lexer.py          table-driven lexer; NEW rows ":" and "->"
  parser.py         Pratt parser; NEW type_annotation() for let, params and results
  ast_nodes.py      NEW fields Let.type, Param.type, FnDecl.return_type;
                    NEW nodes TypeName and FnTypeExpr
  interpreter.py    the tree-walking evaluator (unchanged: types are erased)
  environment.py    scopes as a chain of frames (unchanged)
  values.py         values and operators (unchanged)
  errors.py         error classes (unchanged)
  heap_sim.py       NEW, standalone: reference counting and mark-and-sweep side by side
  practical/        NEW: the Week 4 practical (see below)
  examples/         programs with *.expected output; type_errors.mus and
                    several_errors.mus are broken on purpose (*.expected_error)
  tests/            unittest tests, including test_typecheck.py, test_practical.py,
                    test_heap_sim.py


HOW TO RUN
----------
  python3 mustard.py examples/typed.mus             check, then run
  python3 mustard.py --check examples/typed.mus     check only
  python3 mustard.py examples/type_errors.mus       five type errors, nothing runs
  python3 mustard.py --no-check examples/type_errors.mus   run anyway: fails at run time

  python3 heap_sim.py                               three demonstrations
  python3 heap_sim.py --script my_heap.txt          your own: new A / root A / link A B /
                                                    unlink A B / unroot A / collect

  python3 practical/run_practical.py                score the starter checker
  python3 practical/run_practical.py --checker typecheck.py    score the reference checker

  python3 -m unittest discover -s tests -v          run the tests

Exit status: 0 ok, 65 lexical, syntax or type errors (all printed), 70 runtime error,
66 unreadable file.


THE LANGUAGE SO FAR
-------------------
  fn area(width: Float, height: Float) -> Float {
    return width * height
  }
  fn apply_twice(f: fn(Int) -> Int, x: Int) -> Int { return f(f(x)) }
  let n: Int = 4
  let untyped = "this is Any"
  print area(2.5, n)

  * Types: Int, Float, Bool, Str, Nil, Any, and function types fn(T1, T2) -> R.
  * Annotations: let x: T = ..., parameters a: T, results -> T. All optional.
  * Any is consistent with every type in both directions. An Int may be used where a
    Float is expected. A fn(Float) -> Int fits where a fn(Int) -> Int is expected.
  * A function declared -> T (T other than Nil or Any) must return on every path; a
    while loop never counts as returning.
  * The checker assumes lexical scope; --dynamic-scope skips it unless --check is given.


THE PRACTICAL (practical/)
--------------------------
  typecheck_starter.py   a working skeleton with three holes marked TODO(practical):
                         (a) function calls and returns, (b) if/else and while
                         conditions, (c) a helpful error message format
  accept/*.mus           12 programs a correct checker accepts
  reject/*.mus           16 programs it must reject; line 1 of each reads
                         // reject line N: what is wrong
  run_practical.py       scores a checker: accept files must give no errors; reject
                         files must give an error on line N, rendered as
                         FILE:N:COL: type error: MESSAGE + source line + caret

The starter scores 12/28 (every accept file; no reject file, since none is formatted yet).
typecheck.py scores 28/28, which shows the practical can be completed.


WHAT CHANGED SINCE STAGE 3
--------------------------
  * Type annotations in the lexer, parser, AST and grammar.ebnf.
  * typecheck.py is new; mustard.py runs it before every program (--check, --no-check)
    and in the REPL, where it remembers earlier inputs' types.
  * New standalone heap_sim.py and the practical/ folder.
  * regex_to_dfa.py stays in stage 3 (it is a Week 3 tool, not part of the language).
