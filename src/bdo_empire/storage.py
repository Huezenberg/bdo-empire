# storage.py
"""Where each worker leaves what it brings, so that no contribution point goes to warehouses.

A worker may send its items to the warehouse of any town. Each town has free slots, and one
slot holds one kind of item, whoever brings it. Sending everything to one town fills it and
needs rented houses; this spreads the items over the free slots, the worker's own town first.
The counting is the same as Workerman's (townInfra and lsLookup), which shows the total.
"""

import heapq
from collections import Counter

# towns whose warehouse can receive items from workers of other towns, as in Workerman.
# Ancado Inner Harbor (ANCADO) joins them only in an empire that pays for its road
TOWNS = (
    1, 61, 301, 302, 601, 602, 604, 608, 1002, 1101, 1141, 1301, 1314, 1319, 1380, 1604, 1623,
    1649, 1691, 1727, 1750, 1781, 1785, 1795, 1834, 1843, 1850, 1853, 1857, 1858, 2001, 2057,
)  # fmt: skip
SMALL = {"ru", "sea", "mena"}  # servers where a town starts with 8 slots instead of 16
VALUE_PACK = 16
MOST = 192  # slots a warehouse can have, houses and pearls included
ANCADO = 1343


def free_slots(region: str | None, value_pack: bool) -> int:
    """Slots of a town that cost nothing. Without a server, the fewest that any has."""
    base = 8 if region is None or region.lower() in SMALL else 16
    return base + (VALUE_PACK if value_pack else 0)


def items_of(zone: dict) -> frozenset[str]:
    """Every kind of item a node can drop."""
    return frozenset(map(str, [*zone.get("unlucky", {}), *zone.get("lucky", {})]))


# {id of a table of houses: (the table, its answers)}: each screen asks the same thousands of times
_answers: dict[int, tuple[dict, dict]] = {}


def options(houses: dict) -> list[tuple[int, int, int]]:
    """(beds, slots, CP) of a town's houses, without the ones that another beats in everything."""
    every = sorted(
        {(e["cost"], -e["storage"], -int(n)) for n, entries in houses.items() for e in entries}
    )
    best: list[tuple[int, int, int]] = []
    for cost, slots, beds in every:
        if not any(b >= -beds and s >= -slots for b, s, _ in best):
            best.append((-beds, -slots, cost))
    return best


class _Towns:
    """`extra` are slots bought with pearls and `taken` the ones the player already fills."""

    def __init__(
        self,
        houses: dict,
        beds: dict[int, int],
        base: int,
        workers: Counter,
        extra: dict[int, int] | None = None,
        taken: dict[int, int] | None = None,
    ):
        self.houses = houses  # region key: {beds: [{"storage", "cost"}, ...]}
        self.base = base
        self.extra = extra or {}
        self.taken = taken or {}
        self._known = _answers.setdefault(id(houses), (houses, {}))[1]
        self.beds = {t: workers[t] - 1 - beds.get(t, 0) for t in houses}
        self.held: dict[int, Counter] = {t: Counter() for t in houses}

    def free(self, town: int) -> int:
        """Slots left for the workers without renting a house."""
        return self.base + self.extra.get(town, 0) - self.taken.get(town, 0)

    def _house(self, town: int, kinds: int, more: int = 0) -> tuple[float, int]:
        """The cheapest houses, as (CP, slots), with `more` slots bought."""
        beds, want = self.beds[town], kinds + 1 - self.free(town) - more if kinds else 0
        if kinds + 1 + self.taken.get(town, 0) > MOST and kinds:
            return float("inf"), 0
        if beds <= 0 and want <= 0:
            return 0, 0
        key = town, max(beds, 0), max(want, 0)
        if key not in self._known:
            if town not in self._known:
                self._known[town] = options(self.houses[town])
            self._known[key] = min(
                ((cost, slots) for b, slots, cost in self._known[town] if b >= beds and slots >= want),
                key=lambda e: (e[0], -e[1]),
                default=(float("inf"), 0),
            )
        return self._known[key]

    def cost(self, town: int, kinds: int, more: int = 0) -> float:
        """CP of the houses for this town's workers and this many kinds of items."""
        return self._house(town, kinds, more)[0]

    def rented(self, town: int, kinds: int) -> int:
        """Slots that come with those houses."""
        return self._house(town, kinds)[1]

    def fits(self, town: int, items: frozenset[str]) -> bool:
        held = self.held[town]
        return self.cost(town, len(held) + sum(i not in held for i in items)) < float("inf")

    def added(self, town: int, items: frozenset[str]) -> tuple[float, int]:
        """What these items add to a town: CP and slots."""
        held = self.held[town]
        now, new = len(held), sum(i not in held for i in items)
        return (self.cost(town, now + new) - self.cost(town, now) if new else 0, new)

    def put(self, town: int, items: frozenset[str]) -> None:
        self.held[town].update(items)

    def take(self, town: int, items: frozenset[str]) -> None:
        self.held[town] -= Counter(items)


def spread(
    workers: list[tuple[int, int, frozenset[str]]],
    houses: dict[int, dict],
    beds: dict[int, int],
    base: int,
    towns: list[int],
    extra: dict[int, int] | None = None,
) -> tuple[list[int], int]:
    """The town (region key) that receives from each worker, and the CP of all the houses.

    `workers` are (region key of its town, number of the node, items). `towns` can receive.
    `extra` are the slots bought for each town.
    """
    state = _Towns(houses, beds, base, Counter(home for home, _, _ in workers), extra)
    chosen: dict[int, int] = {}
    settle(state, dict(enumerate(workers)), towns, chosen)
    total = sum(state.cost(t, len(state.held[t])) for t in houses)
    return [chosen[n] for n in range(len(workers))], total


def settle(
    state: _Towns,
    workers: dict[int, tuple[int, int, frozenset[str]]],
    towns: list[int],
    chosen: dict[int, int],
    avoid: set[int] = frozenset(),
) -> None:
    """Give each of these workers the cheapest town, into `chosen` and `state`.

    The towns to `avoid` are kept for others while another costs the same.
    """
    allowed = set(towns)

    def best(n: int) -> int:
        home, _, items = workers[n]

        def rank(town):
            cp, new = state.added(town, items)
            return cp, town in avoid, town != home, new, len(state.held[town]), town

        return min(allowed, key=rank)

    # the ones that bring the most kinds choose first
    order = sorted(workers, key=lambda n: (-len(workers[n][2]), workers[n][1]))
    for n in order:
        chosen[n] = best(n)
        state.put(chosen[n], workers[n][2])
    for _ in range(5):  # then each one looks again, with everybody in place
        moved = False
        for n in order:
            state.take(chosen[n], workers[n][2])
            town = best(n)
            moved |= town != chosen[n]
            chosen[n] = town
            state.put(town, workers[n][2])
        if not moved:
            break


def path(start: int, end: int, links: dict, cost: dict) -> list[int]:
    """The cheapest way from a worker node to its town, both included."""
    dist, came, heap = {start: 0}, {}, [(0, start)]
    while heap:
        d, at = heapq.heappop(heap)
        if at == end:
            break
        if d > dist[at]:
            continue
        for near in links[at]:
            if d + cost[near] < dist.get(near, float("inf")):
                dist[near], came[near] = d + cost[near], at
                heapq.heappush(heap, (dist[near], near))
    way = [end]
    while way[-1] != start:
        way.append(came[way[-1]])
    return way


def roads(pairs: list[tuple[int, int]], nodes: set[int], links: dict, cost: dict) -> set[int]:
    """The nodes really needed to take every (worker node, town) home, out of the chosen ones."""
    needed = set(nodes)
    while True:
        used: set[int] = set()
        near = {n: [m for m in links[n] if m in needed] for n in needed}
        for start, end in pairs:
            used.update(path(start, end, near, cost))
        if used == needed:
            return used
        needed = used


class Plan:
    """An empire as Workerman will count it: roads, houses and warehouses."""

    def __init__(self, model, variables, G, lodging: dict, region: str | None, value_pack: bool, owned: dict | None = None, ignore: bool = False):  # fmt: skip
        """`owned` are the slots bought for each region key; `ignore` spends nothing on slots."""
        from bdo_empire import data_store as ds
        from bdo_empire.api_common import ANCADO_INNER_HARBOR_KEY

        places = {int(k): v for k, v in ds.read_json("exploration.json").items()}
        houses = {int(k): v for k, v in ds.read_json("all_lodging_storage.json").items()}
        drops = ds.read_json("plantzone_drops.json")
        drops = {int(k): v for k, v in drops.items()}

        def on(var) -> bool:
            return round(model.variableValue(var)) == 1

        key = {i: G[i]["waypoint_key"] for i in G.node_indices()}
        pairs = [
            (key[t], key[r])
            for (t, r), var in variables["x_t_r"].items()
            if on(var) and key[t] in drops and key[r] in places
        ]
        chosen = {key[i] for i, var in variables["x"].items() if on(var)} & places.keys()
        self.ancado = any(town == ANCADO_INNER_HARBOR_KEY for _, town in pairs)
        links = {key[i]: [key[j] for j in {*G.successor_indices(i), *G.predecessor_indices(i)}] for i in G.node_indices()}
        # Ancado needs a road of its own to the other towns, which no worker walks
        used = roads(pairs, chosen, links, {k: v["need_exploration_point"] for k, v in places.items()})
        self.nodes = chosen if self.ancado else used
        self.nodes_cp = sum(places[k]["need_exploration_point"] for k in self.nodes)

        region_of = {k: v["region_key"] for k, v in places.items()}
        names = ds.read_strings_csv("Regioninfo.csv")
        self.owned = {int(k): n for k, n in (owned or {}).items()}
        beds = {t: lodging.get(names.get(t), {}).get("bonus", 0) for t in houses}
        workers = [(region_of[r], t, items_of(drops[t])) for t, r in pairs]
        open_ = (*TOWNS, ANCADO) if self.ancado else TOWNS
        receive = {region_of[t]: t for t in open_ if region_of[t] in houses}
        self.lodging_cp = spread([(h, t, frozenset()) for h, t, _ in workers], houses, beds, 1, [*receive])[1]
        # the pack may run out, so its slots are only used when the others aren't enough
        for pack in (False, True) if value_pack else (False,):
            to, total = spread(workers, houses, beds, free_slots(region, pack), [*receive], self.owned)
            self.storage_cp = 0 if ignore else total - self.lodging_cp
            if not self.storage_cp:
                break
        self.stash = {t: receive[town] for (_, t, _), town in zip(workers, to, strict=True)}

    @property
    def total(self) -> int:
        return self.nodes_cp + self.lodging_cp + self.storage_cp

    def apply(self, empire: dict, region: str | None, value_pack: bool) -> None:
        """Tell Workerman to use the same roads, warehouses and server."""
        for worker in empire["userWorkers"]:
            job = worker["job"]
            if isinstance(job, dict) and job.get("pzk") in self.stash:
                job["storage"] = self.stash[job["pzk"]]
        empire["plannedNodes"] = sorted(self.nodes)
        empire["activateAncado"] = self.ancado
        empire["storageVP"] = value_pack
        if region:
            empire["selectedRegion"] = region

    def summary(self) -> dict:
        return {
            "nodes": self.nodes_cp,
            "alojamentos": self.lodging_cp,
            "armazens": self.storage_cp,
            "total": self.total,
        }
