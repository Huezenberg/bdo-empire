"""The search itself: rounds of cooling, where the best walkers multiply.

A round heats the walkers up and cools them slowly. The first one starts from empty maps.
After each, half of every village restarts from the better half, reheated just enough
to undo part of the empire. Villages don't mix, so that one good idea doesn't take over early.
"""

import time

import numpy as np

HOT, COLD = 1e5, 100.0  # millions of silver, the objective's unit
REHEAT = 1e3, 3e4
VILLAGE = 16
SLICE = 0.25  # seconds between looks at the clock and at the stop button


def hunt(engine, seconds, stop=lambda: False, found=lambda best: None, first=0.25, each=0.12, seed=0, moved=lambda n: None):
    """Search for `seconds`; found(best) hears of each better empire. Returns the best one.

    moved(n) hears how many changes were tried so far: each one is an empire that was weighed.
    """
    dice = np.random.default_rng(seed)
    many = engine.walkers
    began = time.monotonic()
    end = began + seconds
    top = None
    engine.run(4, np.full(many, HOT), np.full(many, HOT))  # the first call pays for the start-up
    t = time.monotonic()
    engine.run(8, np.full(many, HOT), np.full(many, HOT))
    speed = 8 / max(time.monotonic() - t, 1e-4)
    moves = 0
    hot, cold = np.full(many, HOT), np.full(many, COLD)
    length = seconds * first
    while time.monotonic() < end and not stop():
        t0 = time.monotonic()
        length = min(length, max(end - t0, 1.0))
        done = 0.0
        while done < 1 and time.monotonic() < end and not stop():
            steps = max(1, int(speed * SLICE))
            t = time.monotonic()
            share = min(max(SLICE / length, 1e-4), 1 - done)
            engine.run(steps, hot * (cold / hot) ** done, hot * (cold / hot) ** (done + share))
            took = time.monotonic() - t
            speed = 0.5 * speed + 0.5 * steps / max(took, 1e-4)
            moves += steps * many
            moved(moves)
            done = max(done + share, (time.monotonic() - t0) / length)
        round_ = engine.bests()
        k = int(round_["score"].argmax())
        if top is None or round_["score"][k] > top["score"]:
            top = round_[k].copy()
            found(top)
        # the better half of each village, and its copies
        parents = np.arange(many)
        order = dice.permutation(many) if many <= VILLAGE else np.arange(many)
        for a in range(0, many, VILLAGE):
            village = order[a : a + VILLAGE]
            ranked = village[np.argsort(-round_["score"][village])]
            half = len(ranked) // 2
            parents[ranked[len(ranked) - half :]] = ranked[:half]
        engine.follow(parents)
        hot = np.exp(dice.uniform(*np.log(REHEAT), many))
        cold = np.minimum(hot / 5, COLD)
        length = seconds * each
    hunt.speed = moves / max(time.monotonic() - began, 1e-9)
    return top
