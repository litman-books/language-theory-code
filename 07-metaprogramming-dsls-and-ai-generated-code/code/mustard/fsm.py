"""fsm.py -- a small EXTERNAL domain-specific language for state machines. (Stage 7.)

A macro (macros.py) is an INTERNAL DSL: new notation inside Mustard's own syntax. An
EXTERNAL DSL has a syntax of its own, in its own files. This one describes a
deterministic finite automaton (DFA), the machine behind every regular expression
(regex_to_dfa.py builds them from regexes):

    // turnstile.fsm
    machine turnstile
    states locked, unlocked
    start locked
    accept locked
    locked   on coin -> unlocked
    unlocked on push -> locked
    test "coin push", "push"

It is built from the same parts as Mustard itself:
  * LEXING: lexer.tokenize with a different token table (FSM_TABLE, mostly rows borrowed
    from Mustard's) and a different keyword set. The loop is the same code.
  * PARSING: FsmParser subclasses Mustard's Parser, so it inherits peek/expect/match, the
    error messages, and panic-mode recovery (several errors per run).
  * CODE GENERATION: the result is a Mustard SYNTAX TREE (a Program), not text. From
    there the usual pipeline takes over: the type checker, the tree-walker or the VM
    (the generated code uses only top-level functions, so --vm works), --ast and --expand.

The grammar (one item per line):

    fsm_file   = { line } EOF ;
    line       = "machine" IDENT | "states" IDENT { "," IDENT } | "start" IDENT
               | "accept" IDENT { "," IDENT } | "test" STRING { "," STRING }
               | IDENT "on" event "->" IDENT ;
    event      = IDENT | STRING ;

Static checks, all reported together: unknown states, a missing or repeated `machine` or
`start`, repeated states, and two transitions for the same state and event. The last one
would make the machine NONDETERMINISTIC (an NFA), which this language rejects.

How input is read: if every event is one character long, a test string is read one
character at a time ("1101"); otherwise it is split into words at spaces ("coin push").
"""

from ast_nodes import (
    Assign, Binary, Block, Bool, Call, ExprStmt, FnDecl, If, Index, Let, ListLit, Logical, Name,
    Nil, Number, Param, Print, Program, Return, String, While,
)
from errors import ErrorList, MustardError
from lexer import TOKEN_TABLE, compile_table, tokenize
from parser import Parser, TooManyErrors

FSM_KEYWORDS = {"machine", "states", "start", "accept", "test", "on"}
BORROWED = {"SPACE", "COMMENT", "NEWLINE", "STRING", "UNTERMINATED", "IDENT", "->", ","}
FSM_TABLE = compile_table([row for row in TOKEN_TABLE if row[0] in BORROWED])


class FsmError(MustardError):
    kind = "fsm error"


def fsm_tokens(source, errors=None):
    return tokenize(source, errors, table=FSM_TABLE, keywords=FSM_KEYWORDS)


def compile_fsm(source):
    """Source text of a .fsm file -> a Mustard Program. Raises every error at once."""
    errors = []
    tokens = fsm_tokens(source, errors)
    lines = FsmParser(tokens, errors).lines()
    machine = Machine(lines, errors)
    if errors:
        raise ErrorList(errors)
    return generate(machine)


# --- parsing ------------------------------------------------------------------------
class FsmParser(Parser):
    def lines(self):
        try:
            return self.statements_until("EOF")  # inherited: recovers line by line
        except TooManyErrors:
            return []

    def statement(self):
        """One line, as a tuple: (kind, first token, values...)."""
        tok = self.peek()
        if self.match("machine"):
            item = ("machine", tok, self.expect("IDENT", "the machine's name").text)
        elif self.match("states", "accept"):
            item = (tok.kind, tok, self.names("IDENT", "a state name"))
        elif self.match("start"):
            item = ("start", tok, self.expect("IDENT", "the start state").text)
        elif self.match("test"):
            item = ("test", tok, self.names("STRING", 'a test input in quotes, like "1011"'))
        elif self.check("IDENT"):
            source = self.advance().text
            self.expect("on", f"'on' after the state '{source}'")
            event = self.match("IDENT", "STRING") or self.expect("IDENT", "an event (a name or a quoted string)")
            self.expect("->", "'->' after the event")
            target = self.expect("IDENT", "the state to go to")
            item = ("transition", tok, source, event.value if event.kind == "STRING" else event.text, target)
        else:
            raise self.error("expected machine, states, start, accept, test, or a transition 'STATE on EVENT -> STATE'")
        self.end_statement()
        return item

    def names(self, kind, what):
        tokens = [self.expect(kind, what)]
        while self.match(","):
            tokens.append(self.expect(kind, what))
        return [t.value if kind == "STRING" else t.text for t in tokens]


# --- checking -------------------------------------------------------------------------
class Machine:
    """The checked description: states, start, accepting states, transitions, tests."""

    def __init__(self, lines, errors):
        self.name, self.start, self.start_tok = None, None, None
        self.states, self.accept, self.tests = [], [], []
        self.delta = {}  # (state, event) -> (target, the line's first token)
        self.errors = errors
        for item in lines:
            kind, tok = item[0], item[1]
            if kind == "machine":
                if self.name is not None:
                    self.error("the machine is already named; a file describes one machine", tok)
                self.name = item[2]
            elif kind == "states":
                for state in item[2]:
                    if state in self.states:
                        self.error(f"state '{state}' is listed twice", tok)
                    self.states.append(state)
            elif kind == "start":
                if self.start is not None:
                    self.error("a machine has exactly one start state", tok)
                self.start, self.start_tok = item[2], tok
            elif kind == "accept":
                self.accept.extend(item[2])
            elif kind == "test":
                self.tests.extend(item[2])
            else:
                self.transition(tok, item[2], item[3], item[4])
        self.check_names(lines)

    def transition(self, tok, source, event, target_tok):
        key, target = (source, event), target_tok.text
        if key in self.delta:
            old_target, old_tok = self.delta[key]
            if old_target == target:
                self.error(f"this repeats the transition on line {old_tok.line}", tok)
            else:
                self.error(f"'{source}' on {event} already goes to '{old_target}' (line {old_tok.line}); "
                           "two choices would make the machine nondeterministic", tok)
            return
        self.delta[key] = (target, target_tok)

    def check_names(self, lines):
        if self.name is None:
            self.error("missing 'machine NAME' line", None)
        if self.start is None:
            self.error("missing 'start STATE' line", None)
        elif self.start not in self.states:
            self.error(f"unknown start state '{self.start}' (declare it on the states line)", self.start_tok)
        for item in lines:
            if item[0] == "accept":
                for state in item[2]:
                    if state not in self.states:
                        self.error(f"unknown accepting state '{state}'", item[1])
            elif item[0] == "transition":
                for state in (item[2], item[4].text):
                    if state not in self.states:
                        self.error(f"unknown state '{state}' (declare it on the states line)", item[1])

    def error(self, message, tok):
        line, col = (tok.line, tok.col) if tok else (1, 1)
        self.errors.append(FsmError(message, line, col))

    def reads_characters(self):
        return all(len(event) == 1 for _, event in self.delta)


# --- code generation: build the Mustard syntax tree -------------------------------------
class Build:
    """Shorthands for making Mustard nodes, all stamped with one source position."""

    def __init__(self, line=1, col=1):
        self.at = {"line": line, "col": col}

    def name(self, n): return Name(n, **self.at)
    def str(self, s): return String(s, **self.at)
    def num(self, n): return Number(n, **self.at)
    def nil(self): return Nil(**self.at)
    def empty_list(self): return ListLit([], **self.at)
    def index(self, xs, i): return Index(xs, i, **self.at)
    def eq(self, a, b): return Binary("==", a, b, **self.at)
    def op(self, o, a, b): return Binary(o, a, b, **self.at)
    def call(self, fn, *args): return Call(self.name(fn), list(args), **self.at)
    def block(self, stmts): return Block(list(stmts), **self.at)
    def if_(self, cond, then, else_=None): return If(cond, self.block(then), else_ and self.block(else_), **self.at)
    def while_(self, cond, body): return While(cond, self.block(body), **self.at)
    def let(self, n, value): return Let(n, value, **self.at)
    def set(self, n, value): return Assign(self.name(n), value, **self.at)
    def ret(self, value): return Return(value, **self.at)
    def say(self, *values): return Print(list(values), **self.at)
    def do(self, expr): return ExprStmt(expr, **self.at)

    def fn(self, n, params, body):
        return FnDecl(n, [Param(p, **self.at) for p in params], self.block(body), **self.at)

    def join(self, *parts):
        """parts[0] + parts[1] + ... (Str concatenation)."""
        out = parts[0]
        for part in parts[1:]:
            out = self.op("+", out, part)
        return out


def generate(m):
    b = Build()
    step = []  # fn step(state, event): one `if state == ...` per state, one arm per event
    for state in m.states:
        arms = []
        for (source, event), (target, tok) in m.delta.items():
            if source == state:
                t = Build(tok.line, tok.col)
                arms.append(t.if_(t.eq(t.name("event"), t.str(event)), [t.ret(t.str(target))]))
        if arms:
            step.append(b.if_(b.eq(b.name("state"), b.str(state)), arms))
    step.append(b.ret(b.nil()))  # no transition: the machine is stuck

    accepting = Bool(False, **b.at)  # state == "a" or state == "b" or ...
    for i, state in enumerate(m.accept):
        test = b.eq(b.name("state"), b.str(state))
        accepting = test if i == 0 else Logical("or", accepting, test, **b.at)

    if m.reads_characters():  # "1011" -> ["1", "0", "1", "1"]
        events_of = [
            b.let("events", b.empty_list()),
            b.let("i", b.num(0)),
            b.while_(b.op("<", b.name("i"), b.call("len", b.name("input"))), [
                b.do(b.call("append", b.name("events"), b.index(b.name("input"), b.name("i")))),
                b.set("i", b.op("+", b.name("i"), b.num(1))),
            ]),
            b.ret(b.name("events")),
        ]
    else:  # "coin push" -> ["coin", "push"]
        events_of = [
            b.if_(b.eq(b.name("input"), b.str("")), [b.ret(b.empty_list())]),
            b.ret(b.call("split", b.name("input"), b.str(" "))),
        ]

    quoted = b.join(b.str('"'), b.name("input"), b.str('"'))
    event_i = b.index(b.name("events"), b.name("i"))
    run = [
        b.let("events", b.call("events_of", b.name("input"))),
        b.let("state", b.str(m.start)),
        b.let("i", b.num(0)),
        b.while_(b.op("<", b.name("i"), b.call("len", b.name("events"))), [
            b.let("next", b.call("step", b.name("state"), event_i)),
            b.if_(b.eq(b.name("next"), b.nil()), [
                b.say(b.join(quoted, b.str(" -> stuck in "), b.name("state"), b.str(" on "), event_i, b.str(": reject"))),
                b.ret(None),
            ]),
            b.set("state", b.name("next")),
            b.set("i", b.op("+", b.name("i"), b.num(1))),
        ]),
        b.if_(b.call("accepting", b.name("state")),
              [b.say(b.join(quoted, b.str(" -> "), b.name("state"), b.str(": accept")))],
              [b.say(b.join(quoted, b.str(" -> "), b.name("state"), b.str(": reject")))]),
    ]

    mode = "characters" if m.reads_characters() else "words"
    header = f"machine {m.name}: {len(m.states)} states, {len(m.delta)} transitions, reads {mode}"
    body = [
        b.fn("step", ["state", "event"], step),
        b.fn("accepting", ["state"], [b.ret(accepting)]),
        b.fn("events_of", ["input"], events_of),
        b.fn("run_machine", ["input"], run),
        b.say(b.str(header)),
    ]
    body.extend(b.do(b.call("run_machine", b.str(t))) for t in m.tests)
    return Program(body, line=1, col=1)
