# fences.py
"""The fence simulator: what to plant, where, and how each fence looks.

Crop temperatures come from BDO Codex, node by node (data/cultivos.json). Since the patch of
4 June 2026 only temperature sets the growth time: 20, 21 or 22 hours. Yields are the averages
measured by BDFoundry after that patch, for one harvest. Workers are assumed in every fence:
they prune and water, so one harvest a day is what the player still does by hand.
"""

import json
from functools import cache
from math import ceil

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

# What each grade is worth in a recipe, and which crops replace each other there. From the
# community's Material Substitution table: a recipe that asks 5 takes 1 special, 2 high quality
# or 5 common, and what goes over is lost.
SPICE = {"comum": 1, "alta": 3, "especial": 18}
MUSHROOM = {"comum": 1, "alta": 18, "especial": 108}
SHARED = {
    "Legumes": ((7311, 7312, 7306, 7318, 7309), {"comum": 1, "alta": 6, "especial": 36}),
    "Frutas": (
        (7304, 7307, 7313, 7314, 7315, 7316, 7317, 7360),
        {"comum": 1, "alta": 6, "especial": 36},
    ),
    "Flores": ((7308, 7319, 7320), {"comum": 1, "alta": 6, "especial": 36}),
    "Grãos": ((7001, 7002, 7003, 7004, 7005), SPICE),
}
ALONE = (
    dict.fromkeys((7301, 7302, 7303, 7305), SPICE)
    | dict.fromkeys(range(5401, 5407), SPICE)
    | dict.fromkeys(range(5407, 5421), MUSHROOM)
)
WHITE = {"comum": 1}  # only the crop itself will do
REPLACING = {"Cooking", "Alchemy"}  # processing takes the exact item
# the seed vendor gives this many of a lower grade for one of a better one, only for these
TRADED = {7301, 7302, 7303, 7305}
TRADES = {"especial": (("alta", 2), ("comum", 4)), "alta": (("comum", 2),)}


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


# ---------- what the recipes ask ----------
def _group(item: int, kind: str) -> tuple[tuple[int, ...], dict[str, int]]:
    """The crops that can take the place of this one in a recipe, and the worth of each grade."""
    if kind in REPLACING:
        for members, worth in SHARED.values():
            if item in members:
                return members, worth
        if item in ALONE:
            return (item,), ALONE[item]
    return (item,), WHITE


def _needs(wanted: dict[str, float]) -> tuple[list[dict], set[int]]:
    """What the recipes take a day of each group of crops, and the items that nodes drop.

    `por_dia` is how many of each grade would do for a whole day, rounding up in every craft.
    """
    from bdo_empire.craft_goals import expand_targets
    from bdo_empire.journey_plan import game

    recipes, drops = game()["recipes"]["recipes"], set(game()["node_counts"])
    parts = expand_targets({int(i): q for i, q in wanted.items()}, recipes, drops)
    leaves = {int(i) for source in ("items", "buy") for i in parts[source]}
    found: dict[tuple, dict] = {}

    def ask(item, kind, crafts, each):
        members, worth = _group(item, kind)
        if not any(m in _crops() for m in members):
            return
        need = found.setdefault(
            (members, len(worth)),
            {"itens": {}, "membros": members, "vale": worth, "por_dia": dict.fromkeys(worth, 0.0)},
        )
        need["itens"][item] = need["itens"].get(item, 0.0) + crafts * each
        for grade, value in worth.items():
            need["por_dia"][grade] += crafts * ceil(each / value)

    for recipe_id, craft in parts["crafts"].items():
        recipe = next(r for r in recipes[craft["item"]] if r["id"] == recipe_id)
        for item, each, _ in recipe["in"]:
            if int(item) in leaves:
                ask(int(item), craft["kind"], craft["runs"], each)
    made = {c["item"] for c in parts["crafts"].values()}
    for item, qty in wanted.items():  # a crop asked by itself
        if int(item) not in made:
            ask(int(item), "", float(qty), 1)
    return list(found.values()), drops


def _days(item: int, grade: str, amount: float, need: dict) -> tuple[float, str]:
    """Days of the recipes that this much lasts, and the grade it is best used as."""
    ways = [(grade, 1), *(TRADES.get(grade, ()) if item in TRADED else ())]
    return max(
        ((amount * n / need["por_dia"][g], g) for g, n in ways if g in need["por_dia"]),
        default=(0.0, grade),
    )


# ---------- one fence ----------
def _filling(item: int, slots: int, seed: str, need: dict) -> dict:
    """A fence of `slots` full of one crop, and for how many days one harvest feeds the recipes."""
    layout, harvest = [], {}
    left = slots
    for kind in (seed, "especial") if seed == "magica" else (seed,):
        _, size, amount, grade = SEEDS[kind]
        n = left // size
        layout += [{"semente": kind, "ocupa": size}] * n
        if n:
            harvest[grade] = harvest.get(grade, 0) + n * amount
        left -= n * size
    used = {g: _days(item, g, q, need) for g, q in harvest.items()}
    return {
        "plantas": layout,
        "colhe": harvest,
        "dias": sum(days for days, _ in used.values()),
        "uso": [_use(item, g, as_, need) for g, (_, as_) in used.items()],
    }


def _use(item: int, grade: str, as_: str, need: dict) -> str:
    names = {"comum": "comuns", "alta": "de alta qualidade", "especial": "especiais"}
    if as_ != grade:
        n = dict(TRADES[grade])[as_]
        return f"No vendedor de sementes, troque cada {GRADES[grade].strip()} por {n} {names[as_]}."
    worth = need["vale"].get(grade)
    if worth is None:
        return f"A receita não aceita o tipo {GRADES[grade].strip()}."
    if grade == "comum":
        return ""
    return f"Na receita, 1 {GRADES[grade].strip()} vale até {worth} comuns."


def _best_filling(item: int, slots: int, seed: str, need: dict) -> dict:
    if seed != "auto":
        return _filling(item, slots, seed, need)
    # the longest lasting first; between equals, the one with fewer seeds to plant and harvest
    return max(
        (_filling(item, slots, s, need) for s in SEEDS),
        key=lambda f: (round(f["dias"], 6), -len(f["plantas"])),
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


def _on_sale(need: dict, stock: dict[int, int]) -> tuple[float, int | None]:
    """Days that the market could supply, whatever the crop and grade, and its best offer."""
    offers = {}
    for member in need["membros"]:
        for grade in GRADES:
            i = member if grade == "comum" else _crops().get(member, {}).get(grade)
            if i:
                offers[i] = _days(member, grade, stock.get(i, 0), need)[0]
    best = max(offers, key=lambda i: offers[i])
    asked = next((i for i in need["itens"] if offers.get(i, 0) >= 1), best)
    return sum(offers.values()), asked if offers[asked] else None


def plan(data) -> dict:
    """Which crop goes in each fence, for the recipes and fences in `data`.

    What an NPC sells never takes a fence, and neither does what its crop can replace.
    """
    from bdo_empire.journey_plan import name
    from bdo_empire.shopping import npc_prices

    owned = clean(data)
    needs, drops = _needs(owned["receitas"])
    ids = {m for n in needs for m in n["membros"]}
    npc = npc_prices(sorted(ids)) if ids else {}
    from_npc = {i for i in ids if npc[str(i)]["npc"]}
    better = {
        c[g] for i in ids if (c := _crops().get(i)) for g in ("alta", "especial") if c.get(g)
    }
    stock = _stock(sorted(ids | better)) if needs else {}
    crops, bought = [], []
    for need in needs:
        asked = sorted(need["itens"], key=lambda i: -need["itens"][i])
        qty = sum(need["itens"].values())
        sellers = [i for i in need["membros"] if i in from_npc]
        if sellers:
            pick = next((i for i in asked if i in from_npc), sellers[0])
            bought.append(
                {
                    "nome": ", ".join(name(i) for i in asked),
                    "precisa": qty,
                    "compre": name(pick),
                    "preco": npc[str(pick)]["price"],
                }
            )
            continue
        # the crop the recipe names when it grows in fences, or one that replaces it
        item = next((i for i in asked if i in _crops()), None) or min(
            (m for m in need["membros"] if m in _crops()), key=lambda m: _towns_for(m)[0]["horas"]
        )
        on_sale, offer = (None, None) if stock is None else _on_sale(need, stock)
        short = on_sale is None or on_sale < 1
        # corn to grind and corn to cook with are two needs: grinding takes no replacement
        exact = len(need["vale"]) == 1 and len(_group(item, "Cooking")[1]) > 1
        worked = any(m in drops for m in need["membros"])
        # what can't be bought nor worked for comes first, what the market has comes last
        crops.append(
            {
                "item": item,
                "nome": name(item) + (" para processar" if exact else ""),
                "no_lugar_de": [name(i) for i in asked if i != item],
                "precisa": qty,
                "mercado_dias": on_sale,
                "compre": name(offer) if offer else None,
                "falta": short,
                "de_node": worked,
                "ordem": 2 if not short else 1 if worked else 0,
                "dias": 0.0,
                "cidades": _towns_for(item),
                "need": need,
            }
        )

    fences = []
    kinds = [k for k in KINDS for _ in range(owned["cercas"][k])]
    for kind in sorted(kinds, key=lambda k: -KINDS[k][1]) if crops else []:
        open_ = [c for c in crops if c["dias"] < 1]
        first = min(c["ordem"] for c in open_ or crops)
        crop = min((c for c in open_ or crops if c["ordem"] == first), key=lambda c: c["dias"])
        filling = _best_filling(crop["item"], KINDS[kind][1], owned["semente"], crop["need"])
        crop["dias"] += filling["dias"]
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
                    {"nome": name(crop["item"]) + GRADES[g], "por_dia": q}
                    for g, q in filling["colhe"].items()
                ],
                "uso": [u for u in filling["uso"] if u],
            }
        )
    for crop in crops:
        del crop["need"]
    return {
        "cercas": fences,
        "cultivos": sorted(crops, key=lambda c: (c["ordem"], -c["precisa"])),
        "npc": bought,
        # the site with the NPC prices didn't answer about these
        "npc_sem_resposta": sorted(name(i) for i in ids if npc[str(i)].get("unknown")),
        "mercado": stock is not None,
        "custo": cost(),
    }
