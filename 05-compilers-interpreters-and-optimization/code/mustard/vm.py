"""vm.py -- the stack virtual machine that runs Mustard bytecode. (Stage 5.)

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

Semantics are borrowed, not re-implemented: arithmetic, comparison and the Bool checks
call the same functions in values.py that the tree-walker calls, so the two cannot
disagree. The test suite runs every example both ways and compares the output.
"""

import sys

from bytecode import (
    BINARY, BINARY_OPS, CALL, CHECK_BOOL, CONST, DEFINE_GLOBAL, GET_GLOBAL, GET_LOCAL, JUMP,
    JUMP_IF_FALSE, JUMP_IF_FALSE_OR_POP, JUMP_IF_TRUE_OR_POP, NEGATE, NOT, POP, PRINT, RETURN,
    SET_GLOBAL, SET_LOCAL, CompiledFunction,
)
from errors import MustardError, MustardRuntimeError
from interpreter import MAX_CALL_DEPTH
from values import BINARY_OPERATORS, check_bool, show, type_name, unary_op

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
        self.globals = {}
        self.allow_redefine = repl  # the REPL may re-declare a global
        self.stack = []
        self.frames = []

    def run(self, script):
        """Run a compiled <script>; return the value it returns (nil unless the REPL asked)."""
        self.stack.clear()
        self.frames.clear()
        return self.execute(Frame(script, [None] * script.num_locals))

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
                    try:
                        push(globals_[constants[arg]])
                    except KeyError:
                        raise MustardRuntimeError(f"undefined variable '{constants[arg]}'") from None
                elif op == CALL:
                    callee = stack[-1 - arg]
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
                        raise MustardRuntimeError(f"cannot assign to '{name}': it was never declared (use let)")
                    globals_[name] = pop()
                elif op == DEFINE_GLOBAL:
                    name = constants[arg]
                    if name in globals_ and not self.allow_redefine:
                        raise MustardRuntimeError(f"'{name}' is already declared in this scope")
                    globals_[name] = pop()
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
