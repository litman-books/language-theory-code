#!/usr/bin/env python3
"""tiny_bpe.py -- a toy byte-pair-encoding tokenizer, set beside Mustard's lexer.

A lexer is DESIGNED: somebody wrote down the token classes (NUMBER, IDENT, "+") and the
scanner applies them. A language-model tokenizer is LEARNED: it starts from single
characters and keeps merging the most frequent adjacent pair in a training corpus. This
toy trains on Mustard's example programs, then shows both views of one line.

    python3 tiny_bpe.py                          60 merges; tokenize "print 1 + 2 * 3"
    python3 tiny_bpe.py "show 7 divided by 2"    a line from a language it never saw
    python3 tiny_bpe.py --merges 200 "print 2000 * 7"

Many real tokenizers work on bytes, train on vastly larger corpora and learn tens of
thousands of merges or more; the mechanism is the same. Standard library only; no network.
"""

import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "mustard"))
from errors import MustardError  # noqa: E402  (Mustard's own modules, for comparison)
from lexer import tokenize  # noqa: E402

# Cut text into chunks first (letters, digits or other symbols, each with an optional
# leading space; or a run of whitespace). Merges never cross a chunk boundary.
CHUNK = re.compile(r" ?[A-Za-z_]+| ?[0-9]+| ?[^\sA-Za-z_0-9]+|\s+")


def merge_pair(word, pair):
    out, i = [], 0
    while i < len(word):
        if i + 1 < len(word) and (word[i], word[i + 1]) == pair:
            out.append(word[i] + word[i + 1])
            i += 2
        else:
            out.append(word[i])
            i += 1
    return tuple(out)


def train(text, n_merges):
    """Learn up to n_merges merges: the most frequent pair first, ties alphabetical."""
    words = collections.Counter(tuple(chunk) for chunk in CHUNK.findall(text))
    merges = []
    for _ in range(n_merges):
        pairs = collections.Counter()
        for word, freq in words.items():
            for pair in zip(word, word[1:]):
                pairs[pair] += freq
        if not pairs:
            break
        merges.append(min(pairs, key=lambda p: (-pairs[p], p)))
        words = collections.Counter({merge_pair(w, merges[-1]): f for w, f in words.items()})
    return merges


def encode(text, merges):
    pieces = []
    for chunk in CHUNK.findall(text):
        word = tuple(chunk)
        for pair in merges:  # replay the merges in the order they were learned
            word = merge_pair(word, pair)
        pieces.extend(word)
    return pieces


def show(piece):
    return piece.replace(" ", "\u2423").replace("\n", "\\n")  # make spaces visible


def main():
    ap = argparse.ArgumentParser(description="A toy BPE tokenizer beside Mustard's lexer.")
    ap.add_argument("line", nargs="?", default="print 1 + 2 * 3")
    ap.add_argument("--merges", type=int, default=60, help="how many merges to learn")
    args = ap.parse_args()
    folder = os.path.join(HERE, "mustard", "examples")
    names = sorted(n for n in os.listdir(folder) if n.endswith(".mus"))
    corpus = "".join(open(os.path.join(folder, n), encoding="utf-8").read() for n in names)
    merges = train(corpus, args.merges)
    print(f"trained {len(merges)} merges on {len(names)} files ({len(corpus)} characters)")
    print("first ten pieces learned: " + " ".join(f"[{show(a + b)}]" for a, b in merges[:10]))
    print(f"\ninput: {args.line}")
    print("BPE pieces:     " + " | ".join(show(p) for p in encode(args.line, merges)))
    try:
        toks = tokenize(args.line)
        print("Mustard tokens: " + " | ".join(
            f"{t.kind} {t.text}" if t.kind in ("NUMBER", "IDENT") else t.kind for t in toks))
    except MustardError as err:
        print(f"Mustard lexer:  {err.kind} at {err.line}:{err.col}: {err.message}")


if __name__ == "__main__":
    main()
