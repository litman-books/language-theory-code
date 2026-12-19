MUSTARD, STAGE 5: A BYTECODE COMPILER, A STACK VM, AN OPTIMIZER
==============================================================

Stage 5 adds a second way to run every program. compiler.py translates the syntax tree
into bytecode, a flat list of simple instructions, and vm.py runs that bytecode on a
stack machine. -O adds an optimizer, and bench.py measures what each step buys.
The language itself is unchanged; the tree-walker stays the default and remains the
reference that the VM is tested against (same output, same errors, same positions).

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


FILES
-----
  mustard.py        the command line; NEW --vm, --dis and -O
  bytecode.py       NEW: the instruction set (18 opcodes), Chunk, CompiledFunction, and
                    disassemble()
  compiler.py       NEW: tree -> bytecode; locals become numbered slots; jumps are
                    back-patched; functions are hoisted
  vm.py             NEW: the fetch-decode-execute loop, the value stack, call frames
  optimizer.py      NEW: constant folding and dead-branch elimination (on the tree) and
                    one peephole rule, jump threading (on the bytecode)
  bench.py          NEW: an honest benchmark (warm-up, repetitions, median, IQR, machine)
  typecheck.py      the static type checker (unchanged)
  grammar.ebnf      the grammar (unchanged: stage 5 adds no syntax)
  lexer.py, parser.py, ast_nodes.py, interpreter.py, environment.py, values.py,
  errors.py         unchanged
  examples/         programs with *.expected output; bytecode_tour.mus and folding.mus are
                    for reading with --dis
  tests/            unittest tests, including test_vm.py (every example and a set of
                    error programs, tree-walker versus VM) and test_optimizer.py


HOW TO RUN
----------
  python3 mustard.py --vm examples/factorial.mus        run on the VM
  python3 mustard.py --dis examples/bytecode_tour.mus   read the bytecode
  python3 mustard.py --dis -O examples/folding.mus      read the optimized bytecode
  python3 mustard.py -O --vm examples/folding.mus       optimize, then run on the VM
  python3 mustard.py --vm                               a REPL on the VM

  python3 bench.py --quick          a fast smoke run of the benchmark
  python3 bench.py                  the full benchmark (about a minute)

  python3 -m unittest discover -s tests -v

Exit status: 0 ok, 65 lexical, syntax, type or compile error, 70 runtime error,
66 unreadable file.


THE INSTRUCTION SET
-------------------
  CONST k  POP  GET_LOCAL i  SET_LOCAL i  GET_GLOBAL k  SET_GLOBAL k  DEFINE_GLOBAL k
  BINARY op  NEGATE  NOT  JUMP t  JUMP_IF_FALSE t  JUMP_IF_FALSE_OR_POP t
  JUMP_IF_TRUE_OR_POP t  CHECK_BOOL  CALL n  RETURN  PRINT n

Top-level lets are globals (by name); parameters and every other let are local slots.
The VM implements lexical scope only, so --dynamic-scope cannot be combined with --vm.


WHAT -O DOES
------------
  1. Constant folding: 60 * 60 * 24 becomes 86400, computed by the same function the
     interpreter uses. An expression that would fail (1 / 0) is left alone, so the error
     still happens at run time at the same line and column.
  2. Dead-branch elimination: if true { A } else { B } becomes A (still a block);
     if false { A } and while false { ... } disappear.
  3. Jump threading (a peephole rule): a jump that lands on an unconditional JUMP is
     retargeted to that jump's destination.

Measure before believing: bench.py reports whether -O helped on each program. On loops
without constant expressions it does little; the `seconds` program shows the case it
was built for.


WHAT CHANGED SINCE STAGE 4
--------------------------
  * New: bytecode.py, compiler.py, vm.py, optimizer.py, bench.py.
  * mustard.py: --vm, --dis, -O; the REPL can run on the VM (--vm).
  * values.py, interpreter.py and the parser are unchanged; the VM reuses values.py's
    operators so the two engines cannot disagree about what an operator means.
  * heap_sim.py and practical/ stay in stage 4.
