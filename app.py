"""Web app.   python app.py   then open http://127.0.0.1:5000"""
import argparse
import os

from flask import Flask, jsonify, render_template, request

from sudoku import ALGORITHMS, clue_count, conflicts, count_solutions, parse, run, to_string
from sudoku.generator import LEVELS, generate
from sudoku.samples import load_samples
from sudoku.solvers import SolverTimeout

TRACE_LIMIT = 40_000          # most animation steps sent to the browser
COMPARE_TIME = 2.0            # seconds each algorithm gets in "compare all"


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    def get_grid():
        data = request.get_json(silent=True) or {}
        return data, parse(data.get("puzzle", ""))

    @app.errorhandler(ValueError)
    def bad_value(e):
        return jsonify(error=str(e)), 400

    @app.errorhandler(KeyError)
    def bad_key(e):
        return jsonify(error=str(e.args[0]) if e.args else "Bad request"), 400

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/algorithms")
    def algorithms():
        return jsonify([{"key": k, "name": n, "description": d, "complete": k != "annealing"} for k, (n, d, _) in ALGORITHMS.items()])

    @app.get("/api/samples")
    def samples():
        return jsonify(load_samples())

    @app.post("/api/validate")
    def validate():
        _, grid = get_grid()
        bad = conflicts(grid)
        out = {"clues": clue_count(grid), "conflicts": bad, "solutions": None}
        if bad:
            out["message"] = "A digit repeats in a row, column or box."
        else:
            try:
                n = count_solutions(grid, 2, time_limit=3)
                out["solutions"] = n
                out["message"] = {0: "Valid so far, but this puzzle has no solution.", 1: "Valid puzzle with exactly one solution.",
                                  2: "Valid, but the puzzle has more than one solution."}[n]
            except SolverTimeout:
                out["message"] = "No rule is broken, but checking the number of solutions took too long."
        return jsonify(out)

    @app.post("/api/solve")
    def solve():
        data, grid = get_grid()
        limit = min(10.0, max(0.5, float(data.get("time_limit", 5))))
        res = run(data.get("algorithm", "propagation"), grid, limit, trace_limit=TRACE_LIMIT if data.get("trace") else 0,
                  seed=int(data.get("seed", 0)))
        return jsonify(res.to_dict(with_events=bool(data.get("trace"))))

    @app.post("/api/compare")
    def compare():
        _, grid = get_grid()
        return jsonify([run(k, grid, COMPARE_TIME).to_dict() | {"name": ALGORITHMS[k][0]} for k in ALGORITHMS])

    @app.post("/api/generate")
    def make():
        data = request.get_json(silent=True) or {}
        level = data.get("level", "medium")
        if level not in LEVELS:
            raise ValueError("Unknown level.")
        puzzle, solution = generate(level, data.get("seed"))
        return jsonify(puzzle=to_string(puzzle).replace(".", "0"), clues=clue_count(puzzle), level=level)

    return app


app = create_app()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 5000)))
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    print(f"Open http://{a.host}:{a.port} in your browser (Ctrl+C to stop)")
    app.run(host=a.host, port=a.port, debug=False, threaded=True)
