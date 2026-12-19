#!/usr/bin/env python3
"""token_mask.py -- grammar-constrained decoding, in miniature. (Chapter 3.)

A language model writes one TOKEN at a time, and its tokens are chunks of text such as
"1", "10" or "1.1", not your grammar's terminals. To make it write only strings of a
regular language, compile the language to a DFA once; then, before every step, allow
only the tokens that keep the DFA alive, and allow <eos> (stop) only in an accepting
state. That allowed set is the MASK; a real system sets every other token's score to
minus infinity before sampling.

    python3 token_mask.py                                   the binary-number example
    python3 token_mask.py "(a|b)*abb" a b ab ba bb abb      your own regex and vocabulary

It reuses regex_to_dfa.py from the Mustard kit (mustard/regex_to_dfa.py).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mustard"))
from regex_to_dfa import compile_regex  # noqa: E402

EOS = "<eos>"
PATTERN = "(0|1)+(.(0|1)+)?"                 # binary numerals such as 101 and 1.01
VOCAB = ["0", "1", "10", "11", ".", "..", "1.", ".1", "1.1", "x"]
TRIES = [["1", "0", ".", ".", "1"], ["1.", "1", EOS], ["10", "1.1", EOS], [".1", EOS]]


def advance(dfa, state, text):
    """The DFA state after reading `text`, or None if the DFA dies on the way."""
    for ch in text:
        state = dfa.transitions.get((state, ch))
        if state is None:
            return None
    return state


def mask(dfa, state, vocab):
    """The tokens a constrained decoder may choose in this DFA state."""
    allowed = [tok for tok in vocab if advance(dfa, state, tok) is not None]
    return allowed + [EOS] if state in dfa.accepting else allowed


def check(dfa, vocab, tokens):
    """Feed a token sequence through the mask; report the first token it would block."""
    state = dfa.start
    for number, tok in enumerate(tokens, 1):
        allowed = mask(dfa, state, vocab)
        if tok not in allowed:
            return f"BLOCKED at token {number} {tok!r}; allowed: {' '.join(allowed)}"
        if tok == EOS:
            return "ok: a complete string of the language"
        state = advance(dfa, state, tok)
    return "unfinished (no <eos> yet)"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    pattern, vocab, tries = (argv[0], argv[1:], []) if argv else (PATTERN, VOCAB, TRIES)
    dfa = compile_regex(pattern)
    print(f"pattern {pattern}; vocabulary: {' '.join(vocab)}")
    print("state  accepting  allowed tokens (the mask)")
    for state in range(dfa.num_states):
        flag = "yes" if state in dfa.accepting else "no"
        print(f"D{state:<5} {flag:<10} {' '.join(mask(dfa, state, vocab))}")
    for tokens in tries:
        print(f"{' + '.join(tokens):<22} {check(dfa, vocab, tokens)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
