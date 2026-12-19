MUSTARD, STAGE 1: A CALCULATOR
==============================

Mustard is the teaching language of the book. It starts here as a calculator and grows
one stage per week. Read this code, run it, change it, and then build your own language;
Mustard is the worked example, never the thing you submit.

Requirements: Python 3.11 or newer, standard library only. Nothing to install.


FILES
-----
  mustard.py        the command line: runs a file, a -c string, or a REPL
  lexer.py          the scanner, written by hand: characters -> tokens
  parser.py         the recursive-descent parser: tokens -> abstract syntax tree
  ast_nodes.py      the tree's node classes, and dump() which draws a tree
  interpreter.py    the tree-walking evaluator: tree -> value
  values.py         what values are, how they print, what the operators do
  errors.py         the error classes; every error carries a line and a column
  examples/         small programs (*.mus) and their expected output (*.expected)
  tests/            unittest tests (support.py holds shared helpers)


HOW TO RUN
----------
  python3 mustard.py examples/calculator.mus      run a program
  python3 mustard.py                              REPL; Ctrl-D quits
  python3 mustard.py -c "print 1 + 2 * 3"         run a one-line program
  python3 mustard.py --tokens examples/pipeline.mus    show the tokens, then stop
  python3 mustard.py --ast examples/pipeline.mus       show the tree, then stop
  python3 mustard.py --tokens --ast                    REPL that shows every stage

  python3 -m unittest discover -s tests -v        run the tests (from this directory)

Exit status: 0 ok, 65 lexical or syntax error, 70 runtime error, 66 unreadable file.


THE LANGUAGE SO FAR
-------------------
  print 1 + 2 * 3, (1 + 2) * 3     // 7 9
  print -7 / 2, -7 % 2, 7.0 / 2    // -4 1 3.5

  * Numbers: Int (12, arbitrary size) and Float (12.5). No leading-dot floats (.5).
  * Operators: + - * / % and unary -. * / % bind tighter than + -; all group to the left.
  * Int / Int is an Int rounded down (like Python's //); % is the matching remainder.
    A Float on either side gives ordinary division.
  * print takes zero or more comma-separated values and prints them separated by a space.
  * A statement ends at a newline or ';'. A newline after an operator or a comma, or
    inside ( ), does not end the statement.
  * Comments run from // to the end of the line.


WHAT CHANGED
------------
This is the first stage: the whole pipeline (scanner, parser, evaluator, command line)
exists in its smallest useful form. Every later stage keeps this shape and adds to it.
