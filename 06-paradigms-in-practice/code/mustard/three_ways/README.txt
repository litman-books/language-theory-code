THREE WAYS: ONE PROBLEM, THREE STYLES, TWO LANGUAGES
====================================================

The problem: a small store keeps, for each item, how many are on hand, the level at
which to reorder, the level to refill up to, and the unit cost in cents. Print a
reorder report: every item below its reorder level, how many to order, what that
costs, and the total.

Money is kept in whole cents (Int) and formatted only for printing, so no binary
floating-point rounding can creep into the total.

The same report is written three ways, in Mustard and in Python:

  procedural.mus / procedural.py       step-by-step: a loop, counters, a running total.
                                        Variables change as the program runs.
  object_style.mus / object_style.py   items and the inventory are OBJECTS that answer
                                        questions (needs_reorder, order_cost, ...).
                                        Python uses classes and self; Mustard builds the
                                        same objects from Records whose fields are
                                        closures over private data.
  functional.mus / functional.py       no loops and no reassignment: map, filter and
                                        reduce turn one List into the next.

  expected_output.txt                  the report all six must print, byte for byte
  run_three_ways.py                    runs all six (and procedural.mus on the VM) and
                                        compares each with expected_output.txt

HOW TO RUN
----------
  python3 run_three_ways.py                     check all of them (exit 0 = all match)
  python3 ../mustard.py functional.mus          run one Mustard version
  python3 procedural.py                         run one Python version

object_style.mus and functional.mus need closures, so they run on the tree-walker only;
procedural.mus runs on both engines (python3 ../mustard.py --vm procedural.mus).

THINGS TO NOTICE
----------------
  * The procedural version is the easiest to trace by hand and the hardest to reuse.
  * The object version puts each rule next to the data it reads (an item knows how to
    price its own order), and nothing outside an item can change its stock level.
  * The functional version is a pipeline of small pure functions; each step can be
    tested alone, and the order of the steps is the order of the reasoning.
  * Mustard's Int / Int is floor division, which Python spells //.
