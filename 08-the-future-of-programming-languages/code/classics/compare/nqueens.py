"""nqueens.py -- the Python twin of ../nqueens.mus."""

solutions = 0


def safe(cols, row, col):
    for r in range(row):
        c = cols[r]
        if c == col or c - col == row - r or col - c == row - r:
            return False
    return True


def place(cols, row, n, show):
    global solutions
    if row == n:
        solutions += 1
        if show:
            print(cols)
        return
    for col in range(n):
        if safe(cols, row, col):
            cols[row] = col
            place(cols, row + 1, n, show)


def queens(n, show):
    global solutions
    solutions = 0
    place([0] * n, 0, n, show)
    return solutions


print("the solutions for 6 queens (the column of the queen in each row):")
print("6 queens:", queens(6, True), "solutions")
print("7 queens:", queens(7, False), "solutions")
