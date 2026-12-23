# empire_search.py
"""The guided journey's optimizer: three engines on the same problem, sharing the best empire.

1. The hunt (search/) tries many thousands of whole empires.
2. The polish frees a piece of the map at a time and has HiGHS solve that piece exactly.
3. HiGHS on the whole map proves how far the best empire can still be from the perfect one.

Whatever the first engine finds goes through the exact model before it counts, so its
precision never reaches the result.
"""

import math
import os
import random
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock, Thread

import numpy as np
from highspy import Highs, HighsModelStatus

from bdo_empire.optimize_highspy import (
    ANCADO_INNER_HARBOR_KEY,
    ANCADO_PATHS,
    SUPER_ROOT,
    goal_weights,
    resolve_item_goals,
)
from bdo_empire.solver_highspy import SolverController

HUNT_SHARE = 0.3  # of the time, before the exact engines start
WALL_SHARE = 0.1  # of the proof's time, to strengthen the model
PIECE_SECONDS = 20.0
GRACE = 2.0  # seconds after the end; HiGHS can take much longer than that to notice it
LEAST = 1e-4  # millions of silver a day: a better empire by less than this is the same one


@dataclass
class Top:
    """The best empire so far: every variable of the exact model."""

    on_improve: Callable[[float], None] | None = None
    news: Callable[..., None] = lambda **_: None
    prizes: tuple[np.ndarray, ...] | None = None  # column, prize and true silver of each pair
    value: float = -np.inf
    columns: np.ndarray | None = None
    lock: Lock = field(default_factory=Lock)

    def offer(self, value: float, columns: np.ndarray) -> bool:
        with self.lock:
            if value <= self.value + LEAST:
                return False
            self.value, self.columns = value, columns
        if self.on_improve:
            self.on_improve(value)
        if self.prizes:
            at, *worth = self.prizes
            self.news(ponto=(value, *(float(np.round(columns[at]) @ w) / 1e6 for w in worth)))
        return True


def _copy(model: Highs) -> Highs:
    h = Highs()
    h.setOptionValue("output_flag", False)
    h.passModel(model.getModel())
    return h


def _choices(vars: dict) -> tuple[dict, dict]:
    """Column of each node and of each (worker node, town): the rest of the model follows them."""
    return (
        {i: v.index for i, v in vars["x"].items()},
        {k: v.index for k, v in vars["x_t_r"].items()},
    )


def _set(h: Highs, columns, low, high) -> None:
    h.changeColsBounds(len(columns), columns, low, high)


def settle(model: Highs, vars: dict, pairs: set, nodes: set) -> tuple[float, np.ndarray] | None:
    """An empire's worth and variables by the exact model, or None if the model refuses it."""
    x, xtr = _choices(vars)
    h = _copy(model)
    columns = np.array([*x.values(), *xtr.values()], np.int32)
    values = np.array([i in nodes for i in x] + [k in pairs for k in xtr], np.float64)
    _set(h, columns, values, values)
    h.setOptionValue("time_limit", 60.0)
    h.run()
    if h.getModelStatus() != HighsModelStatus.kOptimal:
        return None
    return h.getObjectiveValue(), np.array(h.getSolution().col_value)


def ways_out_of_ancado(G) -> list[list[int]]:
    """The cheapest whole road through each of ANCADO_PATHS, by the model's own rule of neighbors."""
    at = G.attrs["node_key_by_index"].inv
    ancado = at[ANCADO_INNER_HARBOR_KEY]
    ends = {*G.attrs["root_indices"], *G.attrs["terminals"]}
    ways = []
    for path in ANCADO_PATHS:
        h = Highs()
        h.setOptionValue("output_flag", False)
        x = {i: h.addBinary() for i in G.node_indices() if i not in G.attrs["terminals"]}
        for i, v in x.items():
            near = {*G.predecessor_indices(i), *G.successor_indices(i)} & x.keys()
            h.addConstr(h.qsum(x[j] for j in near) >= (1 if i in ends else 2) * v)
        for i in (ancado, *(at[k] for k in path)):
            h.addConstr(x[i] == 1)
        h.minimize(h.qsum(G[i]["need_exploration_point"] * v for i, v in x.items()))
        ways.append([i for i, v in x.items() if i != ancado and h.variableValue(v) > 0.5])
    return ways


def make_problem(G, config: dict):
    """The hunt's tables, or None when it can't follow this map and only HiGHS should run."""
    from bdo_empire.search.pack import Problem, TooBig

    if any(G[i].get("is_super_terminal") or G[i]["waypoint_key"] == SUPER_ROOT for i in G.node_indices()):
        return None
    if G.attrs.get("base_farm_counts") or (G.attrs["num_farm_fences"] and G.attrs["farm_fence_value"]):
        return None
    goals = resolve_item_goals(G, config)
    at = G.attrs["node_key_by_index"].inv
    try:
        return Problem(
            G,
            config["budget"],
            goals,
            goal_weights(goals, config),
            at[ANCADO_INNER_HARBOR_KEY],
            ways_out_of_ancado(G),
        )
    except TooBig:
        return None


def size(problem) -> dict:
    """How big the choice is: each node goes to one of its towns or to none, before the CP limit."""
    towns = Counter(t for t, _ in problem.pairs)
    return {
        "possiveis": sum(math.log10(1 + n) for n in towns.values()),  # as a power of ten
        "mapa": [len(towns), len({r for _, r in problem.pairs})],
    }


def _hunt(problem, model, vars, top: Top, seconds: float, cores: int, stop) -> None:
    from bdo_empire.search.hunt import hunt
    from bdo_empire.search.pack import Best
    from bdo_empire.search.processor import Engine

    def found(raw):
        best = Best.from_buffer_copy(raw.tobytes())
        pairs, nodes = problem.answer(best)
        exact = settle(model, vars, set(pairs), set(nodes))
        if exact is None:
            print(f"O modelo exato recusou um império da busca ({best.score:.3f})")
        else:
            top.offer(*exact)

    try:
        engine = Engine(problem, random.getrandbits(31), cores)
    except OSError as e:
        print(f"A busca não abriu ({e}).")
        return
    try:
        hunt(
            engine, seconds, stop, found,
            seed=random.getrandbits(31), moved=lambda n: top.news(testadas=n),
        )  # fmt: skip
        print(f"Busca: {hunt.speed:,.0f} tentativas por segundo")
    finally:
        engine.close()


def _polish(G, model: Highs, vars: dict, top: Top, end: float, stop, big: int) -> None:
    """Free one to three pieces of the map, keep the rest as in the best empire, solve exactly."""
    h = _copy(model)
    h.setOptionValue("threads", 1)
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_abs_gap", LEAST)
    h.enableCallbacks()
    h.cbMipInterrupt.subscribe(lambda e: e.interrupt() if stop() else None)
    x, xtr = _choices(vars)
    columns = np.array([*x.values(), *xtr.values()], np.int32)
    spots = list(x)
    dice = random.Random()
    while time.monotonic() < end and not stop():
        with top.lock:
            value, now = top.value, top.columns
        free: set[int] = set()
        pieces = dice.choice((1, 2, 2, 3))
        for _ in range(pieces):
            line = [dice.choice(spots)]
            seen = set(line)
            for i in line:
                if len(seen) >= big / pieces:
                    break
                for j in (*G.successor_indices(i), *G.predecessor_indices(i)):
                    if j not in seen:
                        seen.add(j)
                        line.append(j)
            free |= seen
        kept = np.round(now[columns])
        loose = np.array([i in free for i in x] + [t in free for t, _ in xtr])
        _set(h, columns, np.where(loose, 0.0, kept), np.where(loose, 1.0, kept))
        h.clearSolver()
        h.setSolution(len(columns), columns, kept)
        # HiGHS counts the time of every run together
        h.setOptionValue("time_limit", h.getRunTime() + min(PIECE_SECONDS, max(end - time.monotonic(), 1.0)))
        t = time.monotonic()
        h.run()
        took = time.monotonic() - t
        top.news(trecho=1)
        info = h.getInfo()
        if info.primal_solution_status == 2 and info.objective_function_value > value:
            top.offer(info.objective_function_value, np.array(h.getSolution().col_value))
        if took < PIECE_SECONDS / 5:
            big = min(int(big * 1.1) + 1, len(spots))
        elif took > PIECE_SECONDS * 0.75:
            big = max(int(big * 0.85), 40)


def _prove(G, model: Highs, vars: dict, top: Top, seconds: float, stop, out: dict) -> None:
    """HiGHS on the whole map, given the others' empires as they come."""
    from bdo_empire.search.walls import add_walls

    began = time.monotonic()
    h = _copy(model)
    h.setOptionValue("threads", 1)
    try:
        print(f"Regras a mais para a prova: {add_walls(h, G, vars, seconds * WALL_SHARE, stop)}")
    except OSError as e:
        print(f"A prova seguiu sem as regras a mais ({e}).")
    h.setOptionValue("time_limit", max(seconds - (time.monotonic() - began), 1.0))
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_abs_gap", LEAST)
    given = top.value
    if top.columns is not None:
        n = len(top.columns)
        h.setSolution(n, np.arange(n, dtype=np.int32), top.columns)

    def improving(e):
        top.offer(float(e.data_out.objective_function_value), np.array(e.data_out.mip_solution))

    def share(e):
        nonlocal given
        with top.lock:
            value, columns = top.value, top.columns
        if value > given and value > e.data_out.mip_primal_bound:
            given = value
            e.data_in.setSolution(columns)

    def watch(e):
        if e.data_out.mip_dual_bound < out["limite"]:
            out["limite"] = e.data_out.mip_dual_bound
            top.news(limite=out["limite"])
        if stop():
            e.interrupt()

    h.enableCallbacks()
    h.cbMipInterrupt.subscribe(watch)
    h.cbMipImprovingSolution.subscribe(improving)
    h.cbMipUserSolution.subscribe(share)
    h.run()
    info = h.getInfo()
    out["limite"] = min(out["limite"], info.mip_dual_bound)
    out["provado"] = h.getModelStatus() == HighsModelStatus.kOptimal
    if info.primal_solution_status == 2:
        top.offer(info.objective_function_value, np.array(h.getSolution().col_value))


def search(G, model: Highs, vars: dict, config: dict, controller: SolverController) -> tuple[Highs, dict]:
    """The model holding the best empire found, and {"limite", "provado"}.

    `limite` is what no empire can beat, by HiGHS.
    """
    began = time.monotonic()
    seconds = float(config["solver"]["time_limit"])
    end = began + seconds
    top = Top(config.get("on_improve"))
    goals = resolve_item_goals(G, config)
    worth = sum(goal_weights(goals, config).values())  # of all goals together
    out = {"limite": np.inf, "provado": False, "metas": worth}
    stop = controller.is_interrupted
    cores = max((os.cpu_count() or 2) - 1, 1)

    problem = make_problem(G, config)
    top.news = config.get("on_news") or top.news
    silver = config.get("silver") or {}
    pairs = [
        (v.index, prize, silver.get((G[t]["waypoint_key"], G[r]["region_key"]), prize))
        for (t, r), v in vars["x_t_r"].items()
        for prize in [G[t].get("prizes", {}).get(r, 0.0)]
    ]
    if pairs:
        at, *worth_ = zip(*pairs, strict=True)
        top.prizes = np.array(at, np.int32), *(np.array(w, np.float64) for w in worth_)
    top.news(comeco=True, metas=worth, **(size(problem) if problem else {}))
    if problem:
        _hunt(problem, model, vars, top, seconds * HUNT_SHARE, cores, stop)
    done = SolverController()  # the proof has nothing left to look for

    def halt():
        return stop() or done.is_interrupted()

    left = end - time.monotonic()
    helpers = []
    if left > 2 and not stop():
        def prove():
            _prove(G, model, vars, top, left, stop, out)
            if out["provado"]:
                done.stop()

        prover = Thread(target=prove, daemon=True)
        prover.start()
        while top.columns is None and prover.is_alive():
            time.sleep(0.2)  # nothing to polish yet
        polishers = [
            Thread(target=_polish, args=(G, model, vars, top, end, halt, 100 + 40 * (k % 8)), daemon=True)
            for k in range(max(cores - 1, 1) if top.columns is not None else 0)
        ]
        for t in polishers:
            t.start()
        helpers = [*polishers, prover]
    while any(t.is_alive() for t in helpers) and time.monotonic() < end + GRACE:
        time.sleep(0.1)
    top.on_improve = None
    top.news = lambda **_: None  # who is late speaks to nobody
    done.stop()
    out = dict(out)

    final = model
    final.setOptionValue("output_flag", False)
    with top.lock:
        best = top.columns
    if best is not None:
        n = len(best)
        x, xtr = _choices(vars)
        columns = np.array([*x.values(), *xtr.values()], np.int32)
        kept = np.round(best[columns])
        _set(final, columns, kept, kept)
        final.setSolution(n, np.arange(n, dtype=np.int32), best)
        final.setOptionValue("time_limit", 60.0)
        final.run()
    return final, out
