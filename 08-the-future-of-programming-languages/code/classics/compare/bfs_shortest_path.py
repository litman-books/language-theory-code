"""bfs_shortest_path.py -- the Python twin of ../bfs_shortest_path.mus."""

from collections import deque

MAZE = [
    "S.#.........",
    ".##.######..",
    "....#....#.#",
    "#.#.#.##.#..",
    "..#...#..##.",
    ".####.#.#...",
    "......#...#E",
]
rows, cols = len(MAZE), len(MAZE[0])


def find(ch):
    for r in range(rows):
        for c in range(cols):
            if MAZE[r][c] == ch:
                return (r, c)
    return None


start, goal = find("S"), find("E")
parent = {start: None}
queue = deque([start])
visited = 0
while queue and goal not in parent:
    r, c = queue.popleft()
    visited += 1
    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and MAZE[nr][nc] != "#" and (nr, nc) not in parent:
            parent[(nr, nc)] = (r, c)
            queue.append((nr, nc))

on_path = set()
cell = parent[goal]
while cell != start:
    on_path.add(cell)
    cell = parent[cell]

for r in range(rows):
    print("".join("*" if (r, c) in on_path else MAZE[r][c] for c in range(cols)))
print("shortest path:", len(on_path) + 1, "steps; cells taken off the queue:", visited)
