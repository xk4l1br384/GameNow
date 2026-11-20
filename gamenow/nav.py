"""Grid navigation for tiles. Pure logic, shared by keyboard, D-pad and stick input."""
from __future__ import annotations


def move(index: int, count: int, columns: int, dx: int, dy: int) -> int:
    """Return the new selected index after moving one step in a grid of `count` items."""
    if count <= 0:
        return 0
    columns = max(1, columns)
    row, col = divmod(index, columns)
    last_row = (count - 1) // columns
    col = min(max(col + dx, 0), columns - 1)
    row = min(max(row + dy, 0), last_row)
    return min(row * columns + col, count - 1)
