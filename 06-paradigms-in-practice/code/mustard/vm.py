"""vm.py -- the stack virtual machine that runs Mustard bytecode. (Stages 5-6.)

The VM is one loop: fetch the instruction at `ip`, advance `ip`, and do what the opcode
says to a stack of values. There is no recursion over a tree, no dictionary lookup to
find a local variable, and no Python call per node, which is why it beats the
tree-walker on the same program (bench.py measures by how much).

State:
  * `stack`   the value stack, shared by every active call.
  * `frames`  the CALL STACK: one Frame per active Mustard call that is waiting for a
              callee to return. A frame remembers its function, its own instruction
              pointer, and its local-variable slots.
  * `globals` the top-level variables, by name.

A CALL pops the arguments into the new frame's first slots, saves the caller's ip in the
caller's frame, and switches to the callee. RETURN pops the result, switches back to the
saved frame, and pushes the result for the caller. Errors are reported at the line and
column the compiler recorded for the failing instruction (Chunk.positions).

Builtins (stage 6) are called directly. A higher-order builtin such as map calls Mustard
functions back through `call_value`, which runs a nested execute() loop for the callee;
execute() returns when that callee returns, so the VM is RE-ENTRANT. While a builtin runs,
its caller's frame sits on `frames` like any other waiting caller, so the call depth (and
the stack-overflow limit) counts calls made through map, filter and reduce too.

Semantics are borrowed, not re-implemented: arithmetic, comparison and the Bool checks
call the same functions in values.py that the tree-walker calls, so the two cannot
disagree. The test suite runs every example both ways and compares the output.
"""

import sys

from bytecode import (
    BINARY, BINARY_OPS, BUILD_LIST, BUILD_RECORD, CALL, CHECK_BOOL, CONST, DEFINE_GLOBAL,
    GET_FIELD, GET_GLOBAL, GET_INDEX, GET_LOCAL, JUMP, JUMP_IF_FALSE, JUMP_IF_FALSE_OR_POP,
    JUMP_IF_TRUE_OR_POP, NEGATE, NOT, POP, PRINT, RETURN, SET_FIELD, SET_GLOBAL, SET_INDEX,
    SET_LOCAL, CompiledFunction,
)
from errors import MustardError, MustardRuntimeError
from interpreter import MAX_CALL_DEPTH
from prelude import BUILTINS, builtin_assignment_message
from values import (
    BINARY_OPERATORS, Builtin, check_bool, field_get, field_set, index_get, index_set, show,
    type_name, unary_op,
)

BINARY_FUNCTIONS = [BINARY_OPERATORS[op] for op in BINARY_OPS]  # BINARY's argument indexes this


class Frame:
    __slots__ = ("function", "ip", "locals")

    def __init__(self, function, local_values):
        self.function = function
        self.ip = 0
        self.locals = local_values


class VM:
    def __init__(self, out=None, repl=False):
        self.out = out or sys.stdout
        # Plain CALLs never recurse in Python, but callbacks from builtins do (about four
        # Python frames per Mustard call), so make room for MAX_CALL_DEPTH of them.
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20 * MAX_CALL_DEPTH + 1000))
        self.globals = {}
        self.allow_redefine = repl  # the REPL may re-declare a global
        self.stack = []
        self.frames = []

    def run(self, script):
        """Run a compiled <script>; return the value it returns (nil unless the REPL asked)."""
        self.stack.clear()
        self.frames.clear()
        return self.execute(Frame(script, [None] * script.num_locals))

    def call_value(self, fn, args):
        """Call a Mustard function from Python (a builtin calling back). Returns its result."""
        if type(fn) is Builtin:
            if len(args) != fn.arity:
                raise MustardRuntimeError(f"{fn.name} expects {fn.arity} argument(s) but got {len(args)}")
            return fn.impl(self.call_value, *args)
        if type(fn) is not CompiledFunction:
            raise MustardRuntimeError(f"cannot call a value of type {type_name(fn)}")
        if len(args) != fn.arity:
            raise MustardRuntimeError(f"{fn.name} expects {fn.arity} argument(s) but got {len(args)}")
        # The builtin's caller is already on self.frames, so this call's depth is
        # len(self.frames) (a CALL instruction checks len(frames) + 1 for the same reason).
        if len(self.frames) > MAX_CALL_DEPTH:
            raise MustardRuntimeError(f"stack overflow: more than {MAX_CALL_DEPTH} nested calls")
        return self.execute(Frame(fn, list(args) + [None] * (fn.num_locals - fn.arity)))

    def execute(self, frame):
        """The fetch-decode-execute loop. Runs until `frame` returns; returns its value."""
        base = len(self.frames)  # frames below this one belong to whoever called execute()
        stack, frames, globals_ = self.stack, self.frames, self.globals
        push, pop = stack.append, stack.pop
        function = frame.function
        code, constants, locals_ = function.chunk.code, function.chunk.constants, frame.locals
        ip = 0
        try:
            while True:
                op, arg = code[ip]
                ip += 1
                # The most frequent instructions are tested first.
                if op == GET_LOCAL:
                    push(locals_[arg])
                elif op == CONST:
                    push(constants[arg])
                elif op == BINARY:
                    right = pop()
                    stack[-1] = BINARY_FUNCTIONS[arg](stack[-1], right)
                elif op == SET_LOCAL:
                    locals_[arg] = pop()
                elif op == JUMP_IF_FALSE:
                    condition = pop()
                    if condition is False:
                        ip = arg
                    elif condition is not True:
                        check_bool(condition, function.chunk.context[ip - 1])  # raises
                elif op == JUMP:
                    ip = arg
                elif op == GET_GLOBAL:
                    name = constants[arg]
                    if name in globals_:
                        push(globals_[name])
                    elif name in BUILTINS:  # the builtins' scope sits outside the globals
                        push(BUILTINS[name])
                    else:
                        raise MustardRuntimeError(f"undefined variable '{name}'")
                elif op == CALL:
                    callee = stack[-1 - arg]
                    if type(callee) is Builtin:
                        if arg != callee.arity:
                            raise MustardRuntimeError(f"{callee.name} expects {callee.arity} argument(s) but got {arg}")
                        args = stack[len(stack) - arg:]
                        del stack[len(stack) - arg - 1:]
                        frame.ip = ip
                        frames.append(frame)  # the caller waits on the call stack while the builtin runs
                        try:
                            result = callee.impl(self.call_value, *args)
                        finally:
                            frames.pop()
                        push(result)
                        continue
                    if type(callee) is not CompiledFunction:
                        raise MustardRuntimeError(f"cannot call a value of type {type_name(callee)}")
                    if arg != callee.arity:
                        raise MustardRuntimeError(f"{callee.name} expects {callee.arity} argument(s) but got {arg}")
                    if len(frames) >= MAX_CALL_DEPTH:
                        raise MustardRuntimeError(f"stack overflow: more than {MAX_CALL_DEPTH} nested calls")
                    new_locals = stack[len(stack) - arg:]  # the arguments become the first slots
                    new_locals.extend([None] * (callee.num_locals - arg))
                    del stack[len(stack) - arg - 1:]  # remove the arguments and the callee
                    frame.ip = ip  # remember where the caller resumes
                    frames.append(frame)
                    frame = Frame(callee, new_locals)
                    function, code, constants, locals_ = callee, callee.chunk.code, callee.chunk.constants, new_locals
                    ip = 0
                elif op == RETURN:
                    result = pop()
                    if len(frames) == base:
                        return result
                    frame = frames.pop()  # back to the caller, exactly where it left off
                    function, locals_, ip = frame.function, frame.locals, frame.ip
                    code, constants = function.chunk.code, function.chunk.constants
                    push(result)
                elif op == POP:
                    pop()
                elif op == JUMP_IF_FALSE_OR_POP:
                    if stack[-1] is False:
                        ip = arg
                    elif check_bool(stack[-1], function.chunk.context[ip - 1]):
                        pop()
                elif op == JUMP_IF_TRUE_OR_POP:
                    if stack[-1] is True:
                        ip = arg
                    elif not check_bool(stack[-1], function.chunk.context[ip - 1]):
                        pop()
                elif op == CHECK_BOOL:
                    check_bool(stack[-1], function.chunk.context[ip - 1])
                elif op == NEGATE:
                    stack[-1] = unary_op("-", stack[-1])
                elif op == NOT:
                    stack[-1] = unary_op("not", stack[-1])
                elif op == SET_GLOBAL:
                    name = constants[arg]
                    if name not in globals_:
                        if name in BUILTINS:
                            raise MustardRuntimeError(builtin_assignment_message(name))
                        raise MustardRuntimeError(f"cannot assign to '{name}': it was never declared (use let)")
                    globals_[name] = pop()
                elif op == DEFINE_GLOBAL:
                    name = constants[arg]
                    if name in globals_ and not self.allow_redefine:
                        raise MustardRuntimeError(f"'{name}' is already declared in this scope")
                    globals_[name] = pop()
                elif op == GET_INDEX:
                    index = pop()
                    stack[-1] = index_get(stack[-1], index)
                elif op == GET_FIELD:
                    stack[-1] = field_get(stack[-1], constants[arg])
                elif op == BUILD_LIST:
                    items = stack[len(stack) - arg:]
                    del stack[len(stack) - arg:]
                    push(items)
                elif op == BUILD_RECORD:
                    names = constants[arg]
                    field_values = stack[len(stack) - len(names):]
                    del stack[len(stack) - len(names):]
                    push(dict(zip(names, field_values)))
                elif op == SET_INDEX:
                    value, index, target = pop(), pop(), pop()
                    index_set(target, index, value)
                elif op == SET_FIELD:
                    value, target = pop(), pop()
                    field_set(target, constants[arg], value)
                elif op == PRINT:
                    printed = stack[len(stack) - arg:]
                    del stack[len(stack) - arg:]
                    self.out.write(" ".join([show(v) for v in printed]) + "\n")
                else:
                    raise MustardRuntimeError(f"unknown opcode {op}")
        except MustardError as err:
            line, col = function.chunk.positions[ip - 1]
            del frames[base:]
            raise err.at(line, col)
