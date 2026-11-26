import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sudoku import ALGORITHMS, clue_count, conflicts, count_solutions, is_solved, parse, pretty, run, to_string
from sudoku.board import PEERS
from sudoku.generator import LEVELS, generate
from sudoku.samples import load_samples

SAMPLES = {s["key"]: parse(s["puzzle"]) for s in load_samples()}
COMPLETE = [k for k in ALGORITHMS if k != "annealing"]
EASY = SAMPLES["easy"]
UNSOLVABLE = parse("123456780" + "000000009" + "0" * 63)    # the empty cell in row 1 needs a 9, but column 9 already has one


class TestBoard(unittest.TestCase):
    def test_parse_formats(self):
        flat = to_string(EASY)
        self.assertEqual(parse(flat.replace(".", "0")), EASY)
        self.assertEqual(parse(pretty(EASY)), EASY)                        # the pretty-printed grid can be read back
        self.assertEqual(parse(" ".join(flat[i:i + 9] for i in range(0, 81, 9))), EASY)

    def test_parse_errors(self):
        for bad in ("123", "1" * 82, "x" * 81, ""):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_structure(self):
        self.assertTrue(all(len(p) == 20 for p in PEERS))

    def test_conflicts(self):
        g = [0] * 81; g[0] = g[8] = 5
        self.assertEqual(conflicts(g), [0, 8]); self.assertEqual(conflicts(EASY), [])
        g = [0] * 81; g[0] = g[10] = 7                                       # same box
        self.assertEqual(conflicts(g), [0, 10])


class TestSolvers(unittest.TestCase):
    def test_all_complete_algorithms_solve_samples_and_agree(self):
        for key, grid in SAMPLES.items():
            solutions = set()
            for name in COMPLETE:
                r = run(name, grid, time_limit=1 if name == "naive" else 5)
                if name == "naive" and r.status == "timeout":
                    continue                                                  # naive search is expected to struggle on a few puzzles
                self.assertEqual(r.status, "solved", f"{name} on {key}")
                self.assertTrue(is_solved(r.solution))
                self.assertTrue(all(not g or g == s for g, s in zip(grid, r.solution)))
                solutions.add(tuple(r.solution))
            self.assertEqual(len(solutions), 1, key)

    def test_annealing_solves_easy_puzzles(self):
        self.assertTrue(run("annealing", EASY, time_limit=5).solved)
        self.assertTrue(run("annealing", SAMPLES["medium"], time_limit=5).solved)

    def test_annealing_may_give_up_but_never_lies(self):
        r = run("annealing", SAMPLES["inkala"], time_limit=5)
        self.assertIn(r.status, ("solved", "not_found"))
        if r.solved:
            self.assertTrue(is_solved(r.solution))

    def test_unsolvable_puzzle_is_detected(self):
        self.assertEqual(conflicts(UNSOLVABLE), [])
        for name in COMPLETE:
            self.assertEqual(run(name, UNSOLVABLE, time_limit=5).status, "no_solution", name)

    def test_conflicting_clues_rejected(self):
        g = list(EASY); g[2] = 5                                              # a second 5 in the first row
        for name in ALGORITHMS:
            with self.assertRaises(ValueError):
                run(name, g)

    def test_unknown_algorithm(self):
        with self.assertRaises(KeyError):
            run("magic", EASY)

    def test_time_limit_is_respected(self):
        r = run("naive", SAMPLES["anti_brute"], time_limit=0.1)
        self.assertEqual(r.status, "timeout"); self.assertLess(r.time_ms, 1500)

    def test_smarter_search_explores_less(self):
        g = SAMPLES["inkala"]
        nodes = {k: run(k, g, time_limit=10).nodes for k in ("naive", "mrv", "forward", "propagation")}
        self.assertGreater(nodes["naive"], nodes["mrv"]); self.assertGreater(nodes["mrv"], nodes["forward"])
        self.assertGreater(nodes["forward"], nodes["propagation"])

    def test_empty_and_full_boards(self):
        full = run("propagation", EASY).solution
        for name in COMPLETE:
            self.assertEqual(run(name, full).solution, full)                  # already solved
            self.assertTrue(run(name, [0] * 81, time_limit=5).solved, name)    # empty board: any valid grid

    def test_result_dict(self):
        d = run("dlx", EASY, trace_limit=10).to_dict(with_events=True)
        self.assertTrue(d["solved"]); self.assertEqual(len(d["solution"]), 81); self.assertEqual(len(d["events"]), 10)
        self.assertTrue(d["truncated"])


class TestTraces(unittest.TestCase):
    def replay(self, grid, events):
        g = list(grid)
        for cell, digit in events:
            g[cell] = digit
        return g

    def test_replaying_events_rebuilds_the_solution(self):
        for key in ("easy", "inkala", "seventeen"):
            grid = SAMPLES[key]
            for name in ALGORITHMS:
                r = run(name, grid, time_limit=1 if name == "naive" else 5, trace_limit=10_000_000)
                if not r.solved:
                    continue
                self.assertFalse(r.truncated)
                self.assertEqual(self.replay(grid, r.events), r.solution, f"{name} on {key}")
                for cell, _ in r.events:
                    self.assertEqual(grid[cell], 0, f"{name} changed a clue")


class TestCountAndGenerate(unittest.TestCase):
    def test_count_solutions(self):
        self.assertEqual(count_solutions([0] * 81, 2), 2)
        self.assertEqual(count_solutions(EASY), 1)
        self.assertEqual(count_solutions(UNSOLVABLE), 0)
        self.assertEqual(count_solutions(parse("4.....8.5.3..........7......2.....6.....8.4......1.......6.3.7.5..2.....1.4......")), 1)

    def test_generator_makes_unique_puzzles(self):
        for level, (lo, hi) in LEVELS.items():
            puzzle, solution = generate(level, seed=3)
            self.assertTrue(is_solved(solution))
            self.assertEqual(count_solutions(puzzle, 2), 1, level)
            self.assertTrue(all(not p or p == s for p, s in zip(puzzle, solution)))
            self.assertLessEqual(clue_count(puzzle), hi + 2)
            self.assertGreater(clue_count(puzzle), 16)

    def test_generator_is_repeatable_and_levels_differ(self):
        self.assertEqual(generate("hard", seed=9), generate("hard", seed=9))
        self.assertGreater(clue_count(generate("easy", seed=1)[0]), clue_count(generate("expert", seed=1)[0]))
        with self.assertRaises(ValueError):
            generate("impossible")

    def test_all_samples_are_proper_puzzles(self):
        for key, g in SAMPLES.items():
            self.assertEqual(count_solutions(g), 1, key)


if __name__ == "__main__":
    unittest.main()
