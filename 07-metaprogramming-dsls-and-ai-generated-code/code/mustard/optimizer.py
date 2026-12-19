"""optimizer.py -- make programs faster without changing what they mean. (Stage 5, flag -O.)

An optimization is only correct if the optimized program prints the same output and
reports the same errors, at the same places, as the original. Each pass below states why
it keeps that promise.

1. CONSTANT FOLDING (on the tree). An operator whose operands are literals is computed
   now, at compile time: `60 * 60 * 24` becomes `86400`. It calls values.binary_op, the
   very function the interpreter and the VM call, so the folded value cannot differ.
   If computing it raises an error (1 / 0, "a" - 1), the expression is LEFT ALONE, so
   the error still happens at run time, at the same line and column.

2. DEAD-BRANCH ELIMINATION (on the tree). After folding, `if true { A } else { B }`
   becomes the block A (still a block, so its variables stay scoped), `if false { A }`
   disappears, and `while false { ... }` disappears. A condition that is a literal of
   another type (if 1 { }) is left alone: it must still fail at run time.

3. A PEEPHOLE RULE (on the bytecode): JUMP THREADING. A jump whose target is an
   unconditional JUMP is retargeted straight to that jump's destination. It happens
   whenever an if/else sits at the end of a loop body: the then-branch's jump to the end
   of the if lands on the loop's backward jump. Retargeting cannot change behavior,
   because executing JUMP X and then going to X is the same as going to X. The code does
   not get shorter, so no other jump target moves.
"""

from ast_nodes import Bool, Node, Number, String
from bytecode import JUMP, JUMPS, CompiledFunction
from errors import MustardRuntimeError
from values import binary_op, unary_op

LITERALS = (Number, String, Bool)


def optimize_tree(node):
    """Fold constants and drop dead branches everywhere in a program (in place)."""
    Folder().visit(node)
    return node


def literal(value, like):
    """A literal node holding `value`, at the position of the node it replaces."""
    if type(value) is bool:
        return Bool(value, line=like.line, col=like.col)
    if type(value) is str:
        return String(value, line=like.line, col=like.col)
    return Number(value, line=like.line, col=like.col)


class Folder:
    """Walks the whole tree. Expressions are rebuilt bottom-up; statement lists are filtered."""

    def visit(self, node):
        # Generic part: optimize every child first (post-order), whatever the node type.
        for name, value in vars(node).items():
            if isinstance(value, list):
                setattr(node, name, self.visit_list(value))
            elif isinstance(value, Node):
                setattr(node, name, self.visit(value))
        method = getattr(self, "fold_" + type(node).__name__, None)
        return method(node) if method else node

    def visit_list(self, items):
        out = []
        for item in items:
            if not isinstance(item, Node):
                out.append(item)
                continue
            result = self.visit(item)
            if result is not None:  # None: a statement that was eliminated
                out.append(result)
        return out

    # --- constant folding --------------------------------------------------------------
    def fold_Binary(self, node):
        if isinstance(node.left, LITERALS) and isinstance(node.right, LITERALS):
            try:
                return literal(binary_op(node.op, node.left.value, node.right.value), node)
            except MustardRuntimeError:
                return node  # leave it: the error must still happen at run time
        return node

    def fold_Unary(self, node):
        if isinstance(node.operand, LITERALS):
            try:
                return literal(unary_op(node.op, node.operand.value), node)
            except MustardRuntimeError:
                return node
        return node

    def fold_Logical(self, node):
        left, right = node.left, node.right
        if isinstance(left, Bool):
            if (node.op == "and" and not left.value) or (node.op == "or" and left.value):
                return left  # false and X is false, true or X is true: X never runs anyway
            if isinstance(right, Bool):
                return right  # true and B is B, false or B is B (B is known to be a Bool)
        return node

    # --- dead-branch elimination -----------------------------------------------------
    def fold_If(self, node):
        if not isinstance(node.cond, Bool):
            return node
        if node.cond.value:
            return node.then  # keep it a Block so its variables stay in their own scope
        if node.else_ is None:
            return None
        return node.else_  # a Block, or the If of an `else if`

    def fold_While(self, node):
        if isinstance(node.cond, Bool) and not node.cond.value:
            return None
        return node


def thread_jumps(function):
    """The peephole pass: retarget jumps that land on an unconditional JUMP. Returns a count."""
    changed = 0
    code = function.chunk.code
    for i, (op, target) in enumerate(code):
        if op not in JUMPS:
            continue
        seen = set()
        while target < len(code) and code[target][0] == JUMP and target not in seen:
            seen.add(target)  # guards against a loop of jumps
            target = code[target][1]
        if target != code[i][1]:
            code[i] = (op, target)
            changed += 1
    for constant in function.chunk.constants:  # and inside every function this one defines
        if isinstance(constant, CompiledFunction):
            changed += thread_jumps(constant)
    return changed
