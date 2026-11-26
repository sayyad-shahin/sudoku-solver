"""The sample puzzles in puzzles/samples.json."""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "puzzles", "samples.json")


def load_samples():
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)
