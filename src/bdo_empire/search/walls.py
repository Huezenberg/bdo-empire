"""Rules that the model was missing, found from its relaxed solution: see cut.h."""

import ctypes
import time

import highspy
import numpy as np

from bdo_empire.search.processor import LIBRARY

SLACK = 0.02  # walls missed by less than this aren't worth a rule


def add_walls(h, G, vars: dict, seconds: float, stop) -> int:
    """Strengthen `h`, a copy of the model, for up to `seconds`. Returns how many rules it got.

    Each is true of every real empire (a worker's road crosses the wall somewhere), so the proof
    stays a proof; it only cuts off the half-open roads that kept the bound far.
    """
    lib = ctypes.CDLL(str(LIBRARY))
    end = time.monotonic() + seconds
    n = h.getNumCol()
    relaxed = highspy.Highs()
    relaxed.setOptionValue("output_flag", False)
    relaxed.setOptionValue("threads", 1)
    relaxed.passModel(h.getModel())
    every = np.arange(n, dtype=np.int32)
    relaxed.changeColsIntegrality(n, every, np.array([highspy.HighsVarType.kContinuous] * n))

    nodes = list(G.node_indices())
    at = {i: k for k, i in enumerate(nodes)}
    near = [sorted({at[j] for j in (*G.predecessor_indices(i), *G.successor_indices(i))}) for i in nodes]
    adj0 = np.cumsum([0, *map(len, near)]).astype(np.int32)
    adj = np.array([j for row in near for j in row], np.int32)
    place = {(i, j): adj0[i] + k for i, row in enumerate(near) for k, j in enumerate(row)}
    back = np.array([place[j, i] for i, row in enumerate(near) for j in row], np.int32)
    can = {
        r: np.array([G[i]["transit_bounds"].get(r, 0) > 0 for i in nodes], np.uint8)
        for r in G.attrs["root_indices"]
    }
    columns = np.array([vars["x"][i].index for i in nodes])
    pairs = [(at[t], r, v.index) for (t, r), v in vars["x_t_r"].items() if r in can]
    room = np.zeros(lib.water() // 8 + 1)
    out, flow = np.zeros(len(nodes), np.int32), ctypes.c_double()

    def p(array):
        return ctypes.c_void_p(array.ctypes.data)

    known: set = set()
    while not stop() and time.monotonic() < end:
        relaxed.setOptionValue("time_limit", relaxed.getRunTime() + max(end - time.monotonic(), 0.5))
        relaxed.run()
        if relaxed.getModelStatus() != highspy.HighsModelStatus.kOptimal:
            break
        now = np.array(relaxed.getSolution().col_value)
        open_ = np.ascontiguousarray(now[columns])
        before = len(known)
        for t, r, column in pairs:
            need = float(now[column])
            if need < 1e-3:
                continue
            size = lib.wall(
                len(nodes), p(adj0), p(adj), p(back), p(open_), p(can[r]), t, at[r],
                ctypes.c_double(need), p(out), ctypes.byref(flow), p(room),
            )  # fmt: skip
            if not size or flow.value > need * (1 - SLACK) - 1e-3:
                continue
            rule = (column, *out[:size].tolist())
            if rule in known:
                continue
            known.add(rule)
            index = np.array([*columns[out[:size]], column], np.int32)
            values = np.array([1.0] * size + [-1.0])
            for model in (relaxed, h):
                model.addRow(0.0, highspy.kHighsInf, size + 1, index, values)
        if len(known) == before:
            break
    return len(known)
