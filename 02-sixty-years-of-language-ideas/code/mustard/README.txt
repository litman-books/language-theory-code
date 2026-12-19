MUSTARD, STAGE 2: VARIABLES, SCOPE, CONTROL FLOW AND FUNCTIONS
==============================================================

Stage 2 turns the calculator into a small programming language: variables, blocks with
lexical scope, Booleans, comparison, and/or/not, strings, if/else, while, and named
recursive functions. A --dynamic-scope switch lets you run the same program under the
older dynamic scoping rule and see the difference.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


FILES
-----
  mustard.py        the command line: runs a file, a -c string, or a REPL
  lexer.py          the scanner, written by hand: characters -> tokens
  parser.py         the recursive-descent parser: tokens -> abstract syntax tree
  ast_nodes.py      the tree's node classes, and dump() which draws a tree
  interpreter.py    the tree-walking evaluator: tree -> value
  environment.py    NEW: scopes as a chain of frames (lexical vs dynamic lookup)
  values.py         what values are, how they print, what the operators do
  errors.py         the error classes; every error carries a line and a column
  examples/         programs (*.mus) and their expected output (*.expected)
                    scope_demo.mus is the lexical-versus-dynamic demonstration
  tests/            unittest tests (support.py holds shared helpers)


HOW TO RUN
----------
  python3 mustard.py examples/factorial.mus
  python3 mustard.py examples/scope_demo.mus                    lexical scope
  python3 mustard.py --dynamic-scope examples/scope_demo.mus    dynamic scope
  python3 mustard.py --ast examples/fizzbuzz.mus                see the tree
  python3 mustard.py                                            REPL; Ctrl-D quits

  python3 -m unittest discover -s tests -v        run the tests (from this directory)

Exit status: 0 ok, 65 lexical or syntax error, 70 runtime error, 66 unreadable file.


THE LANGUAGE SO FAR
-------------------
  fn fact(n) {
    if n <= 1 { return 1 }
    return n * fact(n - 1)
  }
  let i = 1
  while i <= 5 {
    print i, fact(i)
    i = i + 1
  }

  * let x = value declares a variable in the current scope (a value is required).
    x = value changes an existing variable; assigning an undeclared name is an error.
    Re-declaring a name in the same scope is an error (the REPL allows it at top level).
  * Blocks { ... } are scopes. if/else if/else and while take a Bool condition with no
    parentheses needed, and their bodies always use braces (so there is no dangling else).
  * Values: Int, Float, Bool (true, false), Str ("..." with \n \t \" \\), nil, functions.
  * Operators, loosest to tightest: or; and; not; == != < <= > >= (they do not chain);
    + -; * / %; unary -. and/or short-circuit. Conditions must be Bools: no truthiness.
  * + joins two strings; joining a string and a number is an error (print "n =", n works).
  * fn name(a, b) { ... } declares a function at the top level. return value leaves it;
    falling off the end returns nil. Function declarations are hoisted: every fn in a
    block is bound before the block runs, so functions may call each other in any order.
  * Recursion deeper than 1000 calls is reported as "stack overflow".


WHAT CHANGED SINCE STAGE 1
--------------------------
  * lexer.py: strings with escapes; == != < <= > >= = { }; keywords let fn return if else
    while true false nil and or not. Newlines are kept inside { } but dropped inside ( ).
  * parser.py: statements (let, assignment, blocks, if/else, while, fn, return) and the
    expression layers or / and / not / comparison above stage 1's arithmetic.
  * ast_nodes.py: String, Bool, Nil, Name, Logical, Call, Let, Assign, Block, If, While,
    Param, FnDecl, Return.
  * environment.py is new. interpreter.py threads an Environment through every method,
    hoists functions, and returns a Returned marker instead of raising for `return`.
  * values.py: Bool, Str, Nil and Function values; comparison, equality and strictness.
  * mustard.py: --dynamic-scope; the REPL continues an input while a { is open.
  * Every stage-1 program still runs unchanged.
