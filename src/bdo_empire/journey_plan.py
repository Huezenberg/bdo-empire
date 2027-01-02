# journey_plan.py
"""What a journey is made of: the player's choices, from the backpack to the optimizer.

The screens in web/jornada.js hold a journey while it is open and send it whole to save().
Everything here takes the journey's folder, so several can be looked at in one process.

    backpack  {item: share}   finished items or materials, 1 = every node that helps
    crates    {recipe: share} trade crates
    extra     {item: share}   node materials asked for directly (from the shopping list)
    buy       [item]          backpack items to buy ready, which bring no goals
    foco      culinaria | alquimia | misto | prata | None; the first three favour a whole
              profession (see profession.py) and only the backpack asks for items
    viavel    viability.py's settings; forcados are cut nodes the player wants anyway
"""

import json
import threading
import time
import unicodedata
from functools import cache
from pathlib import Path

from bdo_empire import (
    blight,
    character,
    empire_run,
    fences,
    journeys,
    lodging,
    profession,
    progress,
    viability,
    warehouses,
)

FOCUS = (*profession.OF_FOCUS, "prata")
SUGGESTIONS = {
    1407: "alquimia, o favorito do PvE",
    5960: "material escasso de escavação",
    9601: "culinária, mais acessível",
    9609: "culinária, bônus mais forte",
}
MAX_RESULTS = 60
BUDGET = (10, 2000)
DEFAULT_LEVEL = 91

_lock = threading.Lock()
_game: dict | None = None
_crates: dict = {}  # (region, level) -> (time, rows)


def fold(text: str) -> str:
    """Lowercase without accents, so "valencia" finds "Valência"."""
    norm = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in norm if not unicodedata.combining(c))


# ---------- the game's items and recipes ----------
def game() -> dict:
    """Catalog, recipes and categories. Downloaded the first time, which takes a minute."""
    global _game
    with _lock:
        if _game is None:
            from bdo_empire.wizard_data import load_everything

            try:
                _game = load_everything()
            except (OSError, RuntimeError, ValueError) as e:
                raise OSError(f"não consegui baixar a lista de itens. Confira a internet ({e})") from e
        return _game


def forget_game() -> None:
    """The items changed: read them again at the next use."""
    global _game
    with _lock:
        _game = None


def name(item) -> str:
    return game()["catalog"].get(str(item), {}).get("name") or f"Item {item}"


def card(item, hint: str = "") -> dict:
    entry = game()["catalog"].get(str(item), {})
    return {"item": int(item), "nome": name(item), "grau": entry.get("grade", 0), "dica": hint}


def search(text: str, category: str = "") -> list[dict]:
    categories, query = game()["categories"], fold(text)
    pool = (
        categories[category]
        if category in categories
        else sorted(set().union(*categories.values()), key=lambda i: fold(name(i)))
    )
    found = [i for i in pool if query in fold(name(i))]
    found.sort(key=lambda i: not fold(name(i)).startswith(query))
    return [card(i) for i in found[:MAX_RESULTS]]


def needs_of(item: int, buy: set[int] = frozenset()) -> tuple[list[int], list[int]]:
    """To make one `item`: its node materials (itself when a node drops it), and what an NPC sells."""
    from bdo_empire.craft_goals import expand_targets
    from bdo_empire.shopping import from_npc

    drops = set(game()["node_counts"])
    if item in drops:
        return [item], []
    recipes = game()["recipes"]["recipes"]
    found = expand_targets({item: 1}, recipes, drops, buy=set(buy), seller=from_npc)
    return [int(i) for i in found["items"]], [int(i) for i in found["npc"] if int(i) in drops]


def materials_of(item: int, buy: set[int] = frozenset()) -> list[int]:
    return needs_of(item, buy)[0]


def materials(items: list, buy: list) -> dict:
    from bdo_empire import data_store as ds
    from bdo_empire.craft_goals import EXTRAS_FILE

    counts, know = game()["node_counts"], ds.read_json(EXTRAS_FILE)["know"]
    out = {}
    for i in items:
        mats, npc = needs_of(int(i), set(buy))
        out[str(i)] = {
            "nodes": [{"nome": name(m), "nodes": counts.get(m, 0)} for m in mats],
            "npc": sellers(npc),
            "saber": know.get(int(i), ""),
        }
    return out


def sellers(items: list[int]) -> list[dict]:
    """What NPCs sell, by who sells it."""
    from bdo_empire.shopping import seller_of

    found: dict[str, list[str]] = {}
    for i in items:
        found.setdefault(seller_of(i) or "", []).append(name(i))
    return [{"quem": who, "itens": names} for who, names in found.items()]


# ---------- load and save ----------
def _shares(given, integer: bool = True) -> dict[str, float]:
    out = {}
    for key, value in (given or {}).items():
        out[str(int(key)) if integer else str(key)] = round(min(max(float(value), 0.0), 1.0), 2)
    return out


def clean(saved: dict) -> dict:
    """The journey as this version writes it, from what any version saved."""
    try:
        try:
            stage = progress.stage_of(saved)
        except ValueError:
            stage = progress.STAGES[0]
        text = str(saved.get("budget") or "").replace(".", "").strip()
        budget = int(text) if text.isdigit() else None
        worth = saved.get("viavel") or {}
        level = saved.get("level")
        return {
            "etapa": stage,
            "foco": saved.get("foco") if saved.get("foco") in FOCUS else None,
            "backpack": _shares(saved.get("backpack")),
            "crates": _shares(saved.get("crates"), integer=False),
            "extra": _shares(saved.get("extra")),
            "buy": sorted({int(i) for i in saved.get("buy") or []}),
            "crate_materials": {
                str(r): [int(m) for m in mats]
                for r, mats in (saved.get("crate_materials") or {}).items()
            },
            "budget": budget,
            "level": level if isinstance(level, int) and 1 <= level <= 170 else None,
            "time": saved["time"]
            if saved.get("time") in [t for _, t in empire_run.TIME_OPTIONS]
            else 900,
            "guardar": saved.get("guardar") is True,
            "cercas": saved.get("cercas") is not False,
            "viavel": {
                "ligado": worth.get("ligado") is not False,
                "fator": worth.get("fator")
                if worth.get("fator") in viability.FACTORS
                else viability.DEFAULTS["fator"],
                "forcados": sorted({int(n) for n in worth.get("forcados") or []}),
            },
        }
    except (AttributeError, TypeError, ValueError) as e:
        raise ValueError("jornada em formato desconhecido") from e


def load(folder: Path) -> dict:
    saved = progress.load(progress.JOURNEY, folder)
    if saved is None:  # versions before the journeys were saved left only the goals
        try:
            spec = json.loads((folder / "metas.json").read_text(encoding="utf-8"))
            saved = {**spec, "etapa": "Império"}
        except (OSError, TypeError, ValueError):
            saved = {}
    return clean(saved)


def save(folder: Path, data: dict) -> dict:
    plan = clean(data)
    progress.save(
        progress.JOURNEY, {"v": 2, **plan, "saved_at": time.strftime("%d/%m/%Y %H:%M")}, home=folder
    )
    return plan


def opened(folder: Path) -> dict:
    """All that the screens need when the journey opens."""
    plan = load(folder)
    profile = character.load() or character.empty()
    items = {*plan["backpack"], *map(str, SUGGESTIONS)}
    result = warehouses.final(folder)
    return {
        "plano": plan,
        "resultado": present(result) if result else None,
        "itens": [card(i) for i in items],
        "sugestoes": [card(i, hint) for i, hint in SUGGESTIONS.items()],
        "favorece": {k: [name(i) for i in profession.most_used(k)] for k in profession.KINDS},
        "npc": {k: sellers(profession.bought(k)) for k in profession.KINDS},
        "tempos": [{"nome": n, "segundos": s} for n, s in empire_run.TIME_OPTIONS],
        "fatores": viability.FACTORS,
        "personagem": {
            "cp": profile["cp"],
            "servidor": profile["servidor"],
            "recebe": character.market_kept(profile),
            "comercio": character.level_label(profile["vidas"]["comercio"]),
            "alojamentos": lodging.total(profile),
        },
        "cercas_cp": fences.cost(),
        "falas": {**blight.STAGE_LINES, **blight.REACTIONS},
    }


def present(result: dict) -> dict:
    """A result for the screen: without the empire itself, and with names."""
    from bdo_empire.report_page import describe

    return describe(result)


# ---------- trade crates ----------
def trade_level(plan: dict) -> int:
    """Workerman's number for the trade level: Meu personagem's, or the journey's own."""
    profile = character.load()
    skill = profile["vidas"]["comercio"] if profile else {"grau": None}
    if skill["grau"]:
        grades = [k for k, _, _ in character.GRADES]
        base = {"mestre": 60, "guru": 90}.get(skill["grau"], grades.index(skill["grau"]) * 10)
        return base + skill["nivel"]
    return plan["level"] or DEFAULT_LEVEL


def _ease(rows: list[dict]) -> None:
    """Easy, medium or laborious by thirds of all crates; processing steps weigh the most."""

    def score(r):
        return r["etapas"] + 0.5 * r["materiais"] + 0.3 * r["comprar"]

    scores = sorted(map(score, rows))
    low, high = scores[len(scores) // 3], scores[2 * len(scores) // 3]
    for r in rows:
        r["trabalho"] = 0 if score(r) <= low else 1 if score(r) <= high else 2


# what crates() is doing now, for the page to show
crates_progress: dict = {}


# the powder is bought, or ground from a Black Stone. Following the alchemy of a Black Stone
# filled every crate with eight materials that nobody uses for crates
BLACK_STONE_POWDER = 4901
PROCESSING = {
    "Shaking": "Agitação",
    "Grinding": "Moagem",
    "Chopping": "Corte",
    "Drying": "Secagem",
    "Filtering": "Filtragem",
    "Heating": "Aquecimento",
    "Simple Alchemy": "Alquimia Simples",
    "Simple Cooking": "Culinária Simples",
    "Alchemy": "Alquimia",
    "Cooking": "Culinária",
    "Manufacture": "Fabricação",
}
WORKSHOPS = {
    "Wood Workshop": "Oficina de Madeira",
    "Mineral Workshop": "Oficina de Minérios",
    "Mushroom Workshop": "Oficina de Cogumelos",
    "Crop Workshop": "Oficina de Produtos Agrícolas",
}


@cache
def crate_parts(recipe: str) -> dict:
    """What one crate takes: node materials, what is bought, and each step in the order to do it."""
    from bdo_empire import trade_crates as tc
    from bdo_empire.craft_goals import expand_targets
    from bdo_empire.shopping import from_npc, seller_of

    wm = _workerman()
    recipes, drops = game()["recipes"]["recipes"], set(game()["node_counts"])
    direct = tc.crate_material_targets(wm, {recipe: 1})
    parts = expand_targets(direct, recipes, drops, buy={BLACK_STONE_POWDER}, seller=from_npc)

    def listed(items):
        return [{"item": int(i), "nome": name(i), "quantos": q} for i, q in items.items()]

    by_id = {r["id"]: r for options in recipes.values() for r in options}
    steps = []
    for key, step in reversed(parts["crafts"].items()):  # what goes into another comes first
        made, runs = by_id[key], step["runs"]
        steps.append(
            {
                "como": PROCESSING.get(step["kind"], step["kind"]),
                "usa": listed({i: q * runs for i, q, _ in made["in"]}),
                "faz": {"nome": name(step["item"]), "quantos": made["out"] * runs},
            }
        )
    kinds = wm["loc"]["en"]["housetype"]
    house = next(
        (
            WORKSHOPS[kinds[kind]]
            for kind, craft in wm["houseinforeceipe"].items()
            if kinds.get(kind) in WORKSHOPS and any(recipe in map(str, g) for g in craft["groups"])
        ),
        None,
    )
    return {
        "mats": [int(i) for i in parts["items"]],
        "nodes": listed(parts["items"]),
        "npc": [{**m, "quem": seller_of(m["item"])} for m in listed(parts["npc"])],
        "comprar": listed(parts["buy"]),
        "passos": steps,
        "direto": listed(direct),
        "oficina": house,
    }


@cache
def _workerman() -> dict:
    from bdo_empire import trade_crates as tc

    return tc.load_workerman()


def crates(level: int, region: str) -> list[dict]:
    """Every trade crate by profit, with the node materials that each one brings."""
    kept = _crates.get((region, level))
    if kept and time.time() - kept[0] < 3600:
        return kept[1]
    from bdo_empire import trade_crates as tc

    def tell(text, done=0, total=0):
        crates_progress.update(texto=text, feito=done, total=total)

    tell("Lendo os dados do jogo")
    wm = _workerman()
    needed = sorted({i for r in tc.crate_recipes(wm) for i in wm["house_craft_inputs"][r]})
    towns = tc.names_pt()
    rows = []
    tell("Vendo os preços do mercado", 0, len(needed))
    prices = tc.fetch_market_prices(
        needed, region, lambda done, total: tell("Vendo os preços do mercado", done, total)
    )
    tell("Calculando a melhor rota de cada caixa")
    ranked = tc.rank_crates(wm, prices, level)
    for n, r in enumerate(ranked, 1):
        tell("Somando os materiais de cada caixa", n, len(ranked))
        parts = crate_parts(r["recipe"])
        rows.append(
            {
                "receita": r["recipe"],
                "item": int(r["crate"]),
                "nome": name(r["crate"]),
                "lugar": n,
                "fazer": towns.get(r["craft_in"], r["craft_in"]),
                "entregar": towns.get(r["deliver_to"], r["deliver_to"]),
                "bonus": r["distance_bonus"],
                "lucro": r["profit"],
                "mats": parts["mats"],
                "materiais": len(parts["mats"]),
                "etapas": len(parts["passos"]),
                "comprar": len(parts["comprar"]) + len(parts["npc"]),
                "receitas": {k: parts[k] for k in ("nodes", "npc", "comprar", "passos", "direto")},
                "oficina": parts["oficina"],
            }
        )
    if rows:
        _ease(rows)
        _crates[(region, level)] = time.time(), rows
    return rows


# ---------- goals ----------
def goal_shares(plan: dict) -> dict[str, float]:
    """{node material: share of its nodes} from everything in the plan, the largest wins."""
    shares: dict[int, float] = {}

    def put(mats, share):
        for m in mats:
            if share > 0:
                shares[m] = max(shares.get(m, 0.0), share)

    buy = set(plan["buy"])
    for item, share in plan["backpack"].items():
        if int(item) not in buy:
            put(materials_of(int(item), buy), share)
    for recipe, share in plan["crates"].items():
        try:  # what older versions saved had the materials of a Black Stone too
            mats = crate_parts(recipe)["mats"]
        except KeyError:
            mats = plan["crate_materials"].get(recipe, [])
        put(mats, share)
    for item, share in plan["extra"].items():
        put([int(item)], share)
    return {str(k): v for k, v in sorted(shares.items(), key=lambda x: -x[1])}


def job(folder: Path) -> dict:
    """What the optimizer needs to run this journey. ValueError when something is missing."""
    plan = load(folder)
    profile = character.load() or character.empty()
    budget = plan["budget"] or profile["cp"]
    if not budget or not BUDGET[0] <= budget <= BUDGET[1]:
        raise ValueError(f"informe os seus pontos de contribuição, entre {BUDGET[0]} e {BUDGET[1]}")
    if plan["cercas"]:
        budget -= fences.cost()["cp"]
    if budget < BUDGET[0]:
        raise ValueError("as cercas usam quase todos os seus pontos de contribuição")
    shares = goal_shares(plan)
    (folder / "goals.json").write_text(
        json.dumps(
            {"items": {}, "shares": shares, "names": {k: name(k) for k in shares}},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    worth = plan["viavel"]
    return {
        "cp": budget,
        "metas": shares,
        "foco": plan["foco"],
        "favorecidos": profession.weights(plan["foco"]),
        "escolhidos": [int(i) for i in plan["backpack"] if i in shares and int(i) not in plan["buy"]],
        "servidor": profile["servidor"],
        "recebe": 1.0 if plan["guardar"] else character.market_kept(profile),
        "limite": plan["time"],
        "alojamentos": lodging.total(profile),
        "pacote": profile["pacote_valor"],
        "armazens": character.slots(profile),
        "ignorar_armazens": warehouses.load(folder)["modo"] == "ignorar",
        "viavel": {
            "fator": worth["fator"],
            "prata": viability.DEFAULTS["prata"],
            "forcados": worth["forcados"],
        }
        if worth["ligado"]
        else None,
    }


