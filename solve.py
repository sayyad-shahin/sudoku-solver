"""Solve a Sudoku from the command line.

   python solve.py 530070000600195000098000060800060003400803001700020006060000280000419005000080079
   python solve.py puzzle.txt --algorithm dlx
   python solve.py --sample inkala --all           # compare every algorithm
   python solve.py --generate hard                 # print a new puzzle
   python solve.py --sample easy --steps 20        # show the first 20 moves the algorithm made

A puzzle is 81 characters: digits 1-9 for clues, 0 or . for empty cells (spaces and newlines are ignored).
"""
import argparse
import os
import sys

from sudoku import ALGORITHMS, clue_count, count_solutions, parse, pretty, run, to_string
from sudoku.generator import LEVELS, generate
from sudoku.samples import load_samples


def table(results):
    print(f"{'Algorithm':<34}{'Status':<12}{'Time (ms)':>11}{'Nodes':>12}{'Backtracks':>12}")
    for r in results:
        print(f"{ALGORITHMS[r.algorithm][0]:<34}{r.status:<12}{r.time_ms:>11.1f}{r.nodes:>12,}{r.backtracks:>12,}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sudoku solver with search algorithms", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle", nargs="?", help="81 characters, or the path of a text file")
    ap.add_argument("--sample", choices=[s["key"] for s in load_samples()], help="use a built-in sample puzzle")
    ap.add_argument("--generate", choices=list(LEVELS), metavar="LEVEL", help=f"print a new puzzle ({', '.join(LEVELS)})")
    ap.add_argument("--seed", type=int, help="random seed for --generate and annealing")
    ap.add_argument("-a", "--algorithm", default="propagation", choices=list(ALGORITHMS))
    ap.add_argument("--all", action="store_true", help="run every algorithm and compare them")
    ap.add_argument("--time-limit", type=float, default=10.0, help="seconds allowed per algorithm (default 10)")
    ap.add_argument("--steps", type=int, default=0, metavar="N", help="print the first N moves made by the algorithm")
    ap.add_argument("--list", action="store_true", help="list the algorithms")
    a = ap.parse_args(argv)

    if a.list:
        for key, (name, desc, _) in ALGORITHMS.items():
            print(f"{key:<12} {name}\n{'':<12} {desc}")
        return 0
    if a.generate:
        puzzle, _ = generate(a.generate, a.seed)
        print(pretty(puzzle) + f"\n\n{to_string(puzzle)}  ({clue_count(puzzle)} clues, unique solution)")
        return 0

    try:
        if a.sample:
            text = next(s["puzzle"] for s in load_samples() if s["key"] == a.sample)
        elif a.puzzle:
            text = open(a.puzzle, encoding="utf-8").read() if os.path.isfile(a.puzzle) else a.puzzle
        else:
            ap.print_help()
            return 2
        grid = parse(text)
        n = count_solutions(grid, 2)
        print(pretty(grid))
        print(f"\n{clue_count(grid)} clues.", {0: "This puzzle has NO solution.", 1: "Exactly one solution.", 2: "More than one solution."}[n])
        if a.all:
            results = [run(k, grid, a.time_limit, seed=a.seed or 0) for k in ALGORITHMS]
            print()
            table(results)
            best = next((r for r in results if r.solved), None)
            if best:
                print("\nSolution:\n" + pretty(best.solution))
            return 0
        r = run(a.algorithm, grid, a.time_limit, trace_limit=max(a.steps, 0), seed=a.seed or 0)
    except (ValueError, OSError) as e:
        print(f"Error: {e}")
        return 2

    print(f"\n{ALGORITHMS[a.algorithm][0]}: {r.status} in {r.time_ms:.1f} ms ({r.nodes:,} nodes, {r.backtracks:,} backtracks)")
    if r.solved:
        print("\n" + pretty(r.solution))
    elif r.status == "timeout":
        print(f"Stopped after {a.time_limit:g} s. Try another algorithm, for example: --algorithm dlx")
    elif r.status == "not_found":
        print("Annealing gave up. It is not guaranteed to succeed. Try another seed (--seed 1) or a complete algorithm.")
    for k, (cell, digit) in enumerate(r.events[:a.steps], 1):
        print(f"step {k:3d}: row {cell // 9 + 1}, column {cell % 9 + 1} -> {digit if digit else 'cleared'}")
    return 0 if r.solved else 1


if __name__ == "__main__":
    sys.exit(main())
