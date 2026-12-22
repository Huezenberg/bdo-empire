# viability.py
"""Which nodes are worth their CP, for the items the player wants from ALL nodes.

"All nodes" also asks for the ones at the end of a long and worthless road. Before the
optimizer runs, every node of those items is priced by what it adds to the empire: the CP
of the road that is not yet paid by a better node, plus one lodging.

    scarce item (the market can't sell a day's worth, and no NPC does)
        cut when each unit costs more than `factor` times the item's typical (median) CP
    item the market sells
        cut when its silver per CP is below `silver` of what the last CP of the budget earns

A node stays when any of its items passes. A cut node no longer counts for the goals, but
the optimizer may still take it when its silver alone pays for it.
"""

import heapq
import statistics

from rustworkx import PyDiGraph

LODGING_CP = 1  # what one more worker costs, roughly
FACTORS = (1.5, 2.0, 3.0)
DEFAULTS = {"ligado": True, "fator": 2.0, "prata": 0.7}
FEW = 3  # with fewer nodes than this there is no typical cost to compare with


class _Map:
    """The exploration map as costs and neighbours, for shortest roads from owned nodes."""

    def __init__(self, G: PyDiGraph):
        self.G = G
        self.cost = {i: G[i]["need_exploration_point"] for i in G.node_indices()}
        self.near = {
            i: set(G.predecessor_indices(i)) | set(G.successor_indices(i))
            for i in G.node_indices()
        }

    def roads(self, owned: set[int]) -> tuple[dict[int, float], dict[int, int]]:
        dist = dict.fromkeys(owned, 0)
        came: dict[int, int] = {}
        heap = [(0, i) for i in owned]
        while heap:
            d, i = heapq.heappop(heap)
            if d > dist[i]:
                continue
            for j in self.near[i]:
                new = d + self.cost[j]
                if new < dist.get(j, float("inf")):
                    dist[j], came[j] = new, i
                    heapq.heappush(heap, (new, j))
        return dist, came

    def greedy(self, gain: dict[int, float], budget: float = float("inf")):
        """Take nodes best first, by gain per CP added. Yields (node, CP added, gain)."""
        owned = set(self.G.attrs["root_indices"])
        left = {t for t, g in gain.items() if g > 0}
        spent = 0.0
        while left and spent < budget:
            dist, came = self.roads(owned)
            reachable = [t for t in left if t in dist]
            if not reachable:
                return
            best = max(reachable, key=lambda t: (gain[t] / (dist[t] + LODGING_CP), -t))
            cp = dist[best] + LODGING_CP
            spent += cp
            yield best, cp, gain[best]
            left.discard(best)
            step = best
            while step in came and step not in owned:
                owned.add(step)
                step = came[step]


def _best(per_root: dict, item: int | None = None) -> float:
    values = [v.get(item, 0.0) if item is not None else v for v in per_root.values()]
    return max(values, default=0.0)


def last_cp_worth(road_map: _Map, budget: float) -> float:
    """Silver a day earned by each of the last CP of an empire of this size."""
    G = road_map.G
    silver = {t: _best(G[t]["prizes"]) for t in G.attrs["terminals"]}
    taken = [(cp, gain) for _, cp, gain in road_map.greedy(silver, budget)]
    cp = gain = 0.0
    for c, g in reversed(taken):
        cp, gain = cp + c, gain + g
        if cp >= budget * 0.1:
            break
    return gain / cp if cp else 0.0


def assess(
    G: PyDiGraph,
    items: list[int],
    scarce: set[int],
    budget: float,
    factor: float = DEFAULTS["fator"],
    silver: float = DEFAULTS["prata"],
    keep: set[int] | None = None,
) -> dict:
    """Mark the nodes not worth their CP (node["cut_items"]) and explain each one.

    `items` are the ones asked from all nodes; `keep` are nodes the player wants anyway.
    """
    keep = keep or set()
    road_map = _Map(G)
    market = [i for i in items if i not in scarce]
    worth = last_cp_worth(road_map, budget) if market else 0.0
    verdicts: dict[int, list[dict]] = {}
    summary = []
    for item in items:
        amount = {
            t: q for t in G.attrs["terminals"] if (q := _best(G[t].get("yields", {}), item)) > 0
        }
        rare = item in scarce
        gain = amount if rare else {t: _best(G[t]["prizes"]) for t in amount}
        taken = {t: cp for t, cp, _ in road_map.greedy(gain)}
        typical = statistics.median(cp / amount[t] for t, cp in taken.items()) if taken else 0.0
        for t in amount:
            cp = taken.get(t)
            if cp is None:  # no silver to be had, or no road
                cp = road_map.roads(set(G.attrs["root_indices"]))[0].get(t, 0) + LODGING_CP
            row = {"item": item, "escasso": rare, "cp": cp, "por_dia": amount[t]}
            if rare:
                times = cp / amount[t] / typical if typical else 1.0
                row |= {"vezes": times, "passa": len(amount) < FEW or times <= factor}
            else:
                per_cp = _best(G[t]["prizes"]) / cp
                row |= {
                    "prata_cp": per_cp,
                    "prata_cp_outros": worth,
                    "passa": per_cp >= silver * worth,
                }
            verdicts.setdefault(t, []).append(row)
        summary.append(
            {"item": item, "escasso": rare, "cp_tipico": typical, "nodes": list(amount), "por_dia": amount}
        )

    cut = []
    for t, rows in verdicts.items():
        node = G[t]
        key = node["waypoint_key"]
        if any(r["passa"] for r in rows):
            continue
        # the reason that counts most: a scarce item, then the closest to passing
        rows.sort(key=lambda r: (not r["escasso"], r.get("vezes", 0)))
        cut.append({"node": key, "forcado": key in keep, "motivos": rows})
        if key not in keep:
            node["cut_items"] = {r["item"] for r in rows}
    out = {G[t]["waypoint_key"] for t in verdicts if G[t].get("cut_items")}
    index = {G[t]["waypoint_key"]: t for t in verdicts}
    gone = {index[k] for k in out}
    for s in summary:
        amount, nodes = s.pop("por_dia"), s.pop("nodes")
        s["nodes"] = len(nodes)
        s["mantidos"] = sum(1 for t in nodes if t not in gone)
        s["dia_todos"] = sum(amount.values())
        s["dia_mantidos"] = sum(q for t, q in amount.items() if t not in gone)
    cut.sort(key=lambda c: -c["motivos"][0]["cp"])
    return {"itens": summary, "cortados": cut, "fator": factor, "prata": silver}
