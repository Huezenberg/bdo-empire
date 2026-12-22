"""Time the search: python scripts/bench_search.py nvidia|processador SECONDS MAP.npz [WALKERS [LANES]]

Needs only Python and numpy. tests/data has a real map of 300 CP. Every empire is counted again
in Python before it is printed.
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bdo_empire.search.hunt import hunt  # noqa: E402
from bdo_empire.search.pack import Best, Problem  # noqa: E402


def main(kind: str, seconds: str, path: str, walkers: str = "0", lanes: str = "0") -> None:
    problem = Problem.load(path)
    seed = int(time.time())
    many = int(walkers) or None
    if kind == "nvidia":
        from bdo_empire.search.nvidia import LANES, Engine

        engine = Engine(problem, seed, many, int(lanes) or LANES)
    else:
        from bdo_empire.search.processor import Engine

        engine = Engine(problem, seed, os.cpu_count() or 4, many)
    t = time.time()
    top = hunt(
        engine, float(seconds), seed=seed, found=lambda b: print(f"{time.time() - t:7.1f}s {b['score']:.4f}", flush=True)
    )
    print(engine.name, "|", engine.walkers, "walkers |", round(hunt.speed), "moves/s")
    print("counted again:", problem.check(Best.from_buffer_copy(top.tobytes())), "| search said:", top["score"])
    engine.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
