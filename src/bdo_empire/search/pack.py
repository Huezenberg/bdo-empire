"""The empire problem as the flat tables that walk.h reads, and its answers back as an empire."""

import ctypes

import numpy as np

MAXM, MAXE, MAXH = 700, 1800, 420  # as in sweep.h
MAXN, MAXT, MAXR, MAXG, MAXY, NEAR, WAY = 1100, 760, 40, 256, 8, 16, 24
NAMES = (
    "adj0", "adj", "cost", "allow", "tnode", "rnode", "rub", "rcost", "pt", "pairat",
    "prize", "yitem", "yqty", "target", "weight", "near", "thru", "radj0", "radj", "hook",
)  # fmt: skip


class TooBig(Exception):
    """The map doesn't fit the search's tables: leave it to HiGHS."""


class Head(ctypes.Structure):
    _fields_ = [(k, ctypes.c_int) for k in ("n", "m", "t", "r", "g", "budget", "ancado")] + [
        ("nset", ctypes.c_int * 3),
        ("set", (ctypes.c_int * WAY) * 3),
    ]


class Best(ctypes.Structure):
    _fields_ = [
        ("score", ctypes.c_double),
        ("cp", ctypes.c_int),
        ("count", ctypes.c_int),
        ("pair", ctypes.c_short * MAXT),
        ("use", ctypes.c_ubyte * MAXN),
    ]


class Problem:
    """head and tables (dict of arrays), plus nodes, terminals, towns and pairs by position.

    `ways` are the sets of nodes that let Ancado lodge workers.
    """

    def __init__(self, G, budget, goals, weights, ancado, ways):
        ends = [i for i in G.node_indices() if G[i].get("prizes")]
        # the nodes that roads can cross come first
        self.nodes = nodes = [i for i in G.node_indices() if not G[i].get("prizes")] + ends
        m = len(nodes) - len(ends)
        at = {i: k for k, i in enumerate(nodes)}
        self.terminals = terminals = [t for t in G.attrs["terminals"] if G[t]["prizes"]]
        self.towns = towns = list(G.attrs["root_indices"])
        town_at = {r: k for k, r in enumerate(towns)}
        items = list(goals)
        biggest = max(G[r]["ub"] for r in towns)
        costs = [int(G[i]["need_exploration_point"]) for i in nodes]
        if (
            len(nodes) > MAXN or len(terminals) > MAXT or len(towns) > MAXR
            or len(items) > MAXG or biggest > 63 or max(costs) > 3 or max(map(len, ways)) > WAY
        ):  # fmt: skip
            raise TooBig

        adj = [sorted({at[j] for j in (*G.predecessor_indices(i), *G.successor_indices(i))}) for i in nodes]
        inner = [[j for j in row if j < m] for row in adj[:m]]
        hooks = [[j for j in row if j < m] for row in adj[m:]]
        if (
            m > MAXM or len(terminals) > MAXH or sum(map(len, inner)) > MAXE or any(len(h) != 1 for h in hooks)
            or min(costs[m:], default=1) < 1 or len(towns) > 32
        ):  # fmt: skip
            raise TooBig
        allow = [
            sum(1 << town_at[r] for r, ub in G[i]["transit_bounds"].items() if ub > 0 and r in town_at)
            for i in nodes
        ]
        prizes = [G[i].get("prizes") for i in nodes]
        rcost = np.zeros((len(towns), 64), np.int32)
        for k, r in enumerate(towns):
            steps = G[r]["capacity_cost"]
            rcost[k] = [steps[min(c, len(steps) - 1)] for c in range(64)]

        self.pairs = [(t, r) for r in towns for t in terminals if r in G[t]["prizes"]]
        pairat = np.full((len(nodes), MAXR), -1, np.int32)
        for p, (t, r) in enumerate(self.pairs):
            pairat[at[t], town_at[r]] = p
        slot = {t: k for k, t in enumerate(terminals)}
        yitem = np.full((len(self.pairs), MAXY), -1, np.int32)
        yqty = np.zeros((len(self.pairs), MAXY), np.float64)
        for p, (t, r) in enumerate(self.pairs):
            cut = G[t].get("cut_items", ())
            got = [(items.index(i), q) for i, q in G[t]["yields"][r].items() if i in goals and i not in cut]
            if len(got) > MAXY:
                raise TooBig
            for k, (g, q) in enumerate(got):
                yitem[p, k], yqty[p, k] = g, q

        self.tables = {
            "adj0": np.cumsum([0, *map(len, adj)]).astype(np.int32),
            "adj": np.array([j for a in adj for j in a], np.int32),
            "cost": np.array(costs, np.int32),
            "allow": np.array(allow, np.uint64),
            "tnode": np.array([at[t] for t in terminals], np.int32),
            "rnode": np.array([at[r] for r in towns], np.int32),
            "rub": np.array([G[r]["ub"] for r in towns], np.int32),
            "rcost": rcost.ravel(),
            "pt": np.array([slot[t] for t, _ in self.pairs], np.int32),
            "pairat": pairat.ravel(),
            "prize": np.array([G[t]["prizes"][r] / 1e6 for t, r in self.pairs], np.float64),
            "yitem": yitem.ravel(),
            "yqty": yqty.ravel(),
            "target": np.array([goals[i] for i in items] or [1], np.float64),
            "weight": np.array([weights[i] for i in items] or [0], np.float64),
            "near": self._near(adj, [at[t] for t in terminals]),
            "radj0": np.cumsum([0, *map(len, inner)]).astype(np.int32),
            "radj": np.array([j for row in inner for j in row], np.int32),
            "hook": np.array([hooks[at[t] - m][0] for t in terminals], np.int32),
            "thru": np.array([0 if p else 1 for p in prizes], np.int32),
        }
        self.head = Head(len(nodes), m, len(terminals), len(towns), len(items), budget, town_at.get(ancado, -1))
        for k, path in enumerate(ways):
            self.head.nset[k] = len(path)
            for j, i in enumerate(path):
                self.head.set[k][j] = at[i]

    @staticmethod
    def _near(adj, spots):
        slot = {n: k for k, n in enumerate(spots)}
        out = []
        for n in spots:
            seen, line, found = {n}, [n], []
            for i in line:
                for j in adj[i]:
                    if j not in seen:
                        seen.add(j)
                        line.append(j)
                        if j in slot:
                            found.append(slot[j])
                if len(found) >= NEAR:
                    break
            found = found[:NEAR] or [slot[n]]
            out += (found * NEAR)[:NEAR]
        return np.array(out, np.int32)

    def answer(self, best: Best) -> tuple[list, list]:
        """(terminal, town) pairs and nodes of a walker's empire."""
        pairs = [self.pairs[p] for p in best.pair[: len(self.terminals)] if p >= 0]
        return pairs, [i for k, i in enumerate(self.nodes) if best.use[k]]

    def check(self, best: Best) -> float:
        """What an empire is worth, counted again from nothing. ValueError if it breaks a rule."""
        tab, head = self.tables, self.head
        used = {i for i in range(head.n) if best.use[i]}
        taken = [(t, best.pair[t]) for t in range(head.t) if best.pair[t] >= 0]
        load, got, worth, known = [0] * head.r, [0.0] * head.g, 0.0, {}
        for t, p in taken:
            r = int(np.flatnonzero(tab["pairat"] == p)[0]) % MAXR
            if tab["pt"][p] != t or int(tab["tnode"][t]) not in self._reach(r, used, known):
                raise ValueError("a node without a road to its town")
            load[r] += 1
            worth += float(tab["prize"][p])
            for g, q in zip(tab["yitem"][p * MAXY :][:MAXY], tab["yqty"][p * MAXY :][:MAXY], strict=True):
                if g >= 0:
                    got[g] += float(q)
        cp = sum(int(tab["cost"][i]) for i in used)
        cp += sum(int(tab["rcost"][r * 64 + n]) for r, n in enumerate(load))
        if cp > head.budget or any(load > tab["rub"]):
            raise ValueError("more CP, or workers, than there are")
        if head.ancado >= 0 and load[head.ancado]:
            if not any(used.issuperset(head.set[k][: head.nset[k]]) for k in range(3)):
                raise ValueError("Ancado without its road")
        missing = np.maximum(1 - np.array(got) / tab["target"][: head.g], 0)
        return worth - float(missing @ tab["weight"][: head.g])

    def _reach(self, r: int, used: set[int], known: dict) -> set[int]:
        """Used nodes that town r's workers can walk to."""
        if r not in known:
            tab, start = self.tables, int(self.tables["rnode"][r])
            known[r], line = {start} & used, [start] if start in used else []
            for i in line:
                if i != start and not tab["thru"][i]:
                    continue
                for j in map(int, tab["adj"][tab["adj0"][i] : tab["adj0"][i + 1]]):
                    if j in used and j not in known[r] and int(tab["allow"][j]) >> r & 1:
                        known[r].add(j)
                        line.append(j)
        return known[r]

    def save(self, path) -> None:
        """The tables alone, to test or time an engine without the map."""
        np.savez_compressed(path, head=np.frombuffer(bytes(self.head), np.uint8), **self.tables)

    @classmethod
    def load(cls, path) -> "Problem":
        self = cls.__new__(cls)
        with np.load(path) as f:
            self.head = Head.from_buffer_copy(f["head"].tobytes())
            self.tables = {k: f[k] for k in NAMES}
        return self
