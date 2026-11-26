"""Sudoku basics: board layout, parsing, validation and printing.

A board is a list of 81 integers, row by row. 0 means an empty cell.
"""
ROWS = [[r * 9 + c for c in range(9)] for r in range(9)]
COLS = [[r * 9 + c for r in range(9)] for c in range(9)]
BOXES = [[(br * 3 + r) * 9 + bc * 3 + c for r in range(3) for c in range(3)] for br in range(3) for bc in range(3)]
UNITS = ROWS + COLS + BOXES
ROW_OF = [i // 9 for i in range(81)]
COL_OF = [i % 9 for i in range(81)]
BOX_OF = [(i // 27) * 3 + (i % 9) // 3 for i in range(81)]
UNITS_OF = [[ROWS[ROW_OF[i]], COLS[COL_OF[i]], BOXES[BOX_OF[i]]] for i in range(81)]
PEERS = [sorted({c for u in UNITS_OF[i] for c in u} - {i}) for i in range(81)]   # the 20 cells that share a unit

_IGNORED = set(" \t\r\n|+-_")


def parse(text):
    """Read a puzzle from text. Digits 1-9 are clues; 0 or . is an empty cell; spaces, newlines and | + - are ignored."""
    cells = []
    for ch in str(text):
        if ch in _IGNORED:
            continue
        if ch in "0.":
            cells.append(0)
        elif ch in "123456789":
            cells.append(int(ch))
        else:
            raise ValueError(f"Unexpected character '{ch}'. Use digits 1-9 and 0 or . for empty cells.")
    if len(cells) != 81:
        raise ValueError(f"A Sudoku has 81 cells, but {len(cells)} were found.")
    return cells


def to_string(grid):
    return "".join(str(v) if v else "." for v in grid)


def conflicts(grid):
    """Indexes of cells whose digit appears twice in a row, column or box."""
    bad = set()
    for unit in UNITS:
        seen = {}
        for i in unit:
            v = grid[i]
            if v:
                seen.setdefault(v, []).append(i)
        for cells in seen.values():
            if len(cells) > 1:
                bad.update(cells)
    return sorted(bad)


def is_solved(grid):
    return all(grid) and not conflicts(grid)


def clue_count(grid):
    return sum(1 for v in grid if v)


def pretty(grid):
    lines = []
    for r in range(9):
        if r and r % 3 == 0:
            lines.append("------+-------+------")
        row = []
        for c in range(9):
            if c and c % 3 == 0:
                row.append("|")
            row.append(str(grid[r * 9 + c]) if grid[r * 9 + c] else ".")
        lines.append(" ".join(row))
    return "\n".join(lines)
