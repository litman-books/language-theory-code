"""hanoi.py -- the Python twin of ../hanoi.mus."""

moves = 0


def hanoi(n, source, target, via, show):
    global moves
    if n == 0:
        return
    hanoi(n - 1, source, via, target, show)
    moves += 1
    if show:
        print("move disk " + str(n) + " from " + source + " to " + target)
    hanoi(n - 1, via, target, source, show)


hanoi(3, "A", "C", "B", True)
print("moves for 3 disks:", moves)
moves = 0
hanoi(14, "A", "C", "B", False)
print("moves for 14 disks:", moves)
