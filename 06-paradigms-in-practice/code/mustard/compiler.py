"""compiler.py -- compile the syntax tree to bytecode for the stack VM. (Stages 5-6.)

The compiler walks the tree once, like the interpreter, but instead of computing values
it EMITS instructions that will compute them later (see bytecode.py for the instruction
set). Expressions leave exactly one value on the stack; statements leave the stack as
they found it.

Variables. Work the interpreter repeats on every run is done here, once:
  * A `let` at the top level of the program is a GLOBAL, stored by name in a dictionary.
  * Every other `let`, and every parameter, is a LOCAL: the compiler gives it a numbered
    SLOT in its function's frame, and the VM reads it by index (GET_LOCAL 2) instead of
    searching a chain of dictionaries by name. Resolving names at compile time is the
    single biggest reason bytecode runs faster than the tree-walker.
  * A block's locals go out of scope at its closing brace: the compiler stops resolving
    them (`end_scope`). Slots are not reused, which wastes a little space and keeps the
    code simple.

Control flow uses jumps. A forward jump is emitted before its target exists, with a
placeholder; BACK-PATCHING fills the target in once the compiler gets there:

    while cond { body }   ==>   start: [cond]
                                       JUMP_IF_FALSE end   <- patched when `end` is known
                                       [body]
                                       JUMP start
                                end:

Function declarations are hoisted exactly as in the interpreter: every fn in the program
is defined before the first statement runs.

What the VM does NOT support yet (stage 6): closures. Anonymous functions and functions
declared inside a block or another function may capture variables of an enclosing
function, and capturing needs "upvalues" (variables moved off the stack when their frame
ends) that this VM does not have. The compiler stops with a clear CompileError naming
the feature; run such programs on the tree-walker (leave out --vm). Lists, records,
indexing, fields, every builtin (map, filter and reduce included) and top-level
functions passed as values all work on the VM.
"""

from ast_nodes import FnDecl, If
from ast_nodes import Index, Name
from bytecode import (
    BINARY, BINARY_OPS, BUILD_LIST, BUILD_RECORD, CALL, CHECK_BOOL, CONST, DEFINE_GLOBAL,
    GET_FIELD, GET_GLOBAL, GET_INDEX, GET_LOCAL, JUMP, JUMP_IF_FALSE, JUMP_IF_FALSE_OR_POP,
    JUMP_IF_TRUE_OR_POP, NEGATE, NOT, POP, PRINT, RETURN, SET_FIELD, SET_GLOBAL, SET_INDEX,
    SET_LOCAL, CompiledFunction,
)
from errors import MustardError


class CompileError(MustardError):
    kind = "compile error"


def not_supported(feature, node):
    return CompileError(f"not supported by the VM yet: {feature}; run it without --vm", node.line, node.col)


def compile_program(program):
    """Compile a whole program into a CompiledFunction named <script>."""
    return FunctionCompiler("<script>", [], is_script=True).compile_body(program.body, program)


class FunctionCompiler:
    """Compiles one function body. Each nested function gets its own FunctionCompiler."""

    def __init__(self, name, params, is_script=False):
        self.function = CompiledFunction(name, len(params))
        self.chunk = self.function.chunk
        self.is_script = is_script
        self.scopes = [{}] if not is_script else []  # innermost last: name -> slot
        for slot, param in enumerate(params):
            self.declare_local(param.name, param, slot)

    # --- helpers -------------------------------------------------------------------
    def emit(self, op, arg, node):
        return self.chunk.emit(op, arg, node)

    def emit_jump(self, op, node, context=None):
        """Emit a forward jump with a placeholder target; return its index for patching."""
        index = self.emit(op, None, node)
        if context:
            self.chunk.context[index] = context
        return index

    def patch(self, index):
        """Back-patch the jump at `index` to land on the next instruction to be emitted."""
        op, _ = self.chunk.code[index]
        self.chunk.code[index] = (op, len(self.chunk.code))

    def declare_local(self, name, node, slot=None):
        scope = self.scopes[-1]
        if name in scope:
            raise CompileError(f"'{name}' is already declared in this scope", node.line, node.col)
        if slot is None:
            slot = self.function.num_locals
            self.function.num_locals += 1
        scope[name] = slot
        return slot

    def resolve(self, name):
        """The local slot for `name`, or None if it must be a global."""
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def at_top_level(self):
        return self.is_script and not self.scopes

    # --- functions and blocks ---------------------------------------------------------
    def compile_body(self, statements, node):
        self.block_statements(statements)
        self.emit(CONST, self.chunk.constant(None), node)  # falling off the end returns nil
        self.emit(RETURN, None, node)
        return self.function

    def block_statements(self, statements):
        for stmt in statements:  # hoisting: define every fn of this block first
            if isinstance(stmt, FnDecl):
                self.function_declaration(stmt)
        for stmt in statements:
            if not isinstance(stmt, FnDecl):
                self.statement(stmt)

    def function_declaration(self, stmt):
        if not self.at_top_level():
            raise not_supported(f"the function '{stmt.name}' declared inside a block or function (closures)", stmt)
        inner = FunctionCompiler(stmt.name, stmt.params)
        compiled = inner.compile_body(stmt.body.body, stmt)
        self.emit(CONST, self.chunk.constant(compiled), stmt)
        self.define_variable(stmt.name, stmt)

    def define_variable(self, name, node):
        """Store the value on top of the stack in a new variable called `name`."""
        if self.at_top_level():
            self.emit(DEFINE_GLOBAL, self.chunk.constant(name), node)
        else:
            self.emit(SET_LOCAL, self.declare_local(name, node), node)

    def block(self, statements):
        self.scopes.append({})
        self.block_statements(statements)
        self.scopes.pop()  # end_scope: these names can no longer be resolved

    # --- statements -------------------------------------------------------------------
    def statement(self, stmt):
        getattr(self, "stmt_" + type(stmt).__name__)(stmt)

    def stmt_Print(self, stmt):
        for value in stmt.values:
            self.expr(value)
        self.emit(PRINT, len(stmt.values), stmt)

    def stmt_ExprStmt(self, stmt):
        self.expr(stmt.expr)
        self.emit(POP, None, stmt)

    def stmt_Let(self, stmt):
        self.expr(stmt.value)  # compiled BEFORE the name exists: `let x = x + 1` reads the outer x
        self.define_variable(stmt.name, stmt)

    def stmt_Assign(self, stmt):
        target = stmt.target
        if isinstance(target, Name):
            self.expr(stmt.value)
            self.store(target, stmt)
        elif isinstance(target, Index):  # left to right: the list, the index, then the value
            self.expr(target.target)
            self.expr(target.index)
            self.expr(stmt.value)
            self.emit(SET_INDEX, None, target)
        else:
            self.expr(target.target)
            self.expr(stmt.value)
            self.emit(SET_FIELD, self.chunk.constant(target.name), target)

    def store(self, target, node):
        slot = self.resolve(target.name)
        if slot is None:
            self.emit(SET_GLOBAL, self.chunk.constant(target.name), node)
        else:
            self.emit(SET_LOCAL, slot, node)

    def stmt_Block(self, stmt):
        self.block(stmt.body)

    def stmt_If(self, stmt):
        self.expr(stmt.cond)
        to_else = self.emit_jump(JUMP_IF_FALSE, stmt, "the condition of 'if'")
        self.block(stmt.then.body)
        if stmt.else_ is None:
            self.patch(to_else)
            return
        to_end = self.emit_jump(JUMP, stmt)
        self.patch(to_else)
        if isinstance(stmt.else_, If):
            self.stmt_If(stmt.else_)
        else:
            self.block(stmt.else_.body)
        self.patch(to_end)

    def stmt_While(self, stmt):
        start = len(self.chunk.code)
        self.expr(stmt.cond)
        to_end = self.emit_jump(JUMP_IF_FALSE, stmt, "the condition of 'while'")
        self.block(stmt.body.body)
        self.emit(JUMP, start, stmt)  # a backward jump: its target is already known
        self.patch(to_end)

    def stmt_Return(self, stmt):
        if stmt.value is None:
            self.emit(CONST, self.chunk.constant(None), stmt)
        else:
            self.expr(stmt.value)
        self.emit(RETURN, None, stmt)

    # --- expressions: each leaves exactly one value on the stack ----------------------
    def expr(self, node):
        getattr(self, "expr_" + type(node).__name__)(node)

    def expr_Number(self, node):
        self.emit(CONST, self.chunk.constant(node.value), node)

    expr_String = expr_Number
    expr_Bool = expr_Number

    def expr_Nil(self, node):
        self.emit(CONST, self.chunk.constant(None), node)

    def expr_Name(self, node):
        slot = self.resolve(node.name)
        if slot is None:
            self.emit(GET_GLOBAL, self.chunk.constant(node.name), node)
        else:
            self.emit(GET_LOCAL, slot, node)

    def expr_Unary(self, node):
        self.expr(node.operand)
        self.emit(NEGATE if node.op == "-" else NOT, None, node)

    def expr_Binary(self, node):
        self.expr(node.left)
        self.expr(node.right)
        self.emit(BINARY, BINARY_OPS.index(node.op), node)

    def expr_Logical(self, node):
        # a and b:  [a] JUMP_IF_FALSE_OR_POP end; [b] CHECK_BOOL; end:
        jump = JUMP_IF_FALSE_OR_POP if node.op == "and" else JUMP_IF_TRUE_OR_POP
        self.expr(node.left)
        to_end = self.emit_jump(jump, node, f"the left side of '{node.op}'")
        self.expr(node.right)
        check = self.emit(CHECK_BOOL, None, node)
        self.chunk.context[check] = f"the right side of '{node.op}'"
        self.patch(to_end)

    def expr_Lambda(self, node):
        raise not_supported("anonymous functions (closures)", node)

    def expr_ListLit(self, node):
        for item in node.items:
            self.expr(item)
        self.emit(BUILD_LIST, len(node.items), node)

    def expr_RecordLit(self, node):
        for f in node.fields:
            self.expr(f.value)
        self.emit(BUILD_RECORD, self.chunk.constant(tuple(f.name for f in node.fields)), node)

    def expr_Index(self, node):
        self.expr(node.target)
        self.expr(node.index)
        self.emit(GET_INDEX, None, node)

    def expr_Field(self, node):
        self.expr(node.target)
        self.emit(GET_FIELD, self.chunk.constant(node.name), node)

    def expr_Call(self, node):
        self.expr(node.callee)
        for arg in node.args:
            self.expr(arg)
        self.emit(CALL, len(node.args), node)
