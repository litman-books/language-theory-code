CLASSICS: TEN CLASSIC PROBLEMS IN MUSTARD (RUN WITH STAGE 7)
===========================================================

Each NAME.mus is a classic problem written in Mustard; NAME.expected is exactly what it
prints. compare/NAME.py is the same problem in Python, written as a Python programmer
would (so it may use for loops, slicing, deque or sorted), and it prints the same text
byte for byte.

  sieve.mus              Sieve of Eratosthenes: the 2262 primes below 20000
  hanoi.mus              Towers of Hanoi: the moves for 3 disks, the count for 14
  nqueens.mus            N-Queens by backtracking: all 4 solutions for n = 6, count for 7
  binary_search.mus      binary search in a sorted list of 1000, with step counts
  gcd_lcm.mus            Euclid's gcd, lcm, and lcm(1..20)
  merge_sort.mus         merge sort of 400 pseudo-random numbers
  balanced_brackets.mus  bracket matching with a stack
  bfs_shortest_path.mus  breadth-first search for the shortest path through a maze
  word_frequency.mus     word counts in a Record, top five by repeated selection
  fib_memo.mus           Fibonacci, plain recursion versus memoization (call counts)

None of them uses anonymous functions or nested functions, so all ten run on the VM too.
Where Mustard lacks something Python has (pop, sort, for), the program shows the usual
way around it, with a comment.

HOW TO RUN
----------
  python3 ../stage7/mustard.py sieve.mus            one problem, tree-walker
  python3 ../stage7/mustard.py --vm sieve.mus       the same on the VM
  python3 compare/sieve.py                          the Python twin

  python3 compare/run_compare.py                    time all ten: tree, VM, CPython
  python3 compare/run_compare.py --quick            fewer repetitions
  python3 compare/run_compare.py --mustard PATH     use another stage directory

run_compare.py uses bench.py's method (warm-up runs, repetitions, median and IQR,
machine information) by importing it from the stage directory, and it refuses to time
anything until every column prints the expected output. The stage-7 test suite
(tests/test_classics.py) also runs every classic on both engines and every Python twin.

Read the ratios as overhead, not as a verdict on the algorithms: CPython runs compiled
bytecode in C, while Mustard runs as a Python program interpreting another language.
