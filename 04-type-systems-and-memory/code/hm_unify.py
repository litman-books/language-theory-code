#!/usr/bin/env python3
"""hm_unify.py -- Hindley-Milner type inference in miniature. (Chapter 4 demo, standalone.)

Mustard's checker trusts your annotations and calls everything else Any. Hindley-Milner
inference needs no annotations at all: give every unknown a fresh type variable, collect
the equations the program forces, and solve them by UNIFICATION. This file does that for
a tiny expression language and prints every step:

    python3 hm_unify.py

Terms are written in Mustard-like syntax in the output. `+` is Int-only here (as in
OCaml, which spells Float addition `+.`), because plain Hindley-Milner has no overloading.
`let` generalizes (the "let-polymorphism" of ML); a function parameter does not.
Standard library only.
"""

import itertools
from dataclasses import dataclass


@dataclass(frozen=True)
class TVar:
    name: str


@dataclass(frozen=True)
class Fn:
    params: tuple
    result: object


@dataclass(frozen=True)
class Scheme:  # forall vars . type
    vars: tuple
    type: object


class InferError(Exception):
    pass


class Inference:
    def __init__(self):
        self.subst, self.fresh, self.log = {}, itertools.count(), []

    def new_var(self):
        return TVar(f"t{next(self.fresh)}")

    def walk(self, t):  # follow the substitution as far as it goes
        while isinstance(t, TVar) and t in self.subst:
            t = self.subst[t]
        return t

    def resolve(self, t):  # apply the whole substitution, for printing
        t = self.walk(t)
        return Fn(tuple(map(self.resolve, t.params)), self.resolve(t.result)) if isinstance(t, Fn) else t

    def occurs(self, v, t):
        t = self.walk(t)
        return t == v or (isinstance(t, Fn) and any(self.occurs(v, p) for p in t.params + (t.result,)))

    def unify(self, a, b):
        a, b = self.walk(a), self.walk(b)
        self.log.append(f"unify {show(self.resolve(a))} ~ {show(self.resolve(b))}")
        if a == b:
            return
        if isinstance(b, TVar) and not isinstance(a, TVar):
            a, b = b, a
        if isinstance(a, TVar):
            if self.occurs(a, b):
                raise InferError(f"occurs check: {a.name} = {show(self.resolve(b))} would be an infinite type")
            self.subst[a] = b
            self.log.append(f"      {a.name} := {show(self.resolve(b))}")
        elif isinstance(a, Fn) and isinstance(b, Fn) and len(a.params) == len(b.params):
            for p, q in zip(a.params + (a.result,), b.params + (b.result,)):
                self.unify(p, q)
        else:
            raise InferError(f"cannot unify {show(self.resolve(a))} with {show(self.resolve(b))}")

    def free(self, t):
        t = self.walk(t)
        if isinstance(t, TVar):
            return {t}
        return set().union(*(self.free(p) for p in t.params + (t.result,))) if isinstance(t, Fn) else set()

    def instantiate(self, s):
        fresh = {v: self.new_var() for v in s.vars}
        def copy(t):
            t = self.walk(t)
            if isinstance(t, Fn):
                return Fn(tuple(map(copy, t.params)), copy(t.result))
            return fresh.get(t, t)
        return copy(s.type)

    def generalize(self, env, t):
        in_env = set().union(*(self.free(s.type) - set(s.vars) for s in env.values()))
        return Scheme(tuple(sorted(self.free(t) - in_env, key=lambda v: v.name)), t)

    def infer(self, env, term):
        kind = term[0]
        if kind == "int":
            return "Int"
        if kind == "bool":
            return "Bool"
        if kind == "var":
            if term[1] not in env:
                raise InferError(f"undefined variable '{term[1]}'")
            return self.instantiate(env[term[1]])
        if kind == "op":  # + and < have fixed types here
            _, op, left, right = term
            result = self.new_var()
            self.unify(OPS[op], Fn((self.infer(env, left), self.infer(env, right)), result))
            return result
        if kind == "fn":
            _, params, body = term
            tvars = [self.new_var() for _ in params]
            self.log.append("assume " + ", ".join(f"{p} : {v.name}" for p, v in zip(params, tvars)))
            inner = {**env, **{p: Scheme((), v) for p, v in zip(params, tvars)}}
            return Fn(tuple(tvars), self.infer(inner, body))
        if kind == "call":
            _, callee, args = term
            f, arg_types, result = self.infer(env, callee), [self.infer(env, a) for a in args], self.new_var()
            self.unify(f, Fn(tuple(arg_types), result))
            return result
        if kind == "if":
            _, cond, then, else_ = term
            self.unify(self.infer(env, cond), "Bool")
            t = self.infer(env, then)
            self.unify(t, self.infer(env, else_))
            return t
        if kind == "let":
            _, name, value, body = term
            scheme = self.generalize(env, self.infer(env, value))
            self.log.append(f"generalize {name} : " + show_scheme(scheme, self))
            return self.infer({**env, name: scheme}, body)
        raise ValueError(kind)


OPS = {"+": Fn(("Int", "Int"), "Int"), "<": Fn(("Int", "Int"), "Bool")}


def show(t, names=None):
    if isinstance(t, TVar):
        return names.setdefault(t, "abcdefgh"[len(names)]) if names is not None else t.name
    if isinstance(t, Fn):
        return f"fn({', '.join(show(p, names) for p in t.params)}) -> {show(t.result, names)}"
    return t


def show_scheme(s, inf):
    t = inf.resolve(s.type)
    return ("forall " + " ".join(v.name for v in s.vars) + ". " if s.vars else "") + show(t)


def show_term(term):
    kind = term[0]
    if kind in ("int", "var"):
        return str(term[1])
    if kind == "bool":
        return "true" if term[1] else "false"
    if kind == "op":
        return f"{show_term(term[2])} {term[1]} {show_term(term[3])}"
    if kind == "fn":
        return f"fn({', '.join(term[1])}) => {show_term(term[2])}"
    if kind == "call":
        return f"{show_term(term[1])}({', '.join(show_term(a) for a in term[2])})"
    if kind == "if":
        return f"if {show_term(term[1])} {{ {show_term(term[2])} }} else {{ {show_term(term[3])} }}"
    return f"let {term[1]} = {show_term(term[2])} in {show_term(term[3])}"


V = lambda name: ("var", name)  # noqa: E731
ID = ("fn", ["x"], V("x"))
USE_TWICE = ("if", ("call", V("id"), [("bool", True)]), ("call", V("id"), [("int", 1)]), ("int", 0))
EXAMPLES = [
    ("inc", ("fn", ["n"], ("op", "+", V("n"), ("int", 1)))),
    ("twice", ("fn", ["f", "x"], ("call", V("f"), [("call", V("f"), [V("x")])]))),
    ("compose", ("fn", ["f", "g", "x"], ("call", V("f"), [("call", V("g"), [V("x")])]))),
    ("self_apply", ("fn", ["x"], ("call", V("x"), [V("x")]))),
    ("let_id", ("let", "id", ID, USE_TWICE)),
    ("param_id", ("fn", ["id"], USE_TWICE)),
]


def main():
    for number, (name, term) in enumerate(EXAMPLES):
        inf = Inference()
        print(("\n" if number else "") + f"== {name}: {show_term(term)}")
        try:
            t = inf.infer({}, term)
            outcome = "type:  " + show(inf.resolve(t), {})
        except InferError as err:
            outcome = "error: " + str(err)
        for line in inf.log:
            print("  " + line)
        print("  " + outcome)


if __name__ == "__main__":
    main()
