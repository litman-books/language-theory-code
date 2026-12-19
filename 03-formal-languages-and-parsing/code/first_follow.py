#!/usr/bin/env python3
"""first_follow.py -- FIRST and FOLLOW sets and the LL(1) table of a small grammar. (Chapter 3.)

    python3 first_follow.py grammars/expr_ll1.txt        LL(1): no cell holds two rules
    python3 first_follow.py grammars/expr_layered.txt    left recursive: conflicts

The grammar format is the one ambiguity_hunt.py reads, plus `eps` for an empty
alternative (E' -> + T E' | eps). In the output, $ means the end of the input.

  FIRST(x)  the terminals that can begin a string derived from x, plus eps if x can
            derive the empty string.
  FOLLOW(A) the terminals that can come right after A in some sentential form, plus $
            if A can come last.

The parser for A, seeing next token t, picks the alternative whose FIRST contains t,
or an alternative that can vanish (eps in its FIRST) when t is in FOLLOW(A). The grammar
is LL(1) when that rule never offers two alternatives: every table cell holds at most
one. Exit status: 1 if there are conflicts.
"""
import sys

EPS, END = "eps", "$"


def read_grammar(path):
    """Return ({nonterminal: [alternative tuple, ...]}, start); 'eps' alone gives ()."""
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
                rules.setdefault(name, []).append(tuple(s for s in alt.split() if s != EPS))
    return rules, start


def first_of(symbols, first):
    """FIRST of a sequence: add each symbol's FIRST until one cannot vanish."""
    out = set()
    for sym in symbols:
        sym_first = first.get(sym, {sym})          # a terminal's FIRST is itself
        out |= sym_first - {EPS}
        if EPS not in sym_first:
            return out
    return out | {EPS}                             # every symbol could vanish


def first_sets(rules):
    first = {name: set() for name in rules}
    changed = True
    while changed:                                 # a fixpoint: repeat until stable
        changed = False
        for name, alts in rules.items():
            for alt in alts:
                new = first_of(alt, first) - first[name]
                if new:
                    first[name] |= new
                    changed = True
    return first


def follow_sets(rules, start, first):
    follow = {name: set() for name in rules}
    follow[start].add(END)
    changed = True
    while changed:
        changed = False
        for name, alts in rules.items():
            for alt in alts:
                for k, sym in enumerate(alt):
                    if sym not in rules:
                        continue
                    after = first_of(alt[k + 1:], first)   # what can follow sym here
                    new = (after - {EPS}) | (follow[name] if EPS in after else set())
                    if not new <= follow[sym]:
                        follow[sym] |= new
                        changed = True
    return follow


def ll1_table(rules, first, follow):
    """{(nonterminal, next token): [alternatives]}; two or more is a conflict."""
    table = {}
    for name, alts in rules.items():
        for alt in alts:
            alt_first = first_of(alt, first)
            for tok in (alt_first - {EPS}) | (follow[name] if EPS in alt_first else set()):
                table.setdefault((name, tok), []).append(alt)
    return table


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.exit("usage: python3 first_follow.py GRAMMAR_FILE")
    rules, start = read_grammar(argv[0])
    first = first_sets(rules)
    follow = follow_sets(rules, start, first)
    table = ll1_table(rules, first, follow)
    terminals = []                                 # in order of first appearance, then $
    for alts in rules.values():
        for alt in alts:
            terminals += [s for s in alt if s not in rules and s not in terminals]
    terminals.append(END)
    width = max(len(name) for name in rules)

    def show(symbols):
        return " ".join(t for t in terminals + [EPS] if t in symbols)

    for title, sets in (("FIRST", first), ("FOLLOW", follow)):
        print(title)
        for name in rules:
            print(f"  {name:<{width}}  {show(sets[name])}")
    cells = {key: " / ".join(" ".join(alt) or EPS for alt in alts) for key, alts in table.items()}
    col = max([len(c) for c in cells.values()] + [len(t) for t in terminals])
    print("LL(1) TABLE (row: the nonterminal being parsed; column: the next token)")
    print(" " * (width + 4) + "".join(t.ljust(col + 2) for t in terminals).rstrip())
    for name in rules:
        row = "".join(cells.get((name, t), ".").ljust(col + 2) for t in terminals)
        print(f"  {name:<{width}}  {row}".rstrip())
    conflicts = [(n, t) for (n, t), alts in table.items() if len(alts) > 1]
    for name, tok in sorted(conflicts):
        print(f"CONFLICT: {name} on {tok}: {cells[name, tok]}")
    print("conflicts:", len(conflicts), "-> LL(1)" if not conflicts else "-> NOT LL(1)")
    return int(bool(conflicts))


if __name__ == "__main__":
    sys.exit(main())
