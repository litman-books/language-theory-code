AI_CANDIDATES: A SAMPLE RUN FOR ai_test_harness.py
================================================

Four small programs of the kind a code generator writes from the specification alone,
each with the output it SHOULD print (NAME.expected). They are chosen so the harness
shows every verdict once:

  sum_to_n.mus        correct                                      PASS
  average.mus         assumes / gives a fraction; in Mustard Int / Int
                      is floor division                            FAIL
  greet.mus           uses Python's f-string syntax                ERROR (exit 65)
  halvings.mus        forgets to halve n, so the loop never ends   TIMEOUT

Run it from the stage directory:

  python3 ai_test_harness.py ai_candidates --timeout 2
  python3 ai_test_harness.py ai_candidates --timeout 2 --verbose    (diffs and errors)

The harness exits 1 here, because not every program passed.
