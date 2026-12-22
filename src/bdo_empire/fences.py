# fences.py
"""The fence simulator: what to plant, where, and how each fence looks.

Crop temperatures come from BDO Codex, node by node (data/cultivos.json). Since the patch of
4 June 2026 only temperature sets the growth time: 20, 21 or 22 hours. Yields are the averages
measured by BDFoundry after that patch, for one harvest. Workers are assumed in every fence:
they prune and water, so one harvest a day is what the player still does by hand.
"""

import json
from functools import cache

from bdo_empire import character, progress
from bdo_empire import data_store as ds

FILE = "cercas"
MAX_FENCES = 10

# key: name, slots, CP each, most of it, note
KINDS = {
    "abundancia": ("Cerca da Abundância", 10, 0, 8, "paga, até 8 por família"),
    "finto": ("Cerca Resistente de Finto", 10, 0, 1, "de missão"),
    "clow": ("Cerca Lua Minguante de Clow", 10, 0, 1, "de missão"),
    "dura": ("Cerca Dura", 10, 10, 10, "10 CP"),
    "lua": ("Cerca Lua Minguante", 10, 10, 10, "10 CP, pede Cultivo Mestre 1"),
    "comum": ("Cerca Comum", 7, 6, 10, "6 CP"),
    "pequena": ("Cerca Pequena", 4, 3, 10, "3 CP"),
}

# key: name, slots each seed takes, average harvest of one seed, grade of the crop
SEEDS = {
    "magica": ("Mágica", 5, 750, "especial"),
    "especial": ("Especial", 1, 150, "especial"),
    "alta": ("Alta qualidade", 1, 250, "alta"),
    "comum": ("Comum", 1, 325, "comum"),
}
GRADES = {"comum": "", "alta": " de alta qualidade", "especial": " especial"}
# crops whose better grades are traded for more common ones: 1 special = 2 high quality = 4
TRADED = {7301, 7302, 7303, 7305}
WORTH = {"comum": 1, "alta": 2, "especial": 4}


@cache
def _data() -> dict:
    return json.loads(ds.read_text("cultivos.json"))


@cache
def _crops() -> dict[int, dict]:
    return {c["item"]: c for c in _data()["cultivos"]}


@cache
def _town_names() -> dict[int, str]:
    names = json.loads(ds.read_text("nodes_pt.json"))
    return {t["node"]: names[str(t["node"])] for t in _data()["cidades"]}


def hours(item: int, temperature: int) -> int:
    """Growth time where it is this warm; at the edge of two ranges, the better one."""
    return min(h for low, high, h in _crops()[item]["horas"] if low <= temperature <= high)


# ---------- the player's fences ----------
def clean(data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("formato desconhecido")
    try:
        owned = {
            k: min(max(int((data.get("cercas") or {}).get(k) or 0), 0), KINDS[k][3]) for k in KINDS
        }
        wanted = {
            str(int(i)): round(float(q), 2)
            for i, q in (data.get("receitas") or {}).items()
            if 0 < float(q) <= 1_000_000
        }
    except (AttributeError, TypeError, ValueError) as e:
        raise ValueError("use só números") from e
    if sum(owned.values()) > MAX_FENCES:
        raise ValueError(f"o jogo deixa ter até {MAX_FENCES} cercas ao mesmo tempo")
    return {
        "cercas": owned,
        "receitas": wanted,
        "semente": data.get("semente") if data.get("semente") in SEEDS else "auto",
        "cidade": data.get("cidade") if data.get("cidade") in _town_names() else None,
    }


def load() -> dict:
    try:
        return clean(progress.load(FILE) or {})
    except ValueError:
        return clean({})


def save(data) -> dict:
    owned = clean(data)
    progress.save(FILE, owned)
    return owned


def cost() -> dict:
    """CP the fences take from the nodes: their rent and a bed for each worker."""
    owned = load()["cercas"]
    n = sum(owned.values())
    rent = sum(KINDS[k][2] * q for k, q in owned.items())
    return {"cercas": n, "aluguel": rent, "trabalhadores": n, "cp": rent + n}


def options() -> dict:
    return {
        "tipos": [
            {"id": k, "nome": n, "espacos": s, "cp": cp, "max": m, "nota": note}
            for k, (n, s, cp, m, note) in KINDS.items()
        ],
        "sementes": [{"id": k, "nome": v[0]} for k, v in SEEDS.items()],
        "cidades": [{"id": k, "nome": n} for k, n in _town_names().items()],
        "max": MAX_FENCES,
    }


# ---------- one fence ----------
def _filling(item: int, slots: int, seed: str) -> dict:
    """A fence of `slots` full of one crop. `vale` counts better grades as common ones."""
    layout, harvest = [], {}
    left = slots
    for kind in (seed, "especial") if seed == "magica" else (seed,):
        _, size, amount, grade = SEEDS[kind]
        n = left // size
        layout += [{"semente": kind, "ocupa": size}] * n
        harvest[grade] = harvest.get(grade, 0) + n * amount
        left -= n * size
    worth = WORTH if item in TRADED else dict.fromkeys(WORTH, 1)
    return {
        "plantas": layout,
        "colhe": harvest,
        "vale": sum(q * worth[g] for g, q in harvest.items()),
    }


def _best_filling(item: int, slots: int, seed: str) -> dict:
    if seed != "auto":
        return _filling(item, slots, seed)
    # most crop first; between equals, the one with fewer seeds to plant and harvest
    return max(
        (_filling(item, slots, s) for s in SEEDS), key=lambda f: (f["vale"], -len(f["plantas"]))
    )


def _towns_for(item: int) -> list[dict]:
    """Every town by growth time; between equals, the usual farming towns come first."""
    names = _town_names()
    towns = [
        {"id": t["node"], "nome": names[t["node"]], "horas": hours(item, t["temperatura"]),
         "temperatura": t["temperatura"], "agua": t["agua"]}
        for t in _data()["cidades"]
    ]  # fmt: skip
    return sorted(towns, key=lambda t: t["horas"])


# ---------- the plan ----------
def _needs(wanted: dict[str, float]) -> tuple[dict[int, float], set[int]]:
    """Units a day of each crop that the recipes take, and which of them nodes also bring."""
    from bdo_empire.craft_goals import expand_targets
    from bdo_empire.journey_plan import game

    drops = set(game()["node_counts"])
    parts = expand_targets(
        {int(i): q for i, q in wanted.items()}, game()["recipes"]["recipes"], drops
    )
    needs = {}
    for source in ("items", "buy"):
        for item, qty in parts[source].items():
            if int(item) in _crops():
                needs[int(item)] = needs.get(int(item), 0) + qty
    return needs, drops


def _stock(items: list[int]) -> dict[int, int] | None:
    from bdo_empire.empire_run import _arsha

    region = (character.load() or character.empty())["servidor"]
    found = {}
    try:
        for i in range(0, len(items), 10):
            found |= _arsha(region, [str(i) for i in items[i : i + 10]])
    except (OSError, ValueError):
        return None
    return {i: found.get(str(i), (0, 0))[1] for i in items}


def plan(data) -> dict:
    """Which crop goes in each fence, for the recipes and fences in `data`."""
    from bdo_empire.journey_plan import name

    owned = clean(data)
    needs, drops = _needs(owned["receitas"])
    stock = _stock(list(needs)) if needs else {}
    crops = {}
    for item, qty in needs.items():
        short = stock is None or stock[item] < qty
        # what can't be bought nor worked for comes first, what the market has comes last
        crops[item] = {
            "item": item,
            "nome": name(item),
            "precisa": qty,
            "estoque": None if stock is None else stock[item],
            "falta": short,
            "de_node": item in drops,
            "ordem": 2 if not short else 1 if item in drops else 0,
            "produz": 0.0,
            "cidades": _towns_for(item),
        }

    fences = []
    kinds = [k for k in KINDS for _ in range(owned["cercas"][k])]
    for kind in sorted(kinds, key=lambda k: -KINDS[k][1]) if crops else []:
        open_ = [c for c in crops.values() if c["produz"] < c["precisa"]]
        first = min(c["ordem"] for c in open_ or crops.values())
        crop = min(
            (c for c in open_ or crops.values() if c["ordem"] == first),
            key=lambda c: c["produz"] / c["precisa"],
        )
        filling = _best_filling(crop["item"], KINDS[kind][1], owned["semente"])
        crop["produz"] += filling["vale"]
        towns = crop["cidades"]
        ideal = [t for t in towns if t["horas"] == towns[0]["horas"]]
        town = next((t for t in ideal if t["id"] == owned["cidade"]), towns[0])
        fences.append(
            {
                "tipo": KINDS[kind][0],
                "espacos": KINDS[kind][1],
                "item": crop["item"],
                "nome": crop["nome"],
                "cidade": town["nome"],
                "horas": town["horas"],
                "plantas": filling["plantas"],
                "colhe": [
                    {"nome": crop["nome"] + GRADES[g], "por_dia": q}
                    for g, q in filling["colhe"].items()
                    if q
                ],
                "vale": filling["vale"],
            }
        )
    return {
        "cercas": fences,
        "cultivos": sorted(crops.values(), key=lambda c: (c["ordem"], -c["precisa"])),
        "mercado": stock is not None,
        "custo": cost(),
    }
