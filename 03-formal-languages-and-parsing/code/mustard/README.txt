MUSTARD, STAGE 3: A GRAMMAR, A TABLE-DRIVEN LEXER AND A PRATT PARSER
===================================================================

The language is the same as stage 2: every stage-2 program runs unchanged and produces the
same tokens and the same tree. What changes is HOW Mustard reads programs. The lexer is now
a table of regular expressions, expressions are parsed by a Pratt parser driven by a table
of binding powers, the whole grammar is written down in grammar.ebnf, and a syntax error no
longer stops the parser: panic-mode recovery reports every error it can find in one run.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


FILES
-----
  mustard.py        the command line: runs a file, a -c string, or a REPL
  grammar.ebnf      NEW: the complete grammar of the language (EBNF), with the lexical rules
  lexer.py          REWRITTEN: table-driven; TOKEN_TABLE lists (kind, regex) pairs,
                    maximal munch picks the longest match, keywords are looked up
  parser.py         REWRITTEN expressions: a Pratt parser with INFIX / PREFIX binding-power
                    tables; statements are still recursive descent; panic-mode recovery
  ast_nodes.py      the tree's node classes, and dump() which draws a tree
  interpreter.py    the tree-walking evaluator (unchanged)
  environment.py    scopes as a chain of frames (unchanged)
  values.py         what values are, how they print, what the operators do (unchanged)
  errors.py         error classes; NEW ErrorList holds several errors from one run
  regex_to_dfa.py   NEW, standalone: Thompson's construction (regex -> NFA) and subset
                    construction (NFA -> DFA) for a tiny regex dialect, with a printable
                    transition table
  examples/         programs (*.mus) with expected output (*.expected);
                    several_errors.mus is broken on purpose (its report: *.expected_error)
  tests/            unittest tests, including test_grammar.py (grammar.ebnf agrees with
                    the lexer) and test_regex_to_dfa.py


HOW TO RUN
----------
  python3 mustard.py examples/precedence.mus
  python3 mustard.py --ast examples/precedence.mus       see what the binding powers built
  python3 mustard.py examples/several_errors.mus         five errors reported in one run
  python3 mustard.py --tokens examples/fizzbuzz.mus      same tokens as stage 2

  python3 regex_to_dfa.py "(a|b)*abb" abb aabb abab      NFA -> DFA table, then accept/reject
  python3 regex_to_dfa.py --nfa "a(b|c)*" a abcb ba      also print the NFA's transitions

  python3 -m unittest discover -s tests -v               run the tests

Exit status: 0 ok, 65 lexical or syntax errors (all of them are printed), 70 runtime
error, 66 unreadable file.


THE LANGUAGE
------------
Unchanged from stage 2; grammar.ebnf is now the precise definition. Binding powers, from
loosest to tightest: or 10, and 20, not 30 (prefix), comparisons 40 (non-associative),
+ - 50, * / % 60, unary - 70 (prefix), call 80.


WHAT CHANGED SINCE STAGE 2
--------------------------
  * lexer.py: the hand-written character loop is replaced by TOKEN_TABLE and one
    longest-match loop. Errors can be collected (tokenize(source, errors)) so lexing
    continues past a bad character. Same tokens, same positions as stage 2.
  * parser.py: the six expression methods (or_expr ... call) are replaced by one Pratt
    loop and the INFIX/PREFIX/CALL_BP tables. Statement parsing gains statements_until()
    and synchronize(), which record an error and resume at the next statement boundary.
    parse(tokens, errors) can collect errors and return a partial tree.
  * errors.py: ErrorList; format_error prints every error and a count.
  * mustard.py: front_end() collects lexical and syntax errors together and reports all.
  * New: grammar.ebnf, regex_to_dfa.py, tests/test_grammar.py, tests/test_regex_to_dfa.py.
