"""Six ways to solve a Sudoku with search.

Every solver returns a SolveResult with the same statistics so they can be compared fairly:
  nodes      = how many values were assigned to cells while searching (including values forced by inference)
  backtracks = how many assignments had to be undone

1. naive          Depth-first search, cells in fixed order, digits 1-9.
2. mrv            Depth-first search that always picks the most constrained cell (Minimum Remaining Values).
3. forward        MRV + forward checking: domains are kept up to date and a branch dies as soon as a cell has no options.
4. propagation    MRV + constraint propagation (naked and hidden singles) after every assignment.
5. dlx            Knuth's Algorithm X with Dancing Links, treating Sudoku as an exact cover problem.
6. annealing      Simulated annealing (local search). Fast on easy puzzles but incomplete: it can fail to find a solution.
"""
import math
import random
import time
from dataclasses import dataclass, field
from itertools import islice

from .board import (BOX_OF, COL_OF, PEERS, ROW_OF, UNITS_OF, BOXES, conflicts, is_solved, to_string)

ALL = 511
BITS = [1 << k for k in range(9)]
POP = [bin(i).count("1") for i in range(512)]


class SolverTimeout(Exception):
    pass


class Ctx:
    """Shared bookkeeping: counters, the time limit, and an optional list of events for animations."""

    def __init__(self, time_limit=None, trace_limit=0):
        self.deadline = time.perf_counter() + time_limit if time_limit else None
        self.nodes = 0
        self.backtracks = 0
        self.events = [] if trace_limit else None
        self.trace_limit = trace_limit
        self.truncated = False

    def check(self):
        if self.deadline is not None and time.perf_counter() > self.deadline:
            raise SolverTimeout()

    def tick(self):
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 1023) == 0:
            self.check()

    def emit(self, cell, digit):
        """Record 'cell now shows digit' (digit 0 = cell cleared)."""
        if self.events is not None:
            if len(self.events) < self.trace_limit:
                self.events.append((cell, digit))
            else:
                self.truncated = True


@dataclass
class SolveResult:
    algorithm: str
    status: str                     # solved | no_solution | timeout | not_found
    solution: object = None
    nodes: int = 0
    backtracks: int = 0
    time_ms: float = 0.0
    events: list = field(default_factory=list)
    truncated: bool = False

    @property
    def solved(self):
        return self.status == "solved"

    def to_dict(self, with_events=False):
        d = {"algorithm": self.algorithm, "status": self.status, "solved": self.solved,
             "solution": to_string(self.solution) if self.solution else None,
             "nodes": self.nodes, "backtracks": self.backtracks, "time_ms": round(self.time_ms, 2)}
        if with_events:
            d["events"] = [list(e) for e in self.events]
            d["truncated"] = self.truncated
        return d


def _masks(grid):
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    for i, v in enumerate(grid):
        if v:
            b = 1 << (v - 1)
            rows[ROW_OF[i]] |= b
            cols[COL_OF[i]] |= b
            boxes[BOX_OF[i]] |= b
    return rows, cols, boxes


# ============================================================================ 1. naive backtracking
def solve_naive(grid, ctx, seed=0):
    rows, cols, boxes = _masks(grid)
    empties = [i for i, v in enumerate(grid) if v == 0]
    n = len(empties)

    def rec(k):
        if k == n:
            return True
        i = empties[k]
        r, c, b = ROW_OF[i], COL_OF[i], BOX_OF[i]
        used = rows[r] | cols[c] | boxes[b]
        for d in range(1, 10):
            bit = 1 << (d - 1)
            if used & bit:
                continue
            ctx.tick()
            grid[i] = d
            ctx.emit(i, d)
            rows[r] |= bit; cols[c] |= bit; boxes[b] |= bit
            if rec(k + 1):
                return True
            rows[r] ^= bit; cols[c] ^= bit; boxes[b] ^= bit
            grid[i] = 0
            ctx.emit(i, 0)
            ctx.backtracks += 1
        return False

    return grid if rec(0) else None


# ============================================================================ 2. backtracking + MRV
def solve_mrv(grid, ctx, seed=0):
    rows, cols, boxes = _masks(grid)
    empties = [i for i, v in enumerate(grid) if v == 0]

    def rec(left):
        if left == 0:
            return True
        best, best_mask, best_n = -1, 0, 10
        for i in empties:
            if grid[i] == 0:
                m = ALL & ~(rows[ROW_OF[i]] | cols[COL_OF[i]] | boxes[BOX_OF[i]])
                n = POP[m]
                if n < best_n:
                    best, best_mask, best_n = i, m, n
                    if n <= 1:
                        break
        if best_n == 0:
            return False
        r, c, b = ROW_OF[best], COL_OF[best], BOX_OF[best]
        for bit in BITS:
            if best_mask & bit:
                d = bit.bit_length()
                ctx.tick()
                grid[best] = d
                ctx.emit(best, d)
                rows[r] |= bit; cols[c] |= bit; boxes[b] |= bit
                if rec(left - 1):
                    return True
                rows[r] ^= bit; cols[c] ^= bit; boxes[b] ^= bit
                grid[best] = 0
                ctx.emit(best, 0)
                ctx.backtracks += 1
        return False

    return grid if rec(len(empties)) else None


# ============================================================================ 3. forward checking + MRV
def solve_forward(grid, ctx, seed=0):
    dom = [ALL] * 81
    trail = []
    for i, v in enumerate(grid):
        if v:
            dom[i] = 1 << (v - 1)
    for i, v in enumerate(grid):
        if v:
            bit = 1 << (v - 1)
            for p in PEERS[i]:
                if grid[p] == 0:
                    dom[p] &= ~bit
                    if dom[p] == 0:
                        return None

    def rec():
        best, best_n = -1, 10
        for i in range(81):
            if grid[i] == 0:
                n = POP[dom[i]]
                if n < best_n:
                    best, best_n = i, n
                    if n <= 1:
                        break
        if best < 0:
            return True
        if best_n == 0:
            return False
        for bit in BITS:
            if not dom[best] & bit:
                continue
            ctx.tick()
            d = bit.bit_length()
            grid[best] = d
            ctx.emit(best, d)
            mark = len(trail)
            ok = True
            for p in PEERS[best]:
                if grid[p] == 0 and dom[p] & bit:
                    trail.append((p, dom[p]))
                    dom[p] &= ~bit
                    if dom[p] == 0:
                        ok = False
                        break
            if ok and rec():
                return True
            while len(trail) > mark:
                p, old = trail.pop()
                dom[p] = old
            grid[best] = 0
            ctx.emit(best, 0)
            ctx.backtracks += 1
        return False

    return grid if rec() else None


# ============================================================================ 4. constraint propagation + search
class CSP:
    """Candidate sets for every cell (bitmasks) with inference and an undo log.

    Two rules are applied after every change:
      naked single : a cell with one candidate left removes it from all its peers
      hidden single: a digit with only one possible cell in a row/column/box must go there
    """

    def __init__(self, grid, ctx):
        self.ctx = ctx
        self.dom = [ALL] * 81
        self.trail = []
        self.ok = True
        givens = [(i, v) for i, v in enumerate(grid) if v]
        for i, v in givens:
            self.dom[i] = 1 << (v - 1)
        for i, v in givens:
            bit = 1 << (v - 1)
            for p in PEERS[i]:
                if not self.eliminate(p, bit):
                    self.ok = False
                    return
        self.trail.clear()                                  # the start position is never undone

    def _set(self, i, new):
        self.trail.append((i, self.dom[i]))
        self.dom[i] = new
        if not new & (new - 1):                             # exactly one candidate: the cell is decided
            self.ctx.nodes += 1
            self.ctx.emit(i, new.bit_length())

    def undo(self, mark):
        dom = self.dom
        while len(self.trail) > mark:
            i, old = self.trail.pop()
            cur = dom[i]
            dom[i] = old
            if not cur & (cur - 1) and old & (old - 1):
                self.ctx.emit(i, 0)

    def eliminate(self, i, bit):
        dom = self.dom[i]
        if not dom & bit:
            return True
        new = dom & ~bit
        if new == 0:
            return False
        self._set(i, new)
        if not new & (new - 1):
            for p in PEERS[i]:
                if not self.eliminate(p, new):
                    return False
        for unit in UNITS_OF[i]:
            spots = [c for c in unit if self.dom[c] & bit]
            if not spots:
                return False
            if len(spots) == 1:
                c = spots[0]
                if self.dom[c] & (self.dom[c] - 1):
                    if not self.assign(c, bit):
                        return False
        return True

    def assign(self, i, bit):
        others = self.dom[i] & ~bit
        for b in BITS:
            if others & b and not self.eliminate(i, b):
                return False
        return True

    def search(self, rng=None):
        """Yield every solution (depth-first, most constrained cell first)."""
        dom = self.dom
        best, best_n = -1, 10
        for i in range(81):
            d = dom[i]
            if d & (d - 1):
                n = POP[d]
                if n < best_n:
                    best, best_n = i, n
                    if n == 2:
                        break
        if best < 0:
            yield [d.bit_length() for d in dom]
            return
        choices = [b for b in BITS if dom[best] & b]
        if rng:
            rng.shuffle(choices)
        for bit in choices:
            self.ctx.check()
            mark = len(self.trail)
            if self.assign(best, bit):
                yield from self.search(rng)
            self.ctx.backtracks += 1
            self.undo(mark)


def solve_propagation(grid, ctx, seed=0):
    csp = CSP(grid, ctx)
    if not csp.ok:
        return None
    return next(csp.search(), None)


def count_solutions(grid, limit=2, time_limit=None):
    """How many solutions the puzzle has (stops counting at `limit`). 1 = a proper puzzle.
    Raises SolverTimeout if time_limit (seconds) is given and exceeded."""
    csp = CSP(list(grid), Ctx(time_limit))
    if not csp.ok:
        return 0
    return sum(1 for _ in islice(csp.search(), limit))


# ============================================================================ 5. Dancing Links (Algorithm X)
def solve_dlx(grid, ctx, seed=0):
    """Exact cover with 324 constraints: each cell filled, and each digit once per row, column and box."""
    L, R, U, D, C, S, ROW = [], [], [], [], [], [], []
    n_cols = 324
    for c in range(n_cols + 1):
        L.append(c - 1); R.append(c + 1); U.append(c); D.append(c); C.append(c); S.append(0); ROW.append(-1)
    L[0], R[n_cols] = n_cols, 0

    clue_rows = {}

    def add_row(row_id, cols):
        first = None
        for c in cols:
            node = len(L)
            L.append(node); R.append(node); U.append(U[c]); D.append(c); C.append(c); S.append(0); ROW.append(row_id)
            D[U[c]] = node
            U[c] = node
            S[c] += 1
            if first is None:
                first = node
            else:
                L[node], R[node] = L[first], first
                R[L[first]] = node
                L[first] = node
        return first

    for i in range(81):
        digits = [grid[i]] if grid[i] else range(1, 10)
        r, c, b = ROW_OF[i], COL_OF[i], BOX_OF[i]
        for d in digits:
            node = add_row(i * 9 + d - 1, [1 + i, 82 + r * 9 + d - 1, 163 + c * 9 + d - 1, 244 + b * 9 + d - 1])
            if grid[i]:
                clue_rows[i] = node

    def cover(c):
        R[L[c]], L[R[c]] = R[c], L[c]
        i = D[c]
        while i != c:
            j = R[i]
            while j != i:
                D[U[j]], U[D[j]] = D[j], U[j]
                S[C[j]] -= 1
                j = R[j]
            i = D[i]

    def uncover(c):
        i = U[c]
        while i != c:
            j = L[i]
            while j != i:
                S[C[j]] += 1
                D[U[j]], U[D[j]] = j, j
                j = L[j]
            i = U[i]
        R[L[c]], L[R[c]] = c, c

    chosen = []

    def search():
        if R[0] == 0:
            return True
        c, best = R[0], S[R[0]]
        j = R[c]
        while j != 0 and best > 1:
            if S[j] < best:
                c, best = j, S[j]
            j = R[j]
        if best == 0:
            return False
        cover(c)
        r = D[c]
        while r != c:
            ctx.tick()
            cell, digit = divmod(ROW[r], 9)
            chosen.append((cell, digit + 1))
            ctx.emit(cell, digit + 1)
            j = R[r]
            while j != r:
                cover(C[j])
                j = R[j]
            if search():
                return True
            j = L[r]
            while j != r:
                uncover(C[j])
                j = L[j]
            chosen.pop()
            ctx.emit(cell, 0)
            ctx.backtracks += 1
            r = D[r]
        uncover(c)
        return False

    # clues are forced rows: select them first, without counting them as search effort
    for i, node in clue_rows.items():
        cover(C[node])
        j = R[node]
        while j != node:
            cover(C[j])
            j = R[j]
    if not search():
        return None
    out = list(grid)
    for cell, digit in chosen:
        out[cell] = digit
    return out


# ============================================================================ 6. simulated annealing
def solve_annealing(grid, ctx, seed=0, max_iterations=400_000):
    """Local search: fill every 3x3 box with its missing digits, then swap two non-clue cells inside a box.
    The cost is the number of missing digits in all rows and columns (0 = solved). Bad moves are sometimes
    accepted, with a chance that shrinks as the 'temperature' falls. It can fail, and it cannot prove a puzzle unsolvable."""
    rng = random.Random(seed)
    given = [v != 0 for v in grid]
    free_in_box = [[i for i in box if not given[i]] for box in BOXES]
    swappable = [cells for cells in free_in_box if len(cells) >= 2]
    if not swappable:
        return grid if is_solved(grid) else None
    best_overall = None
    iterations_left = max_iterations
    while iterations_left > 0:
        cur = list(grid)
        for box, cells in zip(BOXES, free_in_box):
            present = {cur[i] for i in box if cur[i]}
            missing = [d for d in range(1, 10) if d not in present]
            rng.shuffle(missing)
            for i, d in zip(cells, missing):
                cur[i] = d
                ctx.emit(i, d)
        row_cnt = [[0] * 10 for _ in range(9)]
        col_cnt = [[0] * 10 for _ in range(9)]
        for i, v in enumerate(cur):
            row_cnt[ROW_OF[i]][v] += 1
            col_cnt[COL_OF[i]][v] += 1
        cost = sum(1 for r in range(9) for d in range(1, 10) if row_cnt[r][d] == 0) + \
               sum(1 for c in range(9) for d in range(1, 10) if col_cnt[c][d] == 0)

        def change(i, old, new):
            """Replace the digit in cell i and return the change in cost."""
            r, c, delta = ROW_OF[i], COL_OF[i], 0
            row_cnt[r][old] -= 1
            if row_cnt[r][old] == 0: delta += 1
            if row_cnt[r][new] == 0: delta -= 1
            row_cnt[r][new] += 1
            col_cnt[c][old] -= 1
            if col_cnt[c][old] == 0: delta += 1
            if col_cnt[c][new] == 0: delta -= 1
            col_cnt[c][new] += 1
            return delta

        temp, stale, run = 0.45, 0, 20000
        for step in range(min(run, iterations_left)):
            if cost == 0:
                return cur
            if step % 512 == 0:
                ctx.check()
            ctx.nodes += 1
            a, b = rng.sample(swappable[rng.randrange(len(swappable))], 2)
            va, vb = cur[a], cur[b]
            if va == vb:
                continue
            delta = change(a, va, vb) + change(b, vb, va)
            if delta <= 0 or rng.random() < math.exp(-delta / temp):
                cur[a], cur[b] = vb, va
                cost += delta
                ctx.emit(a, vb)
                ctx.emit(b, va)
            else:
                change(a, vb, va)
                change(b, va, vb)
                ctx.backtracks += 1
            temp = max(0.12, temp * 0.9997)
        iterations_left -= run
        ctx.check()
    return None


# ============================================================================ registry and runner
ALGORITHMS = {
    "naive": ("Backtracking (naive)", "Depth-first search. Cells in fixed order, digits 1 to 9. The simplest complete method, and the slowest.", solve_naive),
    "mrv": ("Backtracking + MRV", "Always branches on the cell with the fewest legal digits (Minimum Remaining Values), failing early.", solve_mrv),
    "forward": ("Forward checking + MRV", "Keeps each cell's candidate list up to date and abandons a branch the moment a cell has no candidates.", solve_forward),
    "propagation": ("Constraint propagation + search", "After each guess, applies naked and hidden single rules until nothing more follows, then branches on MRV.", solve_propagation),
    "dlx": ("Dancing Links (Algorithm X)", "Knuth's exact cover search on 324 constraints, with linked lists that make undoing choices cheap.", solve_dlx),
    "annealing": ("Simulated annealing", "Local search: fill each box, then swap digits to reduce row and column conflicts. Incomplete, so it may not find a solution.", solve_annealing),
}


def run(name, grid, time_limit=10.0, trace_limit=0, seed=0):
    """Solve `grid` with the named algorithm and collect statistics."""
    if name not in ALGORITHMS:
        raise KeyError(f"Unknown algorithm '{name}'. Choose from: {', '.join(ALGORITHMS)}")
    bad = conflicts(grid)
    if bad:
        raise ValueError("The given digits break the Sudoku rules (a digit repeats in a row, column or box).")
    ctx = Ctx(time_limit, trace_limit)
    start = time.perf_counter()
    try:
        solution = ALGORITHMS[name][2](list(grid), ctx, seed)
        status = "solved" if solution else ("not_found" if name == "annealing" else "no_solution")
    except SolverTimeout:
        solution, status = None, "timeout"
    elapsed = (time.perf_counter() - start) * 1000
    if solution:
        if not is_solved(solution) or any(g and g != s for g, s in zip(grid, solution)):
            raise RuntimeError(f"Internal error: {name} returned an invalid solution.")
    return SolveResult(name, status, solution, ctx.nodes, ctx.backtracks, elapsed, ctx.events or [], ctx.truncated)
