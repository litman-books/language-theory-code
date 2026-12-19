#!/usr/bin/env python3
r"""regex_to_dfa.py -- from a regular expression to a DFA. (Stage 3, standalone.)

Compiles a tiny regular expression into an NFA (Thompson's construction), then into a
DFA (subset construction), prints the DFA as a transition table you can check by hand,
and runs both machines on the strings you give it:

    python3 regex_to_dfa.py "(a|b)*abb" abb aabb abab
    python3 regex_to_dfa.py --nfa "a\*b|c+" "a*b" ccc ""
    python3 regex_to_dfa.py "(a|b)*a(a|b)(a|b)"      (watch the DFA grow)

Standard library only. The pipeline: parse -> thompson -> subset_construction.

THE DIALECT (tiny, on purpose)
    c      any character except  | * + ? ( ) \  matches itself
    \c     c taken literally, even a metacharacter:  \*  \(  \\
    RS     R followed by S              R|S    R or S
    R*     zero or more R               R+     one or more R
    R?     zero or one R                (R)    grouping
Postfix operators bind tightest, then concatenation, then |: ab*|c means
(a(b*))|c. They stack: a*? means (a*)?. Every regex and every alternative
needs a character, so "", "a|", "|a" and "()" are errors; write (R)? instead.

THOMPSON'S CONSTRUCTION makes one small NFA fragment per AST node and glues
the fragments together with epsilon (ε) edges, which the machine may follow
without reading anything. Every fragment has one start state (no edges in) and
one accept state (no edges out); that invariant is what makes gluing safe, as
no fragment's loop can leak into a neighbor. With s and f the new states:

    c      s --c--> f
    RS     R.accept --ε--> S.start                    (no new states)
    R|S    s --ε--> R.start, S.start       R.accept, S.accept --ε--> f
    R*     s --ε--> R.start, f             R.accept --ε--> R.start, f
    R+     R* without  s --ε--> f                     (at least one copy)
    R?     R* without  R.accept --ε--> R.start        (at most one copy)

Each character or operator adds at most two states: the NFA grows linearly.

SUBSET CONSTRUCTION makes each DFA state stand for a SET of NFA states: all
the places the NFA could be at once. epsilon_closure(T) is T plus every state
reachable from it by ε-edges alone; move(T, c) is every state one c-edge away
from T. The DFA starts at epsilon_closure({NFA start}); from state T, reading
c leads to epsilon_closure(move(T, c)). New sets are named D0, D1, ... in
breadth-first discovery order, and a set accepts if it holds the NFA's accept
state. The empty set is a dead state, left out: no transition means "reject".

WHY THE DFA CAN BE EXPONENTIALLY LARGER
An NFA with k states has at most 2**k subsets, so the construction always
stops, but some languages really do need exponentially many. For "the n-th
symbol from the end is an a", (a|b)*a(a|b)...(a|b) with n-1 copies of (a|b),
the NFA just guesses which a it is. A DFA cannot guess, so it must remember
the last n symbols: 2**n cases, no two of which can be merged. This program
builds 6n+4 NFA states and 2**n + 1 DFA states (the +1 is a start state a
minimizer would merge); for n = 6 that is 40 and 65. One more (a|b) adds six
NFA states and doubles the 2**n part.
"""

import argparse
import sys
from collections import deque
from dataclasses import dataclass


# --- Step 1. Parsing: text -> AST ---------------------------------------------
class Node:
    """Base class of every AST node; the six subclasses below are the tree."""


@dataclass(frozen=True)
class Char(Node):
    char: str                       # one literal character


@dataclass(frozen=True)
class Concat(Node):
    left: Node
    right: Node


@dataclass(frozen=True)
class Alt(Node):
    left: Node
    right: Node


@dataclass(frozen=True)
class Star(Node):
    inner: Node


@dataclass(frozen=True)
class Plus(Node):
    inner: Node


@dataclass(frozen=True)
class Optional(Node):               # our node for R?, not typing.Optional
    inner: Node


POSTFIX = {"*": Star, "+": Plus, "?": Optional}     # operator -> node class


class RegexSyntaxError(ValueError):
    """Not in our dialect; `position` is a 0-based index into the pattern."""

    def __init__(self, message: str, position: int) -> None:
        super().__init__(f"at position {position}: {message}")
        self.message = message
        self.position = position


class _Parser:
    """Recursive descent: one method per grammar rule, loosest binding first.

        alternation := concat ('|' concat)*
        concat      := postfix postfix*
        postfix     := atom ('*' | '+' | '?')*
        atom        := CHAR | '\\' ANY-CHAR | '(' alternation ')'

    A rule called from inside another rule binds tighter than it: that is how
    a grammar encodes precedence. Binary nodes nest to the left, so abc is
    Concat(Concat(a, b), c).
    """

    def __init__(self, pattern: str) -> None:
        self.pattern = pattern
        self.pos = 0                # index of the next unread character
        self.depth = 0              # how many '(' are open right now

    def peek(self) -> str | None:
        return self.pattern[self.pos] if self.pos < len(self.pattern) else None

    def found(self) -> str:
        return "end of pattern" if self.peek() is None else repr(self.peek())

    def parse(self) -> Node:
        node = self.alternation()
        if self.peek() is not None:     # only a stray ')' can stop us early
            raise RegexSyntaxError("unmatched ')': expected end of pattern, "
                                   f"found {self.found()}", self.pos)
        return node

    def alternation(self) -> Node:
        node = self.concat()
        while self.peek() == "|":
            self.pos += 1
            node = Alt(node, self.concat())
        return node

    def concat(self) -> Node:
        if not self.at_operand():
            raise self.missing_operand()
        node = self.postfix()
        while self.at_operand():        # juxtaposition: no operator symbol
            node = Concat(node, self.postfix())
        return node

    def postfix(self) -> Node:
        node = self.atom()
        while self.peek() in POSTFIX:   # a loop: a*? becomes Optional(Star(a))
            node = POSTFIX[self.peek()](node)
            self.pos += 1
        return node

    def atom(self) -> Node:
        start, c = self.pos, self.peek()
        if c == "(":
            self.pos += 1
            self.depth += 1
            node = self.alternation()
            if self.peek() != ")":
                raise RegexSyntaxError(
                    f"expected ')' to close the '(' at position {start}, "
                    f"found {self.found()}", self.pos)
            self.pos += 1
            self.depth -= 1
            return node             # parentheses leave no node of their own
        if c == "\\":
            if start + 1 == len(self.pattern):
                raise RegexSyntaxError(
                    "trailing '\\': expected a character after it", start)
            self.pos += 2
            return Char(self.pattern[start + 1])
        self.pos += 1
        return Char(c)

    def at_operand(self) -> bool:
        """Can an atom start here? Not at '|', ')', a postfix op, or the end."""
        c = self.peek()
        return c is not None and c not in "|)" and c not in POSTFIX

    def missing_operand(self) -> RegexSyntaxError:
        """Name the specific mistake: that is what the reader has to fix."""
        c = self.peek()
        before = self.pattern[self.pos - 1] if self.pos > 0 else None
        if c in POSTFIX:
            what = f"{c!r} has nothing before it to repeat"
        elif c == ")" and self.depth == 0:
            what = "unmatched ')'"
        elif c == ")" and before == "(":
            what = "empty group '()'"
        elif "|" in (c, before) or c == ")":
            what = "empty alternative"
        else:
            what = "empty regex" if self.pos == 0 else "nothing after '('"
        return RegexSyntaxError(f"{what}: expected a character or '(', "
                                f"found {self.found()}", self.pos)


def parse(pattern: str) -> Node:
    """Parse `pattern` into an AST, or raise RegexSyntaxError."""
    return _Parser(pattern).parse()


# --- Step 2. Thompson's construction: AST -> NFA ------------------------------
EPSILON = None      # label of an ε-edge: follow it without reading anything


@dataclass
class NFA:
    """A Thompson NFA. Its states are the numbers 0 .. num_states - 1."""
    start: int
    accept: int                         # Thompson NFAs have exactly one
    edges: list[list[tuple[str | None, int]]]   # edges[q]: [(label, target)]

    @property
    def num_states(self) -> int:
        return len(self.edges)

    @property
    def alphabet(self) -> list[str]:
        """The characters on non-ε edges, sorted; no others can ever match."""
        return sorted({label for out in self.edges for label, _ in out
                       if label is not EPSILON})

    def accepts(self, text: str) -> bool:
        """Simulate the NFA directly, tracking the SET of states it may be in."""
        current = epsilon_closure(self, {self.start})
        for ch in text:
            current = epsilon_closure(self, move(self, current, ch))
            if not current:             # every possibility has died for good
                return False
        return self.accept in current


def thompson(tree: Node) -> NFA:
    """Build an NFA for `tree`, one fragment per node (see the table above)."""
    edges: list[list[tuple[str | None, int]]] = []

    def new_state() -> int:
        edges.append([])
        return len(edges) - 1           # numbered in creation order

    def edge(source: int, label: str | None, target: int) -> None:
        edges[source].append((label, target))

    def build(node: Node) -> tuple[int, int]:
        """Build the fragment for `node`; return its (start, accept) states."""
        match node:
            case Char(char):
                s, f = new_state(), new_state()
                edge(s, char, f)
            case Concat(left, right):
                s, left_accept = build(left)
                right_start, f = build(right)
                edge(left_accept, EPSILON, right_start)
            case Alt(left, right):
                s = new_state()
                left_start, left_accept = build(left)
                right_start, right_accept = build(right)
                f = new_state()
                edge(s, EPSILON, left_start)
                edge(s, EPSILON, right_start)
                edge(left_accept, EPSILON, f)
                edge(right_accept, EPSILON, f)
            case Star(inner) | Plus(inner) | Optional(inner):
                # One shape for all three: Plus drops the skip edge, Optional
                # the loop edge. Each gets its own fresh s and f, so stacking
                # (a*?) or nesting ((a*b*)*) can never tangle two loops.
                s = new_state()
                inner_start, inner_accept = build(inner)
                f = new_state()
                edge(s, EPSILON, inner_start)
                if not isinstance(node, Plus):
                    edge(s, EPSILON, f)                         # no copies
                if not isinstance(node, Optional):
                    edge(inner_accept, EPSILON, inner_start)    # another copy
                edge(inner_accept, EPSILON, f)                  # done
            case _:
                raise TypeError(f"not a regex AST node: {node!r}")
        return s, f

    start, accept = build(tree)
    return NFA(start, accept, edges)


# --- Step 3. Subset construction: NFA -> DFA ----------------------------------
def epsilon_closure(nfa: NFA, states) -> frozenset[int]:
    """`states` plus every state reachable from them by ε-edges alone."""
    closure = set(states)
    stack = list(closure)               # depth-first; any order would do
    while stack:
        q = stack.pop()
        for label, target in nfa.edges[q]:
            if label is EPSILON and target not in closure:
                closure.add(target)
                stack.append(target)
    return frozenset(closure)           # frozen, so it can be a dict key


def move(nfa: NFA, states, symbol: str) -> frozenset[int]:
    """States reachable from `states` by exactly one edge labelled `symbol`.

    No ε-edges are followed here; callers take the closure afterwards."""
    return frozenset(target for q in states for label, target in nfa.edges[q]
                     if label == symbol)


@dataclass
class DFA:
    """A DFA whose state i stands for the set of NFA states states[i]."""
    alphabet: list[str]
    states: list[frozenset[int]]        # states[i]: NFA states Di stands for
    transitions: dict[tuple[int, str], int]     # (i, symbol) -> j
    accepting: frozenset[int]
    start: int = 0

    @property
    def num_states(self) -> int:
        return len(self.states)

    def accepts(self, text: str) -> bool:
        """Run the DFA: one table lookup per character, no sets, no guessing."""
        state = self.start
        for ch in text:
            state = self.transitions.get((state, ch))
            if state is None:           # missing entry = the omitted dead state
                return False
        return state in self.accepting


def subset_construction(nfa: NFA) -> DFA:
    """Build the DFA whose states are the reachable sets of NFA states."""
    alphabet = nfa.alphabet
    start = epsilon_closure(nfa, {nfa.start})
    number = {start: 0}                 # set of NFA states -> DFA state number
    states = [start]
    transitions: dict[tuple[int, str], int] = {}
    queue = deque([start])              # first in, first out: breadth-first
    while queue:
        current = queue.popleft()
        for symbol in alphabet:         # sorted, so numbering is deterministic
            target = epsilon_closure(nfa, move(nfa, current, symbol))
            if not target:
                continue                # dead state: leave the entry out
            if target not in number:    # a set not seen before: new DFA state
                number[target] = len(states)
                states.append(target)
                queue.append(target)
            transitions[(number[current], symbol)] = number[target]
    accepting = frozenset(i for i, nfa_states in enumerate(states)
                          if nfa.accept in nfa_states)
    return DFA(alphabet, states, transitions, accepting)


def compile_regex(pattern: str) -> DFA:
    """The whole pipeline: parse, then Thompson, then subset construction."""
    return subset_construction(thompson(parse(pattern)))


# --- Printing (plain ASCII, so it survives any terminal or redirect) ----------
def _show(symbol: str) -> str:
    """A symbol for a table; a space or control character gets quotes."""
    if symbol.isprintable() and not symbol.isspace():
        return symbol
    return repr(symbol)


def format_nfa(nfa: NFA) -> str:
    """One NFA edge per line, e.g. '  2 --a--> 3'; 'eps' marks ε-edges."""
    lines = [f"NFA edges (start {nfa.start}, accept {nfa.accept}; "
             "eps = an epsilon edge):"]
    width = len(str(nfa.num_states - 1))
    for q, out in enumerate(nfa.edges):
        for label, target in out:
            shown = "eps" if label is EPSILON else _show(label)
            lines.append(f"  {q:>{width}} --{shown}--> {target}")
    return "\n".join(lines)


def format_dfa_table(dfa: DFA) -> str:
    """The DFA as a table: a header line, then one row per DFA state.

    '->' marks the start state, '*' accepting states, '-' a missing (dead)
    transition; the last column lists the NFA states each row stands for."""
    symbols = [_show(c) for c in dfa.alphabet]
    width = max(len(text) for text in symbols + [f"D{dfa.num_states - 1}"])

    def row(mark: str, name: str, cells: list[str], last: str) -> str:
        columns = "  ".join(cell.ljust(width) for cell in cells)
        return f"{mark:<4} {name.ljust(width)}  {columns}  {last}"

    lines = [row("", "", symbols, "NFA states")]
    for i, nfa_states in enumerate(dfa.states):
        mark = ("->" if i == dfa.start else "  ") + (
            " *" if i in dfa.accepting else "")
        cells = [f"D{dfa.transitions[i, c]}" if (i, c) in dfa.transitions
                 else "-" for c in dfa.alphabet]
        members = "{" + ",".join(str(q) for q in sorted(nfa_states)) + "}"
        lines.append(row(mark, f"D{i}", cells, members))
    return "\n".join(lines)


# --- Command line -------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Exit status: 0 ok, 1 NFA and DFA disagree, 2 bad regex."""
    parser = argparse.ArgumentParser(
        description="Compile a tiny regex to an NFA (Thompson's construction) "
                    "and a DFA (subset construction), then test strings.")
    parser.add_argument("pattern", help="the regex; quote it for your shell")
    parser.add_argument("strings", nargs="*",
                        help='strings to test ("" is the empty string)')
    parser.add_argument("--nfa", action="store_true",
                        help="also print the NFA's edges")
    args = parser.parse_args(argv)

    try:
        nfa = thompson(parse(args.pattern))
    except RegexSyntaxError as err:
        print(f"error: {err}", file=sys.stderr)
        print(f"  {args.pattern}", file=sys.stderr)
        print("  " + " " * err.position + "^", file=sys.stderr)   # the culprit
        return 2
    dfa = subset_construction(nfa)

    print(f"pattern: {args.pattern}")
    print(f"NFA:     {nfa.num_states} states (Thompson's construction)")
    if args.nfa:
        print(format_nfa(nfa))
    print(f"DFA:     {dfa.num_states} states (subset construction)")
    print()
    print(format_dfa_table(dfa))
    print("(-> start state, * accepting, - no transition: reject)")

    status = 0
    if args.strings:
        print()
    for text in args.strings:
        by_dfa, by_nfa = dfa.accepts(text), nfa.accepts(text)
        shown = text if text else '""'
        verdict = "ACCEPT" if by_dfa else "REJECT"
        print(f"{verdict}  {shown}")
        if by_dfa != by_nfa:        # impossible if both constructions are right
            print(f"!!! WARNING: the NFA says {by_nfa} but the DFA says "
                  f"{by_dfa} for {shown}; they must agree, so there is a bug !!!")
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
