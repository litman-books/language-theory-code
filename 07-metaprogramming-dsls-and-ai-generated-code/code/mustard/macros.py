"""macros.py -- macros: programs that rewrite the syntax tree before it runs. (Stage 7.)

A FUNCTION receives VALUES while the program runs. A MACRO receives pieces of PROGRAM
(syntax trees) before the program runs, and returns a new piece of program that takes
the place of the call. That is how a language grows new control structures without a
new release of its parser:

    macro unless(cond, body) {           // a STATEMENT macro: its body is a block
        if not cond { body }
    }
    unless!(x > 3) { print "small" }     // a trailing block is passed as the last argument

    macro square(e) => e * e             // an EXPRESSION macro, written with =>
    print square!(n + 1)                 // becomes (n + 1) * (n + 1): the argument is a
                                         // TREE, so its grouping cannot be lost

Expansion (expand_program) is one pass over the whole tree, after parsing and before
the type checker, the optimizer and both engines, none of which ever sees a macro. To
expand a call: copy the macro's template, rename its binders (hygiene, below), then put
a fresh copy of each argument tree wherever the template uses that parameter. The
result may contain more macro calls, so it is expanded again, up to MAX_DEPTH levels.
A statement macro becomes a Block, so variables it declares stay inside it.

HYGIENE. Substituting trees can CAPTURE names. With

    macro swap(a, b) { let tmp = a; a = b; b = tmp }

the call swap!(tmp, other) would expand to { let tmp = tmp; tmp = other; other = tmp }.
The user's `tmp` is captured by the macro's `tmp`, and the swap silently does nothing.
The cure is GENSYM: before substituting, every name the template DECLARES (let, fn, and
parameters of functions inside it) is renamed to a fresh name used nowhere in the
program, such as tmp_1. The user's code is inserted afterwards and is never renamed, so
it cannot collide. `mustard.py --no-hygiene` turns renaming off to show the bug.

Limits, chosen to keep this file small:
  * Macros are defined at the top level only; a template may not contain `return`.
  * Gensym protects the CALLER's names from the macro. It does not protect the
    macro's FREE names (a global function the template calls) from being shadowed by a
    local variable of the same name at the call site. Fully hygienic systems, such as
    Scheme's syntax-rules, handle that case too.
  * Renaming is by name across the whole template, so inside one macro do not use the
    same name both for something the macro declares and for an outside variable.
"""

import copy
from dataclasses import fields

from ast_nodes import Assign, Block, ExprStmt, Field, FnDecl, Index, Let, MacroCall, MacroDef, Name, Node, Param, Program
from errors import ErrorList, MustardError

MAX_DEPTH = 50  # expansions inside expansions; deeper than this means a macro calls itself


class MacroError(MustardError):
    kind = "macro error"


def expand_program(program, hygiene=True):
    """Return `program` with every macro expanded (a convenience for one-shot use)."""
    return Expander(hygiene).expand_program(program)


def walk(node):
    """Every node in a tree, parents before children."""
    yield node
    for f in fields(node):
        value = getattr(node, f.name)
        if isinstance(value, Node):
            yield from walk(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, Node):
                    yield from walk(item)


def rebuild(node, visit):
    """Replace each child of `node` by visit(child), in place; return the node."""
    for f in fields(node):
        value = getattr(node, f.name)
        if isinstance(value, Node):
            setattr(node, f.name, visit(value))
        elif isinstance(value, list):
            setattr(node, f.name, [visit(item) if isinstance(item, Node) else item for item in value])
    return node


def declared_name(node):
    """The name a node declares, or None. (Let, FnDecl and Param are the binders.)"""
    return node.name if isinstance(node, (Let, FnDecl, Param)) else None


class Expander:
    def __init__(self, hygiene=True, repl=False):
        self.hygiene = hygiene
        self.repl = repl  # the REPL may redefine a macro, and keeps its macros between inputs
        self.macros = {}  # name -> MacroDef
        self.taken = set()  # every name seen so far; a gensym must differ from all of them
        self.counter = 0

    def expand_program(self, program):
        """Collect the macro definitions, then expand every call. Raises all errors at once."""
        errors = []
        for stmt in program.body:  # definitions first, so a macro may be used above its definition
            if isinstance(stmt, MacroDef):
                if stmt.name in self.macros and not self.repl:
                    errors.append(MacroError(f"macro '{stmt.name}' is already defined", stmt.line, stmt.col))
                self.macros[stmt.name] = stmt
        self.taken.update(n.name for n in walk(program) if isinstance(n, (Name, Let, FnDecl, Param, MacroDef)))
        body = []
        for stmt in program.body:
            if isinstance(stmt, MacroDef):
                continue
            try:
                body.append(self.visit(stmt, 0))
            except MacroError as err:
                errors.append(err)
        if errors:
            raise ErrorList(errors)
        return Program(body, line=program.line, col=program.col)

    def visit(self, node, depth):
        """Expand every macro call inside `node`; return what replaces `node`."""
        if isinstance(node, ExprStmt) and isinstance(node.expr, MacroCall):
            return self.visit(self.expand(node.expr, depth, as_statement=True), depth + 1)
        if isinstance(node, MacroCall):
            return self.visit(self.expand(node, depth, as_statement=False), depth + 1)
        return rebuild(node, lambda child: self.visit(child, depth))

    def expand(self, call, depth, as_statement):
        """One expansion step: the tree that replaces `call`."""
        macro = self.macros.get(call.name)
        if macro is None:
            raise MacroError(f"undefined macro '{call.name}'", call.line, call.col)
        if depth >= MAX_DEPTH:
            raise MacroError(f"macro '{call.name}' expanded more than {MAX_DEPTH} levels deep; does it use itself?",
                             call.line, call.col)
        args = call.args + ([call.block] if call.block is not None else [])
        if len(args) != len(macro.params):
            note = " (the { block } after the call counts as the last one)" if call.block is not None else ""
            raise MacroError(f"macro '{call.name}' expects {len(macro.params)} argument(s) but got {len(args)}{note}",
                             call.line, call.col)
        if not as_statement and not macro.arrow:
            raise MacroError(f"macro '{call.name}' expands to statements, so it cannot be used inside an expression",
                             call.line, call.col)

        template = copy.deepcopy(macro.body)  # never change the definition itself
        for node in walk(template):  # errors in macro-made code point at the call
            node.line, node.col = call.line, call.col
        params = [p.name for p in macro.params]
        binders = {declared_name(n) for n in walk(template)} - {None}
        clash = sorted(binders & set(params))
        if clash:
            raise MacroError(f"macro '{call.name}' declares its own parameter '{clash[0]}'", call.line, call.col)
        if self.hygiene:
            self.rename_binders(template, binders)
        result = self.substitute(template, dict(zip(params, args)), call)
        if as_statement and macro.arrow:
            return ExprStmt(result, line=call.line, col=call.col)
        return result

    # --- hygiene -------------------------------------------------------------------
    def rename_binders(self, template, binders):
        """Give every name the template declares a fresh name (gensym), uses included."""
        renames = {}
        for node in walk(template):  # in tree order, so the numbering is predictable
            name = declared_name(node)
            if name in binders and name not in renames:
                renames[name] = self.gensym(name)
        for node in walk(template):
            if isinstance(node, (Name, Let, FnDecl, Param)) and node.name in renames:
                node.name = renames[node.name]

    def gensym(self, base):
        """A name that appears nowhere in the program: tmp_1, tmp_2, ..."""
        while True:
            self.counter += 1
            fresh = f"{base}_{self.counter}"
            if fresh not in self.taken:
                self.taken.add(fresh)
                return fresh

    # --- substitution --------------------------------------------------------------
    def substitute(self, node, bindings, call):
        """Replace each use of a parameter with a fresh copy of its argument tree."""
        if isinstance(node, Name) and node.name in bindings:
            arg = bindings[node.name]
            if isinstance(arg, Block):
                raise MacroError(f"the block given to '{call.name}' can only be used as a statement",
                                 call.line, call.col)
            return copy.deepcopy(arg)  # a copy per use: no node may sit in two places
        if isinstance(node, ExprStmt) and isinstance(node.expr, Name) and isinstance(bindings.get(node.expr.name), Block):
            return copy.deepcopy(bindings[node.expr.name])  # `body` on its own line: insert the block
        rebuild(node, lambda child: self.substitute(child, bindings, call))
        if isinstance(node, Assign) and not isinstance(node.target, (Name, Index, Field)):
            raise MacroError(f"macro '{call.name}' assigns to an argument, so that argument must be a "
                             "variable, an element xs[i] or a field r.name", node.target.line, node.target.col)
        return node
