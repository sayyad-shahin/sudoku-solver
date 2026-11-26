# 🧩 Sudoku Solver: Search Algorithms

Solve Sudoku with **six different search algorithms**, watch each one think **step by step**, and see how their speed compares. It is a hands-on way to learn why smarter search matters.

It comes as a **web app**, a **command-line solver** and a **benchmark script**. The solver code uses only the Python standard library. The web app uses Flask.

## Features
- **Six algorithms** with the same statistics (time, nodes, backtracks) so you can compare them fairly
- **Animated visualization**: replay every move and every undo an algorithm makes, with a speed slider, pause and skip
- **Compare all** button: runs every algorithm on your puzzle and shows a bar chart
- Enter your own puzzle by typing or pasting 81 characters, with live highlighting of rule violations
- **Puzzle generator** with 4 difficulty levels. Every puzzle has exactly one solution
- **Check** button: tells you whether a puzzle has no, one, or several solutions
- Sample puzzles, including the famous "hardest Sudoku" and a puzzle built to defeat brute force
- Light and dark theme, keyboard navigation (arrow keys, digits, Backspace), works on phones
- 27 tests, including one that replays every algorithm's moves to prove the animation data is correct

## The algorithms

| Key | Algorithm | Idea | Complete? |
|---|---|---|---|
| `naive` | Backtracking | Depth-first search. Fill cells in order, try digits 1 to 9, undo when stuck. | Yes |
| `mrv` | Backtracking + MRV | Always branch on the cell with the **fewest legal digits** (Minimum Remaining Values). Fails early. | Yes |
| `forward` | Forward checking + MRV | Keeps every cell's candidate list up to date. A branch is dropped the moment a cell has no candidates. | Yes |
| `propagation` | Constraint propagation + search | After each guess, applies **naked singles** and **hidden singles** until nothing new follows, then branches on MRV. | Yes |
| `dlx` | Dancing Links (Algorithm X) | Knuth's exact cover search on 324 constraints. Linked lists make undoing a choice almost free. | Yes |
| `annealing` | Simulated annealing | **Local search**: fill each box, then swap digits to reduce row/column conflicts. Sometimes accepts a worse move, less often as it "cools". | **No**: can fail, can't prove "no solution" |

**What the statistics mean**
- **Nodes**: how many values were put into cells while searching, including values forced by inference. (For annealing it counts iterations.)
- **Backtracks**: how many of those placements were undone.

## Quick start

Requires Python 3.9 or newer.

```bash
# 1. (optional) create a virtual environment
py -m venv .venv
.venv\Scripts\activate           # Windows
# source .venv/bin/activate        # macOS / Linux

# 2. install Flask (only needed for the web app)
pip install -r requirements.txt

# 3. start the web app
python app.py
```
Open **http://127.0.0.1:5000**. On Windows, use `py` instead of `python` if `python` doesn't work.

### Using the web app
1. Pick a sample, generate a puzzle, or type one in. Click a cell and press 1 to 9. Backspace clears.
2. Choose an algorithm. **Solve** gives the answer instantly. **Visualize** replays the search.
3. **Compare all** runs every algorithm (2 seconds each at most) on the same puzzle.
4. Try the **Anti brute force** sample with *Backtracking (naive)*. It runs out of time, while Dancing Links or propagation finishes in about a millisecond.

### Command line
```bash
python solve.py --sample easy                         # solve with the default algorithm
python solve.py --sample inkala --all                 # compare all algorithms
python solve.py 530070000600195000098000060800060003400803001700020006060000280000419005000080079 -a dlx
python solve.py puzzle.txt --algorithm mrv --steps 20 # show the first 20 moves
python solve.py --generate hard                       # print a new puzzle
python solve.py --list                                # describe the algorithms
python benchmark.py --markdown                        # table of all algorithms on all samples
```
A puzzle is 81 characters: `1`-`9` for clues, `0` or `.` for empty cells. Spaces and newlines are ignored, so you can paste a grid copied from a website or from this program's output.

## Benchmark

`python benchmark.py --time-limit 4 --repeat 3 --markdown` on a small, slow single-core machine (your numbers will differ, but the pattern holds). Each cell shows the median time and, in brackets, the number of nodes:

| Algorithm | Easy | Medium | Hard | 17 clues | Arto Inkala (2012) | Anti brute force |
|---|---|---|---|---|---|---|
| Backtracking (naive) | 4.7 ms (4,208) | 0.1 ms (202) | 11.8 ms (10,585) | > 4 s | 41.6 ms (49,558) | > 4 s |
| Backtracking + MRV | 0.1 ms (51) | 0.1 ms (47) | 0.2 ms (96) | 1.9 ms (718) | 31.9 ms (13,810) | 135.4 ms (58,233) |
| Forward checking + MRV | 0.2 ms (51) | 0.2 ms (47) | 0.4 ms (84) | 1.5 ms (481) | 26.4 ms (10,101) | 119.7 ms (45,267) |
| Constraint propagation + search | 0.7 ms (51) | 0.7 ms (47) | 0.7 ms (54) | 1.4 ms (149) | 9.2 ms (1,847) | 0.8 ms (64) |
| Dancing Links (Algorithm X) | 0.9 ms (51) | 0.8 ms (47) | 0.9 ms (54) | 1.7 ms (127) | 10.9 ms (2,080) | 1.0 ms (64) |
| Simulated annealing | 46.9 ms (19,072) | 205.7 ms (105,833) | 541.1 ms (255,498) | failed | failed | failed |

**What to notice**
- Smarter search explores far fewer nodes: on Arto Inkala's puzzle, naive search places 49,558 values, while propagation needs 1,847.
- Naive backtracking is fine on easy puzzles but can fall apart on puzzles that start with empty rows.
- Annealing is a good lesson in **incomplete** search: it solves easy and medium puzzles and fails on hard ones.
- **Nodes and time are not the same thing.** Propagation does more work per node but needs far fewer nodes.
- The generator's "hard" and "expert" levels mean *fewer clues*, not necessarily *harder to search*. Clue count and difficulty are only loosely related.

## Web API

| Endpoint | Description |
|---|---|
| `GET /api/algorithms`, `GET /api/samples` | Lists |
| `POST /api/solve` | `{"puzzle": "...", "algorithm": "dlx", "trace": true, "time_limit": 5}` returns the solution, statistics and, with `trace`, the list of moves `[cell, digit]` (digit 0 = cleared) |
| `POST /api/compare` | `{"puzzle": "..."}` runs every algorithm |
| `POST /api/validate` | `{"puzzle": "..."}` returns rule violations and whether there are 0, 1 or 2+ solutions |
| `POST /api/generate` | `{"level": "hard"}` returns a new puzzle |
| `GET /api/health` | Health check |

Errors return HTTP 400 with `{"error": "..."}`.

## Use the solvers in your own code
```python
from sudoku import parse, run, pretty

grid = parse("530070000600195000098000060800060003400803001700020006060000280000419005000080079")
result = run("dlx", grid, time_limit=5)
print(result.status, result.nodes, result.backtracks, f"{result.time_ms:.1f} ms")
print(pretty(result.solution))
```

## Tests
```bash
python -m unittest discover -s tests -v
```
Highlights: every complete algorithm solves every sample and they all agree; unsolvable puzzles are reported as such; time limits are respected; generated puzzles always have exactly one solution; replaying each algorithm's recorded moves rebuilds the final solution and never touches a clue; and the web API handles bad input.

## Project structure
```
sudoku-solver/
├── app.py                 # web app (Flask)
├── solve.py               # command-line solver
├── benchmark.py           # compare algorithms on the samples
├── sudoku/
│   ├── board.py           # board layout, parsing, validation, printing
│   ├── solvers.py         # the six algorithms + runner
│   ├── generator.py       # puzzle generator (unique solutions)
│   └── samples.py
├── puzzles/samples.json   # sample puzzles
├── templates/ static/     # web interface
├── tests/
├── requirements.txt
└── LICENSE
```

## Ideas to extend
- Add more techniques: naked pairs, X-wing, or a genetic algorithm
- Rate difficulty by which human techniques are needed
- Support 16x16 boards or Killer Sudoku
- Show the candidate digits (pencil marks) while animating
- Solve from a photo using OCR

## License
MIT. See [LICENSE](LICENSE).
