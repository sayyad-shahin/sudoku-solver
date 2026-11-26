"""Make new puzzles that have exactly one solution."""
import random

from .board import clue_count, to_string
from .solvers import CSP, Ctx, count_solutions

# (fewest clues, most clues) the generator aims for. More clues = easier.
LEVELS = {"easy": (38, 44), "medium": (32, 36), "hard": (27, 30), "expert": (23, 26)}


def random_solution(rng):
    """A complete valid grid, built by searching with shuffled digit order."""
    csp = CSP([0] * 81, Ctx())
    return next(csp.search(rng))


def generate(level="medium", seed=None):
    """Return (puzzle, solution) as lists of 81 ints. The puzzle always has exactly one solution."""
    if level not in LEVELS:
        raise ValueError(f"Unknown level '{level}'. Choose from: {', '.join(LEVELS)}")
    rng = random.Random(seed)
    solution = random_solution(rng)
    puzzle = list(solution)
    target = rng.randint(*LEVELS[level])
    order = list(range(81))
    rng.shuffle(order)
    for cell in order:
        if clue_count(puzzle) <= target:
            break
        keep = puzzle[cell]
        puzzle[cell] = 0
        if count_solutions(puzzle, 2) != 1:      # removing this clue made the puzzle ambiguous: put it back
            puzzle[cell] = keep
    return puzzle, solution


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("level", nargs="?", default="medium", choices=list(LEVELS))
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    p, s = generate(a.level, a.seed)
    print(to_string(p))
