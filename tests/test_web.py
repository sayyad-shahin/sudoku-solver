import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app
from sudoku import parse, is_solved
from sudoku.samples import load_samples

EASY = next(s["puzzle"] for s in load_samples() if s["key"] == "easy")


class TestWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = create_app().test_client()

    def post(self, url, **body):
        return self.c.post(url, json=body)

    def test_pages_and_lists(self):
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.get("/api/health").get_json()["status"], "ok")
        algos = self.c.get("/api/algorithms").get_json()
        self.assertEqual(len(algos), 6); self.assertFalse([a for a in algos if a["key"] == "annealing"][0]["complete"])
        self.assertEqual(len(self.c.get("/api/samples").get_json()), 6)
        for path in ("/static/app.js", "/static/style.css"):
            self.assertEqual(self.c.get(path).status_code, 200)

    def test_solve_every_algorithm(self):
        for a in ("naive", "mrv", "forward", "propagation", "dlx", "annealing"):
            d = self.post("/api/solve", puzzle=EASY, algorithm=a).get_json()
            self.assertTrue(d["solved"], a); self.assertTrue(is_solved(parse(d["solution"])))
            self.assertNotIn("events", d)

    def test_solve_with_trace(self):
        d = self.post("/api/solve", puzzle=EASY, algorithm="dlx", trace=True).get_json()
        self.assertGreater(len(d["events"]), 40); self.assertFalse(d["truncated"])

    def test_timeout_and_unsolvable(self):
        hard = next(s["puzzle"] for s in load_samples() if s["key"] == "anti_brute")
        d = self.post("/api/solve", puzzle=hard, algorithm="naive", time_limit=0.5).get_json()
        self.assertEqual(d["status"], "timeout")
        d = self.post("/api/solve", puzzle="123456780" + "000000009" + "0" * 63, algorithm="propagation").get_json()
        self.assertEqual(d["status"], "no_solution")

    def test_bad_input(self):
        for body in ({"puzzle": "123"}, {"puzzle": EASY, "algorithm": "magic"}, {"puzzle": "5" + "0" * 7 + "5" + "0" * 72},
                     {}, {"puzzle": "x" * 81}):
            r = self.post("/api/solve", **body)
            self.assertEqual(r.status_code, 400, body); self.assertIn("error", r.get_json())

    def test_validate(self):
        d = self.post("/api/validate", puzzle=EASY).get_json()
        self.assertEqual((d["solutions"], d["conflicts"], d["clues"]), (1, [], 30))
        d = self.post("/api/validate", puzzle="5" + "0" * 7 + "5" + "0" * 72).get_json()
        self.assertEqual(d["conflicts"], [0, 8]); self.assertIsNone(d["solutions"])
        self.assertEqual(self.post("/api/validate", puzzle="0" * 81).get_json()["solutions"], 2)

    def test_generate(self):
        d = self.post("/api/generate", level="hard").get_json()
        self.assertEqual(len(d["puzzle"]), 81); self.assertEqual(self.post("/api/validate", puzzle=d["puzzle"]).get_json()["solutions"], 1)
        self.assertEqual(self.post("/api/generate", level="nope").status_code, 400)

    def test_compare(self):
        d = self.post("/api/compare", puzzle=EASY).get_json()
        self.assertEqual(len(d), 6); self.assertTrue(all(r["name"] for r in d)); self.assertTrue(all(r["solved"] for r in d))


if __name__ == "__main__":
    unittest.main()
