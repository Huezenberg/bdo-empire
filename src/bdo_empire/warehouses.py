# warehouses.py
"""Which warehouse keeps what: the Armazéns step of a journey, after the empire is calculated.

The player gives a town to each group of items, to an item or to a worker; the workers then
deliver there. A worker leaves everything it brings in one warehouse, so it goes where its main
item belongs, and the rest of what it brings may end up out of place.

    armazens.json              the choices of a journey, in its folder
    modelos_armazens.json      the player's own templates, for every journey

The saved result stays as the optimizer left it. `final` applies the choices to a copy of it,
and that is what the Resultado screen, the report, Workerman and the guide use. Slots and houses
are counted as Workerman does (see storage.py).
"""

import copy
import json
from collections import Counter
from functools import cache
from pathlib import Path

from bdo_empire import character, journeys, profession, progress, storage

CHOICE, TEMPLATES = "armazens", "modelos_armazens"
MODES = ("modelo", "manual", "ignorar")
LIMIT = 192  # slots a town's warehouse can have, however they were got
SEOUL = "1420"  # Avenida Yukjo: the Imperial Workshop only uses this warehouse
GROUPS = {
    "oficina": "Oficina Real",
    "culinaria": "Culinária",
    "alquimia": "Alquimia",
    "resto": "O resto",
}
# rough crystals (translucent, red, green, blue), powders, silk thread, cotton, cotton yarn, rice
WORKSHOP = frozenset(
    (4406, 4408, 4409, 4411, 4801, 4802, 4803, 4804, 4805, 5853, 5801, 5851, 820117)
)
MAX_TEMPLATES = 30


# ---------- the game ----------
@cache
def _places() -> dict[int, dict]:
    from bdo_empire import data_store as ds

    return {int(k): v for k, v in ds.read_json("exploration.json").items()}


@cache
def _houses() -> dict[int, dict]:
    from bdo_empire import data_store as ds

    return {int(k): v for k, v in ds.read_json("all_lodging_storage.json").items()}


@cache
def _brings() -> dict[int, frozenset[str]]:
    from bdo_empire import data_store as ds

    return {int(k): storage.items_of(v) for k, v in ds.read_json("plantzone_drops.json").items()}


@cache
def _links() -> dict[int, set[int]]:
    links: dict[int, set[int]] = {k: set() for k in _places()}
    for key, place in _places().items():
        for near in place["link_list"]:
            links[key].add(int(near))
            links.setdefault(int(near), set()).add(key)
    return links


@cache
def receivers() -> dict[int, int]:
    """{region key: node of the town} of the warehouses that workers of any town can use.

    Ancado is one of them only while an empire pays for its road (Empire.towns).
    """
    places = _places()
    return {
        places[t]["region_key"]: t
        for t in (*storage.TOWNS, storage.ANCADO)
        if places[t]["region_key"] in _houses()
    }


@cache
def ancado() -> int:
    return _places()[storage.ANCADO]["region_key"]


@cache
def town_name(region: int) -> str:
    from bdo_empire.report_page import node_name

    node = receivers().get(region)
    return node_name(node).split(",")[0] if node else f"Cidade {region}"


@cache
def groups_of(item: int) -> tuple[str, ...]:
    found = [
        *(["oficina"] if item in WORKSHOP else []),
        *(k for k in ("culinaria", "alquimia") if profession.belongs(k, item)),
    ]
    return tuple(found) or ("resto",)


def towns(some=None) -> list[dict]:
    """The warehouses, by territory, as the page draws them. Only `some`, when given."""
    from bdo_empire.guide_build import TERRITORY

    regions: dict[str, list[dict]] = {}
    for region, node in receivers().items():
        if some is not None and region not in some:
            continue
        place = TERRITORY.get(_places()[node].get("territory_key"), "")
        regions.setdefault(place, []).append({"id": str(region), "nome": town_name(region)})
    return [{"regiao": k, "cidades": v} for k, v in regions.items()]


# ---------- choices ----------
def _town(value) -> str:
    return str(value) if str(value).isdigit() and int(value) in receivers() else ""


def _slots(given) -> dict[str, int]:
    out = {}
    for key, n in (given if isinstance(given, dict) else {}).items():
        if _town(key) and isinstance(n, int) and not isinstance(n, bool) and n > 0:
            out[str(key)] = min(n, LIMIT)
    return out


def _towns_of(given) -> dict[str, str]:
    given = given if isinstance(given, dict) else {}
    return {str(int(k)): _town(v) for k, v in given.items() if str(k).isdigit() and _town(v)}


def scheme(given) -> dict:
    """The part of the choices that a template keeps."""
    given = given if isinstance(given, dict) else {}
    named = given.get("grupos") if isinstance(given.get("grupos"), dict) else {"oficina": SEOUL}
    order = [g for g in given.get("ordem") or [] if g in GROUPS and g != "resto"]
    return {
        "grupos": {g: _town(named.get(g)) for g in GROUPS},
        "ordem": [*dict.fromkeys([*order, *(g for g in GROUPS if g != "resto")])],
        "itens": _towns_of(given.get("itens")),
        "reserva": _town(given.get("reserva")),  # the second town, when the first is full
        "gratis": given.get("gratis") is True,  # full as soon as a house would have to be rented
    }


def clean(given) -> dict:
    given = given if isinstance(given, dict) else {}
    pearls, cut = given.get("perolas"), given.get("ajuste")
    valid = isinstance(cut, dict) and isinstance(cut.get("fora"), list)
    return {
        "modo": given.get("modo") if given.get("modo") in MODES else None,
        **scheme(given),
        "nodes": _towns_of(given.get("nodes")),
        "ocupados": _slots(given.get("ocupados")),
        "perolas": min(max(pearls, 0), 2000)
        if isinstance(pearls, int) and not isinstance(pearls, bool)
        else 0,
        "ajuste": {
            "feito": cut.get("feito"),
            "fora": sorted({int(n) for n in cut["fora"] if str(n).isdigit()}),
        }
        if valid
        else None,
    }


def load(folder: Path) -> dict:
    return clean(progress.load(CHOICE, folder))


def templates() -> dict[str, dict]:
    saved = (progress.load(TEMPLATES) or {}).get("modelos")
    return {str(k): scheme(v) for k, v in saved.items()} if isinstance(saved, dict) else {}


def save_template(name, given) -> dict:
    """Keep a template under this name, or drop it when `given` is None."""
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise ValueError("escolha um nome para o modelo")
    kept = templates()
    if given is None:
        kept.pop(name, None)
    else:
        if name not in kept and len(kept) >= MAX_TEMPLATES:
            raise ValueError(f"você já tem {MAX_TEMPLATES} modelos, exclua um antes")
        kept[name] = scheme(given)
    progress.save(TEMPLATES, {"modelos": kept})
    return kept


# ---------- the empire ----------
class Empire:
    """What the plan needs from a saved result."""

    def __init__(self, result: dict):
        self.result = result
        wm = result["workerman"]
        self.made = result.get("feito")
        self.limit = result.get("cp") or (result.get("cp_usado") or {}).get("total") or 0
        region = result.get("servidor") or wm.get("selectedRegion")
        self.base = storage.free_slots(region, wm.get("storageVP") is True)
        self.beds = {int(k): n for k, n in (wm.get("lodgingP2W") or {}).items()}
        details = result.get("trabalhadores") or {}
        self.known = bool(details)
        self.workers = []
        for w in wm["userWorkers"]:
            job = w["job"]
            if not isinstance(job, dict) or job.get("kind") != "plantzone":
                continue
            node = int(job["pzk"])
            more = details.get(str(node)) or {}
            self.workers.append(
                {
                    "node": node,
                    "town": int(w["tnk"]),
                    "home": _places()[int(w["tnk"])]["region_key"],
                    "stash": _places()[int(job["storage"])]["region_key"],
                    "items": _brings()[node],
                    "day": {str(k): q for k, q in (more.get("itens") or {}).items()},
                    "silver": more.get("prata", 0.0),
                    "worth": more.get("peso", 0.0),
                }
            )
        self.nodes = {int(n) for n in wm.get("plannedNodes") or []}
        self.ancado = wm.get("activateAncado") is True
        self.towns = [t for t in receivers() if self.ancado or t != ancado()]

    @staticmethod
    def saved_slots(result: dict) -> dict[int, int]:
        """The slots the player owned when it was calculated."""
        return {int(k): n for k, n in (result.get("espacos") or {}).items()}

    def without(self, nodes) -> list[dict]:
        gone = set(nodes)
        return [w for w in self.workers if w["node"] not in gone]

    def roads(self, workers: list[dict], to: list[int] = ()) -> set[int]:
        """The nodes to invest in for these workers. Ancado's own road stays while somebody
        lives there or delivers there (`to`)."""
        cost = {k: v["need_exploration_point"] for k, v in _places().items()}

        def needed(some):
            pairs = [(w["node"], w["town"]) for w in some]
            return storage.roads(pairs, self.nodes, _reach(self.nodes), cost)

        if len(workers) == len(self.workers) or not self.nodes:
            return self.nodes
        used = needed(workers)
        inner = storage.ANCADO
        if self.ancado and (any(w["town"] == inner for w in workers) or ancado() in to):
            used |= self.nodes - needed(self.workers)
        return used


def _reach(nodes: set[int]) -> dict[int, list[int]]:
    return {n: [m for m in _links()[n] if m in nodes] for n in nodes}


def _cost(nodes) -> int:
    return sum(_places()[n]["need_exploration_point"] for n in nodes)


# ---------- where each worker delivers ----------
def _wants(workers: list[dict], choice: dict, towns: list[int]) -> list[tuple[int, int | None]]:
    """(turn, town or None for the cheapest) of each worker. Only `towns` can be chosen."""
    order = {g: n for n, g in enumerate([*choice["ordem"], "resto"])}

    def of_item(item: str) -> tuple[int, str]:
        if item in choice["itens"]:
            return 1, choice["itens"][item]
        group = min(groups_of(int(item)), key=order.__getitem__)
        return 2 + order[group], choice["grupos"][group]

    out = []
    for w in workers:
        if str(w["node"]) in choice["nodes"]:
            out.append((0, int(choice["nodes"][str(w["node"])])))
            continue
        items = sorted(w["items"], key=lambda i: (-w["day"].get(i, 0), int(i)))
        pinned = [i for i in items if i in choice["itens"]]
        turn, town = of_item((pinned or items)[0])
        out.append((turn, int(town) if town else None))
    return [(turn, town if town in towns else None) for turn, town in out]


def _wanted_town(item: str, choice: dict) -> str:
    if item in choice["itens"]:
        return choice["itens"][item]
    order = [*choice["ordem"], "resto"]
    return choice["grupos"][min(groups_of(int(item)), key=order.index)]


def _state(empire: Empire, workers: list[dict], extra: dict, taken: dict) -> storage._Towns:
    return storage._Towns(
        _houses(), empire.beds, empire.base, Counter(w["home"] for w in workers), extra, taken
    )


INF = float("inf")


def _buy(state: storage._Towns, slots: int) -> dict[int, int]:
    """The slots to buy with pearls, at most `slots`: first so that all fits, then to save CP."""
    best = {0: ((0, 0), {})}  # {slots bought: ((slots missing, CP), {town: slots})}
    for town, held in state.held.items():
        now = state.cost(town, len(held))
        if not held or now == 0:
            continue
        # what each purchase leaves: (slots still missing, CP)
        prices = [state.cost(town, len(held), n) for n in range(slots + 1)]
        room = next((n for n in range(LIMIT) if state.cost(town, len(held), n) < INF), LIMIT)
        options = [(0, (room, 0 if room else now))]
        for n in range(1, slots + 1):
            left = (max(room - n, 0), 0 if n < room else prices[n])
            if left < options[-1][1]:
                options.append((n, left))
        step: dict = {}
        for spent, ((bad, cp), bought) in best.items():
            for n, (lack, price) in options:
                if spent + n > slots:
                    break
                worth = (bad + lack, cp + price)
                if spent + n not in step or worth < step[spent + n][0]:
                    step[spent + n] = worth, {**bought, **({town: n} if n else {})}
        best, low = {}, None
        for spent in sorted(step):  # more slots must bring something
            if low is None or step[spent][0] < low:
                best[spent], low = step[spent], step[spent][0]
    return best[max(best)][1]


def _takes(state: storage._Towns, town: int, items: frozenset[str], free_only: bool) -> bool:
    return state.fits(town, items) and not (free_only and state.added(town, items)[0] > 0)


def _deliver(empire: Empire, workers: list[dict], choice: dict, owned: dict, pearls: int) -> dict:
    """Where each worker delivers, with the slots to buy and the ones that did not fit."""
    taken = {int(k): n for k, n in choice["ocupados"].items()}
    wants = _wants(workers, choice, empire.towns)
    owned = {int(k): n for k, n in owned.items()}
    bought: dict[int, int] = {}
    if pearls:
        ideal = _state(empire, workers, owned, taken)
        for w, (_, town) in zip(workers, wants, strict=True):
            if town:
                ideal.put(town, w["items"])
        bought = _buy(ideal, pearls)
    extra = {t: owned.get(t, 0) + bought.get(t, 0) for t in {*owned, *bought}}
    state = _state(empire, workers, extra, taken)
    to: dict[int, int] = {}
    left: list[int] = []
    waiting = {n for n, (_, town) in enumerate(wants) if town}
    while waiting:  # the ones that share more with what is there go first, so more of them fit
        n = min(
            waiting,
            key=lambda n: (wants[n][0], state.added(wants[n][1], workers[n]["items"])[1], n),
        )
        waiting.remove(n)
        spare = int(choice["reserva"]) if choice["reserva"] else None
        spare = spare if spare in empire.towns else None
        for town in (wants[n][1], spare):
            if town and _takes(state, town, workers[n]["items"], choice["gratis"]):
                to[n] = town
                state.put(town, workers[n]["items"])
                break
        else:
            left.append(n)
    chosen = {town for _, town in wants if town}
    # Ancado is only for free while a worker lives there
    lived = {w["home"] for w in workers} | {*to.values()}
    near = [t for t in empire.towns if t != ancado() or t in lived]
    rest = [n for n, (_, town) in enumerate(wants) if town is None] + left
    storage.settle(
        state,
        {n: (workers[n]["home"], workers[n]["node"], workers[n]["items"]) for n in rest},
        near,
        to,
        avoid=chosen,
    )
    return {"to": to, "state": state, "wants": wants, "bought": bought}


class Plan:
    """The empire with the warehouses as chosen, and what it costs."""

    def __init__(self, empire: Empire, choice: dict, owned: dict | None = None, gone=None):
        self.empire, self.choice = empire, choice
        cut = choice["ajuste"]
        if gone is None:
            gone = cut["fora"] if cut and cut["feito"] == empire.made else []
        self.gone = [w for w in empire.workers if w["node"] in set(gone)]
        self.workers = empire.without(gone)
        saved = empire.saved_slots(empire.result)
        organized = choice["modo"] in ("modelo", "manual")
        self.owned = {int(k): n for k, n in (owned or {}).items()} if organized else saved
        self.wants: list = [(0, None)] * len(self.workers)
        self.bought: dict[int, int] = {}
        self.taken: dict[int, int] = {}
        if organized:
            done = _deliver(empire, self.workers, choice, self.owned, choice["perolas"])
            self.to = [done["to"][n] for n in range(len(self.workers))]
            self.state, self.wants, self.bought = done["state"], done["wants"], done["bought"]
            self.taken = {t: n for t, n in self.state.taken.items() if self.state.held[t]}
        else:  # as the optimizer left it
            self.to = [w["stash"] for w in self.workers]
            self.state = _state(empire, self.workers, self.owned, {})
            for w, town in zip(self.workers, self.to, strict=True):
                self.state.put(town, w["items"])
        self.nodes = empire.roads(self.workers, self.to)
        self.lodging_cp = sum(self.state.cost(t, 0) for t in _houses())
        used = [t for t, held in self.state.held.items() if held]
        self.used = sorted(used, key=lambda t: -len(self.state.held[t]))
        self.slot_cp = {
            t: self.state.cost(t, len(self.state.held[t])) - self.state.cost(t, 0) for t in used
        }
        if choice["modo"] == "ignorar":
            # Workerman still counts slots: tell it there are enough
            for t in used:
                lack = len(self.state.held[t]) + 1 - empire.base - self.owned.get(t, 0)
                if lack > 0:
                    self.bought[t] = lack
            self.slot_cp = dict.fromkeys(used, 0)
        self.storage_cp = sum(self.slot_cp.values())
        self.nodes_cp = _cost(self.nodes)
        self.total = self.nodes_cp + self.lodging_cp + self.storage_cp

    @property
    def over(self) -> int:
        return max(self.total - self.empire.limit, 0)

    def spent(self) -> dict:
        return {
            "nodes": self.nodes_cp,
            "alojamentos": self.lodging_cp,
            "armazens": self.storage_cp,
            "total": self.total,
        }

    def amounts(self) -> dict[str, float]:
        out: Counter = Counter()
        for w in self.workers:
            out.update(w["day"])
        return dict(out)


# ---------- freeing contribution points ----------
def trim(plan: Plan) -> list[int]:
    """The worker nodes to give up so that the plan fits: the ones worth the least, and none
    that a goal of the journey needs while others can go. ValueError when nothing fits."""
    empire = plan.empire
    if not empire.known:
        raise ValueError("este império é de uma versão anterior. Calcule de novo para ajustar")
    limit = empire.limit
    fresh = Plan(empire, plan.choice, plan.owned, gone=[])
    for _ in range(8):
        gone = _trim(fresh, limit)
        now = Plan(empire, plan.choice, plan.owned, gone=gone)
        if not now.over:
            return gone
        limit -= now.over  # the ones that stay may deliver elsewhere and cost a little more
    raise ValueError("não consegui liberar pontos suficientes. Mude a organização dos armazéns")


def _trim(plan: Plan, limit: int) -> list[int]:
    import highspy

    empire, state = plan.empire, plan.state
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("time_limit", 20.0)
    h.setOptionValue("mip_rel_gap", 1e-4)
    stay = [h.addBinary() for _ in plan.workers]
    points = []
    costs = {k: v["need_exploration_point"] for k, v in _places().items()}
    near = _reach(plan.nodes)
    walked: dict[int, list] = {}
    for w, y in zip(plan.workers, stay, strict=True):
        for node in storage.path(w["node"], w["town"], near, costs):
            walked.setdefault(node, []).append(y)
    for node in plan.nodes:
        if costs[node]:
            x = h.addVariable(0, 1)
            for y in walked.get(node, []):
                h.addConstr(x >= y)
            if node not in walked:  # Ancado's road, or a fixed one
                h.addConstr(x >= 1)
            points.append(costs[node] * x)
    for town, houses in _houses().items():
        living = [y for w, y in zip(plan.workers, stay, strict=True) if w["home"] == town]
        keeps: dict[str, list] = {}
        for w, y, to in zip(plan.workers, stay, plan.to, strict=True):
            if to == town:
                for item in w["items"]:
                    keeps.setdefault(item, []).append(y)
        most = state.cost(town, len(keeps))
        if not most or most == INF:
            continue
        options = [o for o in storage.options(houses) if o[2] <= most]
        picks = [h.addBinary() for _ in options]
        h.addConstr(sum(picks) == 1)
        points += [cost * z for (_, _, cost), z in zip(options, picks, strict=True)]
        if living:
            free = 1 + empire.beds.get(town, 0)
            h.addConstr(
                sum(living) <= free + sum(n * z for (n, _, _), z in zip(options, picks, strict=True))
            )
        if keeps:
            kinds = []
            for some in keeps.values():
                k = h.addVariable(0, 1)
                kinds.append(k)
                for y in some:
                    h.addConstr(k >= y)
            room = state.free(town)
            h.addConstr(
                sum(kinds) + 1
                <= room + sum(s * z for (_, s, _), z in zip(options, picks, strict=True))
            )
    h.addConstr(sum(points) <= limit)
    worth = [max(w["worth"], 0.0) / 1e6 * y for w, y in zip(plan.workers, stay, strict=True)]
    total = sum(max(w["worth"], 0.0) for w in plan.workers) / 1e6
    for goal in empire.result.get("goals") or []:
        item, want = str(goal["item"]), min(goal["target"], goal["got"])
        parts = [w["day"].get(item, 0) / want * y for w, y in zip(plan.workers, stay, strict=True) if want and w["day"].get(item)]
        if parts:
            short = h.addVariable(0, 1)
            h.addConstr(sum(parts) + short >= 1 - 1e-6)
            worth.append(-10 * total * short)
    h.maximize(sum(worth))
    if h.getInfo().primal_solution_status != 2:
        raise ValueError("não consegui liberar pontos suficientes. Mude a organização dos armazéns")
    return [w["node"] for w, y in zip(plan.workers, stay, strict=True) if h.val(y) < 0.5]


def _missing(plan: Plan) -> list[dict]:
    """Slots that each chosen warehouse still needs for everything meant for it to fit."""
    ideal = _state(plan.empire, plan.workers, plan.state.extra, plan.state.taken)
    for w, (_, town) in zip(plan.workers, plan.wants, strict=True):
        if town:
            ideal.put(town, w["items"])
    rows = []
    for town, held in ideal.held.items():
        if not held or len(held) + 1 + ideal.taken.get(town, 0) > LIMIT:
            continue
        enough = ideal.cost(town, 0) if plan.choice["gratis"] else INF
        n = next(
            n
            for n in range(LIMIT + 1)
            if ideal.cost(town, len(held), n) <= enough and ideal.cost(town, len(held), n) < INF
        )
        if n:
            rows.append({"nome": town_name(town), "espacos": n})
    return rows


# ---------- the ways out when the points don't cover the warehouses ----------
def _pearls_needed(plan: Plan) -> dict | None:
    """The fewest slots to buy for the plan to fit without giving up any node."""

    def attempt(n):
        return Plan(plan.empire, {**plan.choice, "perolas": n}, plan.owned)

    low, high = plan.choice["perolas"], LIMIT
    best = attempt(high)
    if best.over:
        return None
    while high - low > 1:
        middle = (low + high) // 2
        now = attempt(middle)
        if now.over:
            low = middle
        else:
            high, best = middle, now
    return {
        "espacos": sum(best.bought.values()),
        "limite": high,
        "cidades": [{"nome": town_name(t), "espacos": n} for t, n in best.bought.items()],
    }


def _room(plan: Plan) -> list[dict]:
    """Towns that still keep new kinds of items without spending points."""
    state, rows = plan.state, []
    for town in plan.empire.towns:
        kinds = len(state.held[town])
        room = state.free(town) - 1 - kinds
        if room > 0:
            rows.append({"id": str(town), "nome": town_name(town), "livres": room})
    return sorted(rows, key=lambda r: (-r["livres"], r["nome"]))[:6]


# ---------- for the pages ----------
def _shelves(plan: Plan) -> list[dict]:
    from bdo_empire.journey_plan import name

    organized = plan.choice["modo"] in ("modelo", "manual")
    rows = []
    for town in plan.used:
        amounts: Counter = Counter()
        for w, to in zip(plan.workers, plan.to, strict=True):
            if to == town:
                amounts.update(w["day"])
        held = plan.state.held[town]
        cp = plan.slot_cp[town]
        items = []
        for item in held:
            wanted = _wanted_town(item, plan.choice) if organized else ""
            wanted = wanted if wanted and int(wanted) in plan.empire.towns else ""
            items.append(
                {
                    "item": int(item),
                    "nome": name(item),
                    "dia": amounts.get(item) if plan.empire.known else None,
                    "deveria": town_name(int(wanted)) if wanted and int(wanted) != town else None,
                }
            )
        used = len(held) + plan.taken.get(town, 0)
        free = plan.state.base + plan.owned.get(town, 0) + plan.bought.get(town, 0)
        rows.append(
            {
                "id": str(town),
                "nome": town_name(town),
                "tipos": len(held),
                "ocupados": plan.taken.get(town, 0),
                "usados": used,
                "espacos": max(free + plan.state.rented(town, len(held)), used + 1),
                "comprar": plan.bought.get(town, 0),
                "cp": cp,
                "itens": sorted(items, key=lambda i: (i["deveria"] is not None, -(i["dia"] or 0), i["nome"])),
            }
        )
    return rows


def unique_items(plan: Plan) -> dict:
    """How many different items the empire brings, each counted once, by its first group."""
    items = {i for w in plan.workers for i in w["items"]}
    order = [*plan.choice["ordem"], "resto"]
    groups = Counter(min(groups_of(int(i)), key=order.index) for i in items)
    return {
        "total": len(items),
        "existem": len({i for some in _brings().values() for i in some}),
        "grupos": [{"nome": GROUPS[g], "itens": groups[g]} for g in GROUPS],
    }


def summary(plan: Plan) -> dict:
    """What the Resultado screen and the report say about the warehouses."""
    return {
        "modo": plan.choice["modo"],
        "unicos": unique_items(plan),
        "armazens": _shelves(plan),
        "fora": [w["node"] for w in plan.gone],
    }


def _slots_of(empire: Empire) -> dict[str, int]:
    """The slots the player has now, for the server and pack this empire counts with."""
    return character.slots(character.load() or character.empty(), empire.base)


def complete(folder: Path, town, full: bool) -> dict:
    """Mark in Meu personagem that a warehouse has every slot, or no longer. Shows the screen."""
    town = _town(town)
    if not town:
        raise ValueError("armazém desconhecido")
    profile = character.load() or character.empty()
    marked = {*profile["armazens_max"]} - {town} | ({town} if full else set())
    character.save({**profile, "armazens_max": sorted(marked)})
    write(folder)
    return view(folder)


def view(folder: Path) -> dict:
    """The Armazéns screen."""
    from bdo_empire.journey_plan import name
    from bdo_empire.report_page import node_name

    result = progress.load(progress.RESULT, folder)
    if result is None:
        raise ValueError("calcule o império antes de organizar os armazéns")
    empire, choice = Empire(result), load(folder)
    owned = _slots_of(empire)
    plan = Plan(empire, choice, owned)
    organized = choice["modo"] in ("modelo", "manual")
    where: dict[str, dict[int, None]] = {}
    for w, to in zip(plan.workers, plan.to, strict=True):
        for item in w["items"]:
            where.setdefault(item, {})[to] = None
    amounts, order = plan.amounts(), [*choice["ordem"], "resto"]
    out = {
        "escolha": choice,
        "grupos": [{"id": k, "nome": v} for k, v in GROUPS.items()],
        "cidades": towns(empire.towns),
        "modelos": templates(),
        "completos": (character.load() or character.empty())["armazens_max"],
        "sabe": empire.known,
        "limite": empire.limit,
        "cp": plan.spent(),
        "faltam": plan.over,
        "unicos": unique_items(plan),
        "armazens": _shelves(plan),
        "itens": sorted(
            (
                {
                    "item": int(i),
                    "nome": name(i),
                    "dia": amounts.get(i) if empire.known else None,
                    "grupo": min(groups_of(int(i)), key=order.index),
                    "em": [town_name(t) for t in towns_],
                }
                for i, towns_ in where.items()
            ),
            key=lambda i: (-(i["dia"] or 0), i["nome"]),
        ),
        "trabalhadores": [
            {
                "node": w["node"],
                "nome": node_name(w["node"]),
                "cidade": town_name(w["home"]),
                "em": town_name(to),
                "itens": [name(i) for i in sorted(w["items"], key=lambda i: (-w["day"].get(i, 0), int(i)))],
            }
            for w, to in zip(plan.workers, plan.to, strict=True)
        ],
        "desviados": [
            {"nome": node_name(w["node"]), "queria": town_name(town), "em": town_name(to)}
            for w, to, (_, town) in zip(plan.workers, plan.to, plan.wants, strict=True)
            if town and town != to
        ],
        "caberia": _missing(plan) if organized else [],
        "ajuste": _lost(plan) if plan.gone else None,
        "sem_perolas": None,
        "saidas": None,
        "guardou": (result.get("cp_usado") or {}).get("armazens", 0) if choice["modo"] == "ignorar" else 0,
    }
    if organized and choice["perolas"]:
        plain = Plan(empire, {**choice, "perolas": 0}, owned)
        moved = sum(1 for to, (_, town) in zip(plain.to, plain.wants, strict=True) if town and town != to)
        out["sem_perolas"] = {"cp": plain.storage_cp, "desviados": moved}
    if organized and plan.over:
        out["saidas"] = {"cidades": _room(plan), "perolas": _pearls_needed(plan)}
    return out


def _lost(plan: Plan) -> dict:
    """What the player gives up with the nodes that leave."""
    from bdo_empire.journey_plan import name
    from bdo_empire.report_page import node_name

    empire = plan.empire
    silver = sum(w["silver"] for w in empire.workers)
    before = {i for w in empire.workers for i in w["items"]}
    after, amounts = {i for w in plan.workers for i in w["items"]}, plan.amounts()
    goals = [
        name(g["item"])
        for g in empire.result.get("goals") or []
        if g["got"] >= g["target"] * 0.999 > amounts.get(str(g["item"]), 0)
    ]
    lost = sum(w["silver"] for w in plan.gone)
    return {
        "nodes": [{"node": w["node"], "nome": node_name(w["node"]), "prata": w["silver"]} for w in plan.gone],
        "prata": lost,
        "parte": lost / silver if silver else 0.0,
        "itens": sorted(name(i) for i in before - after),
        "metas": goals,
        "cp": plan.spent(),
    }


def save(folder: Path, given) -> dict:
    """Save the choices, bring the empire's files up to date, and show the screen again."""
    old, choice = load(folder), clean(given)
    choice["ajuste"] = old["ajuste"] if (given or {}).get("ajuste") else None
    progress.save(CHOICE, choice, home=folder)
    write(folder)
    return view(folder)


def adjust(folder: Path, confirm: bool) -> dict:
    """Free the points that are missing. Only shows what would leave, until `confirm`."""
    result = progress.load(progress.RESULT, folder)
    if result is None:
        raise ValueError("calcule o império antes de organizar os armazéns")
    empire, choice = Empire(result), load(folder)
    plan = Plan(empire, choice, _slots_of(empire))
    gone = trim(plan)
    if not confirm:
        return {"previa": _lost(Plan(empire, choice, plan.owned, gone=gone))}
    choice["ajuste"] = {"feito": empire.made, "fora": gone}
    progress.save(CHOICE, choice, home=folder)
    write(folder)
    return view(folder)


def _filled(slots: dict[int, int]) -> dict[str, int]:
    """Every town, as Workerman keeps the ones left out from the empire it had open before."""
    return {str(t): slots.get(t, 0) for t in _houses()}


def final(folder: Path) -> dict | None:
    """The saved result with the warehouses as chosen. None before the first calculation.

    While the choices cost more points than there are, the empire stays as it was calculated.
    """
    result = progress.load(progress.RESULT, folder)
    if result is None:
        return None
    empire, choice = Empire(result), load(folder)
    plan = Plan(empire, choice, _slots_of(empire))
    out = copy.copy(result)
    wm = out["workerman"] = copy.deepcopy(result["workerman"])
    wm["storageP2W"] = _filled(Empire.saved_slots(result))
    wm["storagePersonal"] = _filled({})
    if plan.over and choice["modo"]:
        out["armazens"] = {**summary(Plan(empire, clean(None), gone=[])), "pendente": plan.over}
        return out
    out["armazens"] = summary(plan)
    if not choice["modo"]:
        return out
    stash = {w["node"]: receivers()[to] for w, to in zip(plan.workers, plan.to, strict=True)}
    kept = []
    for worker in wm["userWorkers"]:
        job = worker["job"]
        if isinstance(job, dict) and job.get("kind") == "plantzone":
            if int(job["pzk"]) not in stash:
                continue
            job["storage"] = stash[int(job["pzk"])]
        kept.append(worker)
    wm["userWorkers"] = kept
    if wm.get("plannedNodes"):
        wm["plannedNodes"] = sorted(plan.nodes)
    here = {ancado(), storage.ANCADO}
    wm["activateAncado"] = empire.ancado and any(
        here & {w["home"], w["town"], to} for w, to in zip(plan.workers, plan.to, strict=True)
    )
    slots = {t: plan.owned.get(t, 0) + plan.bought.get(t, 0) for t in {*plan.owned, *plan.bought}}
    wm["storageP2W"] = _filled(slots)
    wm["storagePersonal"] = _filled(plan.taken)
    out["cp_usado"] = plan.spent()
    if plan.gone:
        amounts = plan.amounts()
        out["value"] = sum(w["silver"] for w in plan.workers)
        out["nodes"] = len(kept)
        out["goals"] = [{**g, "got": amounts.get(str(g["item"]), 0.0)} for g in result["goals"]]
        out["favorecidos"] = [
            {**m, "por_dia": amounts[str(m["item"])]}
            for m in result.get("favorecidos") or []
            if amounts.get(str(m["item"]))
        ]
        out |= {"provado": False, "gap": None, "gap_prata": None}
    return out


def write(folder: Path) -> None:
    """The empire for Workerman and the report, from the result and the choices."""
    from bdo_empire import report_page

    result = final(folder)
    if result is None:
        return
    (folder / journeys.EMPIRE_FILE).write_text(
        json.dumps(result["workerman"], indent=2), encoding="utf-8"
    )
    report_page.write(folder)
