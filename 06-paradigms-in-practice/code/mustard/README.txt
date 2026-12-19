MUSTARD, STAGE 6: FUNCTIONS AS VALUES, CLOSURES, LISTS AND RECORDS
===================================================================

Stage 6 makes functions first-class values (store them, pass them, return them, call
the result of any expression), adds anonymous functions and closures, and gives the
language its first data structures: Lists and Records. A small prelude of builtins
(len, append, map, filter, reduce, split, lower, str, int, ...) comes with them.

The VM runs a SUBSET of stage 6: everything except closures. three_ways/ solves one
problem procedurally, object-style and functionally, in Mustard and in Python.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


THE NEW SYNTAX
--------------
  let xs = [1, 2, 3]                 a List literal; xs[0] reads, xs[0] = 9 writes
  let p = { name: "Ada", age: 36 }   a Record literal; p.name reads, p.age = 37 writes
  p["age"]                           a Record field by a Str key (any text, not just names)
  fn(x) => x * 2                     an anonymous function with one expression
  fn(x: Int) -> Int { return x }     an anonymous function with a body (types optional)
  f(1)(2)   fs[0](5)   obj.method()  any expression can be called
  fn outer() { fn inner() { } }      functions may now be declared inside functions

A "{" that starts a STATEMENT is still a block; a "{" where an EXPRESSION is expected is
a Record. Lists and Records are references: `let b = a` makes two names for one List.


FILES
-----
  mustard.py        the command line (unchanged flags; the REPL says stage 6)
  prelude.py        NEW: the builtin functions; each takes the engine's `call` so that
                    map, filter and reduce can call Mustard functions back
  lexer.py          NEW rows: [ ] . =>
  parser.py         postfix operators (call, index, field) at one binding power; List and
                    Record literals; anonymous functions; nested fn declarations; xs[i] = v
                    and r.f = v as assignment targets
  ast_nodes.py      NEW nodes: Lambda, ListLit, RecordLit, FieldInit, Index, Field; a Call's
                    callee may be any expression
  values.py         Builtin; show() for Lists and Records; structural equality; index_get,
                    index_set, field_get, field_set (shared by both engines)
  interpreter.py    closures (a Function keeps the environment it was made in), builtins in
                    an outermost scope, the new expressions
  typecheck.py      types List and Record; function types for lambdas and nested functions;
                    BUILTIN_TYPES, the type of every builtin
  bytecode.py       NEW opcodes BUILD_LIST, BUILD_RECORD, GET_INDEX, SET_INDEX, GET_FIELD,
                    SET_FIELD (24 in all)
  compiler.py       compiles lists, records and builtins; refuses closures (see below)
  vm.py             builtins; call_value() lets a builtin call back into the VM (re-entrant)
  optimizer.py, environment.py, errors.py, bench.py   unchanged in purpose
  grammar.ebnf      the grammar, with postfix, list_lit, record_lit and lambda
  examples/         closures_in_a_loop, closures, anonymous, higher_order, lists_records,
                    text, plus the earlier examples (except stage 5's bytecode_tour.mus and
                    folding.mus, which were written for --dis); each with its .expected output
  three_ways/       one problem, three styles, two languages (see three_ways/README.txt)
  tests/            unittest tests; NEW test_functions.py (closures), test_data.py (Lists,
                    Records, builtins on both engines), test_three_ways.py


HOW TO RUN
----------
  python3 mustard.py examples/closures_in_a_loop.mus
  python3 mustard.py examples/higher_order.mus          (also with --vm)
  python3 mustard.py --vm examples/closures.mus         shows the not-supported error
  python3 three_ways/run_three_ways.py
  python3 -m unittest discover -s tests -v

Exit status: 0 ok, 65 lexical, syntax, type or compile error, 70 runtime error,
66 unreadable file.


CLOSURES IN A LOOP
------------------
examples/closures_in_a_loop.mus (and ClosuresInALoopTests in tests/test_functions.py)
makes three closures in a while loop two ways. Closures that capture the loop variable i,
declared once outside the loop, all print 3: there is ONE variable, and the loop left it
at 3. Closures that capture `let j = i`, declared inside the loop body, print 0 1 2:
every run of a block makes a fresh environment, so each iteration has its own j. A
closure keeps variables, not values: after `i = 100` the first kind prints 100.


BUILTINS
--------
  len(x)  append(xs, v)  str(v)  int(v)  split(s, sep)  join(xs, sep)  lower(s)
  range(a, b)  map(xs, f)  filter(xs, f)  reduce(xs, f, start)  keys(r)  has(r, k)
  get(r, k, default)
They live in a read-only scope outside the globals: `let len = 3` is allowed (it shadows
len), but `len = 3` is an error.
Indexes start at 0; negative indexes are errors. Records keep their fields in the order
they were added.


THE VM SUBSET
-------------
The VM runs everything in stage 6 EXCEPT closures:
  * anonymous functions:  fn(x) => ...  and  fn(x) { ... }
  * fn declarations inside another function or inside a block
Both are compile errors under --vm, naming the feature, for example
  compile error: not supported by the VM yet: anonymous functions (closures); run it
  without --vm
Top-level functions ARE values on the VM: they can be stored in Lists and Records and
passed to map, filter and reduce. A closure needs its captured variables to outlive the
call that made them, which needs a new kind of runtime object (an "upvalue"); that is
left as an exercise. Adding it means removing those examples from VM_UNSUPPORTED in
tests/test_vm.py and replacing the VMSubsetTests that expect the refusal.


WHAT CHANGED SINCE STAGE 5
--------------------------
  * Syntax: [ ] lists, { name: value } records, indexing, .field, anonymous functions,
    calls on any expression, nested fn declarations, xs[i] = v and r.f = v.
  * New: prelude.py; the builtins sit in an outermost scope in both engines.
  * The checker knows List, Record, lambda types and the builtins' types.
  * The bytecode grows six opcodes; the VM can be re-entered by builtins, and calls made
    through a builtin count toward the stack-overflow limit, as in the tree-walker.
  * Tests changed because the language changed: `1.` now lexes as a number and a dot,
    `f(1)(2)` is now legal, and nested functions are allowed.
