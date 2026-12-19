"""environment.py -- where variables live: a chain of frames.

An ENVIRONMENT maps names to values. Each block and each function call gets a new frame
whose `parent` is the frame it was created in, so the frames form a chain:

    { let x = 1            frame A: x = 1                 (parent: globals)
      { let y = 2          frame B: y = 2                 (parent: A)
        print x + y        look up x: not in B -> found in A
      }
    }

`let` always declares in the CURRENT frame. Reading or assigning a name walks the chain
outward until it finds the name. Which chain? That is the difference between the two
historical scoping rules, and it is decided by whoever creates a function call's frame
(see Interpreter.call):

  * LEXICAL (static) scope: the new frame's parent is the frame where the function was
    DEFINED. You can tell what a name means by reading the program text. ALGOL 60, Scheme
    and almost every modern language work this way.
  * DYNAMIC scope: the new frame's parent is the frame of whoever CALLED the function, so
    a name means whatever it meant to the caller. Early Lisps worked this way, and Emacs
    Lisp still does by default.
"""

from errors import MustardRuntimeError
from prelude import builtin_assignment_message


class Environment:
    def __init__(self, parent=None, allow_redefine=False, read_only=False):
        self.values = {}
        self.parent = parent
        self.allow_redefine = allow_redefine  # the REPL lets you re-declare at the top level
        self.read_only = read_only  # the builtins' scope (stage 6): names there cannot be assigned

    def define(self, name, value):
        if name in self.values and not self.allow_redefine:
            raise MustardRuntimeError(f"'{name}' is already declared in this scope")
        self.values[name] = value

    def lookup(self, name):
        env = self
        while env is not None:
            if name in env.values:
                return env.values[name]
            env = env.parent
        raise MustardRuntimeError(f"undefined variable '{name}'")

    def assign(self, name, value):
        env = self
        while env is not None:
            if name in env.values:
                if env.read_only:
                    raise MustardRuntimeError(builtin_assignment_message(name))
                env.values[name] = value
                return
            env = env.parent
        raise MustardRuntimeError(f"cannot assign to '{name}': it was never declared (use let)")
