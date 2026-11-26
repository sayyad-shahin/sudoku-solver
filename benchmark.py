"""Compare all algorithms on the sample puzzles.
   python benchmark.py [--time-limit 5] [--repeat 3] [--markdown]
"""
import argparse

from sudoku import ALGORITHMS, parse, run
from sudoku.samples import load_samples


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time-limit", type=float, default=5.0, help="seconds allowed per run")
    ap.add_argument("--repeat", type=int, default=3, help="runs per cell; the median time is reported")
    ap.add_argument("--markdown", action="store_true", help="print as a Markdown table")
    a = ap.parse_args()
    samples = load_samples()
    rows = []
    for key, (name, _, _) in ALGORITHMS.items():
        cells = []
        for s in samples:
            grid = parse(s["puzzle"])
            runs = [run(key, grid, a.time_limit, seed=i) for i in range(a.repeat)]
            runs.sort(key=lambda r: r.time_ms)
            r = runs[len(runs) // 2]
            if r.status == "solved":
                cells.append(f"{r.time_ms:,.1f} ms ({r.nodes:,})")
            else:
                cells.append({"timeout": f"> {a.time_limit:g} s", "not_found": "failed"}.get(r.status, r.status))
        rows.append((name, cells))
    header = ["Algorithm"] + [s["name"] for s in samples]
    if a.markdown:
        print("| " + " | ".join(header) + " |\n|" + "---|" * len(header))
        for name, cells in rows:
            print("| " + " | ".join([name] + cells) + " |")
    else:
        width = [max(len(header[0]), *(len(r[0]) for r in rows))] + [max(len(h), *(len(r[1][i]) for r in rows)) for i, h in enumerate(header[1:])]
        print("  ".join(h.ljust(w) for h, w in zip(header, width)))
        for name, cells in rows:
            print("  ".join(c.ljust(w) for c, w in zip([name] + cells, width)))
    print("\nEach cell: median time (nodes = values assigned during search). 'failed' = annealing gave up.")


if __name__ == "__main__":
    main()
