MUSTARD, STAGE 7: MACROS, A DOMAIN-SPECIFIC LANGUAGE, AND TESTING GENERATED CODE
===============================================================================

Stage 7 lets programs extend the language. A MACRO is a function from syntax trees to
syntax trees, run before the program runs; it can add new statements (unless!, repeat!)
without touching the parser. Expansion is HYGIENIC: names a macro declares are renamed
(gensym) so they cannot capture the caller's variables, and --no-hygiene shows what
goes wrong without that. fsm.py is an EXTERNAL domain-specific language for state
machines, built from the same lexer and parser machinery and compiled to Mustard trees.
ai_test_harness.py measures how many generated programs print what they should.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


THE NEW SYNTAX
--------------
  macro unless(cond, body) {        a statement macro (top level only); its body is a
      if not cond { body }          template, and `body` alone on a line inserts the
  }                                 block argument
  unless!(x > 3) { print "small" }  a call: name!(args); a trailing block is passed as
                                    the last argument
  macro square(e) => e * e          an expression macro
  print square!(n + 1)              -> (n + 1) * (n + 1): arguments are TREES

A statement macro expands to a block, so variables it declares stay inside it. A macro
argument is copied to every place the template uses it, so it may run more than once.


FILES
-----
  mustard.py         the command line; NEW --expand, --no-hygiene, and .fsm files
  macros.py          NEW: the expander (Expander): tree parameters, gensym hygiene,
                     positions, and the errors (undefined macro, wrong arity, ...)
  unparse.py         NEW: syntax tree -> Mustard source, with only the parentheses the
                     binding powers require (used by --expand)
  fsm.py             NEW: the .fsm state-machine language: lexed by lexer.tokenize with
                     its own table, parsed by a subclass of the Mustard Parser, checked
                     (unknown states, nondeterminism), compiled to a Mustard Program
  ai_test_harness.py NEW: runs candidate .mus files against .expected output with a
                     timeout; prints a PASS / FAIL / ERROR / TIMEOUT table
  ai_candidates/     NEW: four sample candidates, one for each verdict
  lexer.py           NEW keyword `macro` and token "!"; tokenize() takes a table and a
                     keyword set, so another language can reuse the loop
  parser.py          macro definitions and calls
  ast_nodes.py       NEW nodes MacroDef and MacroCall (gone after expansion)
  grammar.ebnf       macro_def and macro_call
  everything else    as in stage 6 (the VM subset is unchanged: no closures)
  examples/          macros.mus, hygiene.mus, turnstile.fsm, divisible_by_3.fsm,
                     broken.fsm (its errors), plus the stage-6 examples
  tests/             NEW test_macros.py, test_unparse.py, test_fsm.py,
                     test_ai_test_harness.py, and test_classics.py, which runs ../classics
                     when that folder sits next to this stage (it is skipped otherwise)


HOW TO RUN
----------
  python3 mustard.py examples/macros.mus
  python3 mustard.py --expand examples/macros.mus        the program after expansion
  python3 mustard.py examples/hygiene.mus                correct
  python3 mustard.py --no-hygiene examples/hygiene.mus   variable capture
  python3 mustard.py examples/turnstile.fsm              a state machine
  python3 mustard.py --expand examples/divisible_by_3.fsm   the Mustard it compiles to
  python3 mustard.py --vm examples/divisible_by_3.fsm    the same, on the VM
  python3 ai_test_harness.py ai_candidates --timeout 2
  python3 -m unittest discover -s tests -v

The pipeline is: lex -> parse (or compile .fsm) -> EXPAND MACROS -> type check ->
optimize (-O) -> tree-walker, or compile to bytecode and run on the VM. Exit status:
0 ok, 65 lexical, syntax, macro, fsm, type or compile error, 70 runtime error,
66 unreadable file.


HYGIENE IN ONE EXAMPLE
----------------------
  macro swap(a, b) { let tmp = a; a = b; b = tmp }
  let tmp = "first"
  let other = "second"
  swap!(tmp, other)

Without hygiene the expansion is { let tmp = tmp; tmp = other; other = tmp }: the
macro's tmp captures the caller's, and nothing is swapped. With hygiene the macro's tmp
becomes tmp_1, a name used nowhere in the program, and the swap works. Gensym protects
the caller's names; it does not stop a call site from shadowing a global the macro
itself uses (full hygiene, as in Scheme's syntax-rules, also covers that).


THE STATE-MACHINE LANGUAGE (.fsm)
---------------------------------
  machine turnstile
  states locked, unlocked
  start locked
  accept locked
  locked on coin -> unlocked        one transition per line: STATE on EVENT -> STATE
  unlocked on push -> locked        an EVENT is a name or a quoted string
  test "coin push", "push"          inputs to run

If every event is one character, test inputs are read a character at a time; otherwise
they are split into words at spaces. Two transitions for the same state and event are an
error (the machine would be nondeterministic). The generated program uses only top-level
functions, so it runs on the VM too.


WHAT CHANGED SINCE STAGE 6
--------------------------
  * New: macros (macros.py), --expand (unparse.py), --no-hygiene, the .fsm language
    (fsm.py), ai_test_harness.py.
  * Lexer: keyword `macro`, token "!"; tokenize(source, errors, table, keywords).
  * Parser and AST: MacroDef, MacroCall. Nothing after expansion changed.
  * three_ways/ stays in stage 6.
