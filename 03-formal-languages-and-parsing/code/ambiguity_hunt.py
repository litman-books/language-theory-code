#!/usr/bin/env python3
"""ambiguity_hunt.py -- hunt for ambiguity in a small context-free grammar. (Chapter 3.)

    python3 ambiguity_hunt.py grammars/dangling_else.txt --max-len 9
    python3 ambiguity_hunt.py grammars/dangling_else.txt --show "if c then if c then x else x"

A grammar is AMBIGUOUS if some sentence has two different parse trees (equivalently,
two different leftmost derivations). The hunt lists every sentence of at most
--max-len tokens, counts its parse trees, and reports those with more than one.
--show prints the trees of one sentence and the leftmost derivation of each.

Finding an ambiguous sentence PROVES the grammar ambiguous. Finding none proves
nothing about longer sentences: whether a context-free grammar is ambiguous is
undecidable in general, so a bounded search is a hunt, not a proof.

Grammar file (shared with first_follow.py): one rule per line, `name -> a b | c`.
A symbol on the left of some rule is a nonterminal; every other symbol is a terminal.
The first rule names the start symbol; '#' starts a comment. This tool accepts no
empty alternatives ('eps') and no cycle of one-symbol rules (A -> B, B -> A):
either would allow infinitely many trees. Exit status: 1 if ambiguity was found.
"""
import argparse
import sys
from functools import lru_cache
from itertools import islice


def read_grammar(path):
    """Return ({nonterminal: [alternative tuple, ...]}, start symbol)."""
    rules, start = {}, None
    with open(path, encoding="utf-8") as fh:
        for number, raw in enumerate(fh, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, arrow, body = (part.strip() for part in line.partition("->"))
            if not arrow or not name:
                sys.exit(f"{path}:{number}: expected 'name -> symbols | symbols'")
            start = start or name
            for alt in body.split("|"):
                symbols = tuple(s for s in alt.split() if s != "eps")
                if not symbols:
                    sys.exit(f"{path}:{number}: empty alternative in {name}; rewrite it away first")
                rules.setdefault(name, []).append(symbols)
    return rules, start


def sentences(rules, start, max_len):
    """Every sentence of at most max_len terminals: a fixpoint, one set per nonterminal."""
    lang = {name: set() for name in rules}
    changed = True
    while changed:
        changed = False
        for name, alts in rules.items():
            for alt in alts:
                partial = {()}
                for sym in alt:
                    pieces = lang[sym] if sym in rules else {(sym,)}
                    partial = {p + q for p in partial for q in pieces if len(p) + len(q) <= max_len}
                if not partial <= lang[name]:
                    lang[name] |= partial
                    changed = True
    return sorted(lang[start], key=lambda s: (len(s), s))


class Trees:
    """Count and list the parse trees of one token sequence (spans are tokens[i:j])."""

    def __init__(self, rules, tokens):
        self.rules, self.tokens, self.active = rules, tuple(tokens), set()
        self.count = lru_cache(maxsize=None)(self._count)
        self.ways = lru_cache(maxsize=None)(self._ways)

    def _count(self, sym, i, j):
        if sym not in self.rules:                       # a terminal matches one token
            return int(j == i + 1 and self.tokens[i] == sym)
        if (sym, i, j) in self.active:
            sys.exit(f"a cycle of one-symbol rules through {sym}: infinitely many trees")
        self.active.add((sym, i, j))
        total = sum(self.ways(alt, 0, i, j) for alt in self.rules[sym])
        self.active.discard((sym, i, j))
        return total

    def _ways(self, alt, k, i, j):
        """How many ways alt[k:] derives tokens[i:j]; every symbol takes at least one token."""
        if k == len(alt):
            return int(i == j)
        rest = len(alt) - k - 1
        return sum(self.count(alt[k], i, m) * self.ways(alt, k + 1, m, j)
                   for m in range(i + 1, j - rest + 1))

    def trees(self, sym, i, j):
        """Yield each tree: a terminal string, or (nonterminal, children)."""
        if sym not in self.rules:
            if self.count(sym, i, j):
                yield sym
            return
        for alt in self.rules[sym]:
            for kids in self.kid_lists(alt, 0, i, j):
                yield (sym, kids)

    def kid_lists(self, alt, k, i, j):
        if k == len(alt):
            if i == j:
                yield ()
            return
        for m in range(i + 1, j - (len(alt) - k - 1) + 1):
            if self.count(alt[k], i, m) and self.ways(alt, k + 1, m, j):
                for first in self.trees(alt[k], i, m):
                    for others in self.kid_lists(alt, k + 1, m, j):
                        yield (first,) + others


def bracket(tree):
    if isinstance(tree, str):
        return tree
    return "[" + tree[0] + " " + " ".join(bracket(kid) for kid in tree[1]) + "]"


def leftmost_derivation(tree):
    """The sentential forms of the leftmost derivation that builds `tree`."""
    form, steps = [tree], []
    while True:
        steps.append(" ".join(x if isinstance(x, str) else x[0] for x in form))
        spot = next((n for n, x in enumerate(form) if not isinstance(x, str)), None)
        if spot is None:
            return steps
        form[spot:spot + 1] = list(form[spot][1])     # expand the leftmost nonterminal


def main(argv=None):
    ap = argparse.ArgumentParser(description="Hunt for ambiguity in a small context-free grammar.")
    ap.add_argument("grammar", help="a grammar file (format: see the top of this file)")
    ap.add_argument("--max-len", type=int, default=8, help="longest sentence to try, in tokens")
    ap.add_argument("--show", metavar="SENTENCE", help="print the parse trees of SENTENCE")
    args = ap.parse_args(argv)
    rules, start = read_grammar(args.grammar)
    if args.show is not None:
        tokens = args.show.split()
        forest = Trees(rules, tokens)
        total = forest.count(start, 0, len(tokens)) if tokens else 0
        print(f"{args.show}: {total} parse tree(s) from {start}")
        for number, tree in enumerate(islice(forest.trees(start, 0, len(tokens)), 4), 1):
            print(f"\ntree {number}: {bracket(tree)}")
            print("   " + "\n=> ".join(leftmost_derivation(tree)))
        return int(total > 1)
    tried = sentences(rules, start, args.max_len)
    found = [(s, Trees(rules, s).count(start, 0, len(s))) for s in tried]
    found = [(s, n) for s, n in found if n > 1]
    print(f"{args.grammar}: {len(tried)} sentences of at most {args.max_len} tokens")
    for s, n in found[:8]:
        print(f"  AMBIGUOUS ({n} trees): {' '.join(s)}")
    if found:
        print(f"{len(found)} ambiguous sentence(s): the grammar IS ambiguous")
    else:
        print("none ambiguous: evidence, not proof (longer sentences were not tried)")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
