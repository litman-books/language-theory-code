"""bytecode.py -- Mustard's instruction set, compiled functions, and the disassembler. (Stages 5-6.)

The compiler (compiler.py) turns the tree into BYTECODE: a flat list of simple
instructions for a STACK MACHINE (vm.py). Every instruction is a pair (opcode, argument).
Operands live on a value stack: CONST pushes a constant, BINARY pops two values and
pushes the result, PRINT pops n values and prints them. So `print 1 + 2 * 3` becomes

    CONST 0 (1)    CONST 1 (2)    CONST 2 (3)    BINARY *    BINARY +    PRINT 1

which is the expression tree read in post-order. Control flow becomes JUMPs to an
instruction index. A real VM packs these into bytes; a list of tuples keeps the idea and
stays readable.

Each function compiles to a CompiledFunction holding a Chunk: the instructions, the
constant pool, the (line, col) that produced each instruction (so runtime errors still
point at the source), and `context`, a few words per conditional instruction used only in
error messages ("the condition of 'while'").
"""

import values

# --- the opcodes ----------------------------------------------------------------
# Plain small ints, because the VM compares them in a tight loop.
CONST = 0                  # push constants[arg]
POP = 1                    # discard the top of the stack
GET_LOCAL = 2              # push locals[arg]
SET_LOCAL = 3              # locals[arg] = pop()
GET_GLOBAL = 4             # push globals[constants[arg]]
SET_GLOBAL = 5             # globals[constants[arg]] = pop()  (the name must already exist)
DEFINE_GLOBAL = 6          # declare the global constants[arg] with value pop()
BINARY = 7                 # b = pop(); a = pop(); push(a OP b) where OP = BINARY_OPS[arg]
NEGATE = 8                 # push(-pop())
NOT = 9                    # push(not pop()); the value must be a Bool
JUMP = 10                  # ip = arg
JUMP_IF_FALSE = 11         # pop a Bool; if it is false, ip = arg
JUMP_IF_FALSE_OR_POP = 12  # `and`: if the top is false, jump and keep it; else pop it
JUMP_IF_TRUE_OR_POP = 13   # `or`: if the top is true, jump and keep it; else pop it
CHECK_BOOL = 14            # the top must be a Bool (the right side of and / or)
CALL = 15                  # call the function sitting below the top `arg` values
RETURN = 16                # return pop() to the caller
PRINT = 17                 # pop `arg` values and print them separated by spaces
BUILD_LIST = 18            # pop `arg` values; push a List of them (stage 6)
BUILD_RECORD = 19          # pop one value per name in constants[arg]; push a Record
GET_INDEX = 20             # i = pop(); xs = pop(); push(xs[i])
SET_INDEX = 21             # v = pop(); i = pop(); xs = pop(); xs[i] = v
GET_FIELD = 22             # r = pop(); push(r.<constants[arg]>)
SET_FIELD = 23             # v = pop(); r = pop(); r.<constants[arg]> = v

OPCODE_NAMES = {
    CONST: "CONST", POP: "POP", GET_LOCAL: "GET_LOCAL", SET_LOCAL: "SET_LOCAL",
    GET_GLOBAL: "GET_GLOBAL", SET_GLOBAL: "SET_GLOBAL", DEFINE_GLOBAL: "DEFINE_GLOBAL",
    BINARY: "BINARY", NEGATE: "NEGATE", NOT: "NOT", JUMP: "JUMP",
    JUMP_IF_FALSE: "JUMP_IF_FALSE", JUMP_IF_FALSE_OR_POP: "JUMP_IF_FALSE_OR_POP",
    JUMP_IF_TRUE_OR_POP: "JUMP_IF_TRUE_OR_POP", CHECK_BOOL: "CHECK_BOOL", CALL: "CALL",
    RETURN: "RETURN", PRINT: "PRINT", BUILD_LIST: "BUILD_LIST", BUILD_RECORD: "BUILD_RECORD",
    GET_INDEX: "GET_INDEX", SET_INDEX: "SET_INDEX", GET_FIELD: "GET_FIELD", SET_FIELD: "SET_FIELD",
}
JUMPS = {JUMP, JUMP_IF_FALSE, JUMP_IF_FALSE_OR_POP, JUMP_IF_TRUE_OR_POP}
BINARY_OPS = list(values.BINARY_OPERATORS)  # the argument of BINARY indexes this list


class Chunk:
    def __init__(self):
        self.code = []  # (opcode, argument) pairs
        self.constants = []
        self.positions = []  # (line, col) for each instruction
        self.context = {}  # instruction index -> words for an error message

    def emit(self, op, arg, node):
        self.code.append((op, arg))
        self.positions.append((node.line, node.col))
        return len(self.code) - 1

    def constant(self, value):
        """Index of `value` in the constant pool, adding it if needed."""
        for i, existing in enumerate(self.constants):
            if type(existing) is type(value) and existing == value:  # 1 and 1.0 and true stay apart
                return i
        self.constants.append(value)
        return len(self.constants) - 1


class CompiledFunction:
    """A function value on the VM: its name, how many parameters and local slots, its code."""

    def __init__(self, name, arity):
        self.name = name
        self.arity = arity
        self.num_locals = arity
        self.chunk = Chunk()

    def __str__(self):
        return f"<fn {self.name}>"


values.TYPE_NAMES[CompiledFunction] = "Fn"  # so error messages and type_name() agree


def disassemble(function):
    """A readable listing of a function and every function in its constant pool."""
    out, todo, seen = [], [function], set()
    while todo:
        fn = todo.pop(0)
        if id(fn) in seen:
            continue
        seen.add(id(fn))
        chunk = fn.chunk
        out.append(f"== {fn.name} ({fn.arity} params, {fn.num_locals} local slots) ==")
        for i, (op, arg) in enumerate(chunk.code):
            line, col = chunk.positions[i]
            name = OPCODE_NAMES[op]
            note = ""
            if op in (CONST, GET_GLOBAL, SET_GLOBAL, DEFINE_GLOBAL, BUILD_RECORD, GET_FIELD, SET_FIELD):
                value = chunk.constants[arg]
                if op == CONST:
                    note = f"; {show_constant(value)}"
                elif op == BUILD_RECORD:  # the constant is the tuple of field names
                    note = "; fields " + ", ".join(value)
                else:
                    note = f"; {value}"
            elif op == BINARY:
                note = f"; {BINARY_OPS[arg]}"
            elif op in JUMPS:
                note = f"-> {arg}"
            text = f"{i:4}  {line:>3}:{col:<3}  {name:<21}"
            if arg is not None:
                text += f"{arg:<5}"
            out.append((text + note).rstrip())
        out.append("")
        todo.extend(c for c in chunk.constants if isinstance(c, CompiledFunction))
    return "\n".join(out).rstrip()


def show_constant(value):
    if isinstance(value, str):
        return '"' + value.replace("\n", "\\n") + '"'
    return values.show(value)
