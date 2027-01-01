# shopping.py
"""Shopping list for a crafting session: NPC prices from bdocodex, market prices from arsha.io.

    build_shopping({1399: 3000}, recipes, shares, region="sa")

expands the crafts (same rules as craft_goals), then prices every item that is
neither dropped by a worker node nor craftable:
  - "npc": bdocodex marks it "Sold by NPC" -> its NPC buy price,
  - "market": otherwise the central market base price (arsha.io),
  - "unknown": no price found.
Node materials are checked against the goals file shares ("covered" or not).
NPC prices are cached in the data folder (npc_prices.json).
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from typing import Any

import bdo_empire.data_store as ds
from bdo_empire import character, progress
from bdo_empire.craft_goals import expand_targets, node_items

NPC_FILE = "npc_prices.json"
SAVED = "compras"
ITEM_URL = "https://bdocodex.com/us/item/{item}/"
_BUY = re.compile(r"Buy price:\s*([\d,'.]+)")


def parse_item_page(html: str) -> dict[str, Any]:
    m = _BUY.search(html)
    price = float(re.sub(r"[^\d]", "", m.group(1))) if m else None
    return {"npc": "Sold by NPC" in html, "price": price}


def npc_prices(items: list[int]) -> dict[str, dict]:
    cache = ds.read_json(NPC_FILE) if ds.is_file(NPC_FILE) else {}
    # what came with the program first: a file from before may hold wrong answers
    cache = {str(k): v for k, v in cache.items()} | ds.codex("npc")
    missing = [str(i) for i in items if str(i) not in cache]
    with ThreadPoolExecutor(max_workers=6) as pool:
        pages = pool.map(lambda i: ds.request_content(ITEM_URL.format(item=i)), missing)
        for item, html in zip(missing, pages):
            if html and "get_jhash" not in html:  # not the page that asks for a browser
                cache[item] = parse_item_page(html)
    if missing:
        ds.write_json(NPC_FILE, json.dumps(cache))
    return {str(i): cache.get(str(i), {"npc": False, "price": None, "unknown": True}) for i in items}


# who sells what a node could bring, as the player finds them in the game
SELLERS = {
    "Milano Belucci, em Calpheon": (7304, 7312, 7313, 7314, 7315, 7316, 7317),
    "Brandio, em Calpheon": range(5407, 5415),
    "Nieves, em Calpheon": range(5401, 5406),
    "vendedor de mercadorias gerais, em Arehaza": (6656,),
    "Cozinheira Chefe ou Ah Ryeong, na Terra do Amanhecer": (821498, 821499, 9079, 9080, 9082, 9083),
}


@cache
def sold() -> dict[int, float]:
    """{item: price} of all that an NPC is known to sell, without asking any site."""
    return {int(i): e["price"] or 0 for i, e in ds.codex("npc").items() if e["npc"]}


def seller_of(item: int) -> str | None:
    return next((who for who, items in SELLERS.items() if item in items), None)


@cache
def from_npc(item: int, kind: str = "") -> int | None:
    """What to buy from an NPC for a recipe that asks this item: itself, or the cheapest that
    the recipe takes in its place (paprika for any vegetable). None when no NPC helps."""
    from bdo_empire import fences

    if item in sold():
        return item
    same = [i for i in fences.group(item, kind)[0] if i in sold()]
    return min(same, key=lambda i: (sold()[i], i), default=None)


def build_shopping(
    crafts: dict[int, float],
    recipes: dict,
    shares: dict[str, float] | None = None,
    buy: set[int] | None = None,
    region: str = "sa",
) -> dict[str, Any]:
    """Total materials for `crafts` ({item: units to craft}) with prices and goal coverage."""
    shares = {str(k): v for k, v in (shares or {}).items()}
    result = expand_targets(
        {int(k): float(v) for k, v in crafts.items() if v > 0},
        recipes,
        node_items(),
        buy=(buy or set()) | (sold().keys() - node_items()),  # no one makes salt that costs 20
    )
    to_buy = [int(i) for i in result["buy"]]
    node_mats = [int(i) for i in result["items"]]
    info = npc_prices(to_buy + node_mats)
    market_needed = [str(i) for i in to_buy if not info[str(i)]["npc"]]
    market = {}
    if market_needed:
        from bdo_empire.empire_run import _arsha

        try:
            for i in range(0, len(market_needed), 20):
                market |= _arsha(region, market_needed[i : i + 20])
        except Exception:  # noqa: BLE001
            pass  # what was read so far still counts
    lines = []
    total = 0.0
    for item, qty in result["buy"].items():
        entry = info[str(item)]
        if entry["npc"] and entry["price"]:
            source, unit = "npc", entry["price"]
        elif str(item) in market:
            source, unit = "market", float(market[str(item)][0])
        else:
            source, unit = "unknown", None
        cost = unit * qty if unit else 0.0
        total += cost
        lines.append(
            {
                "item": int(item),
                "qty": qty,
                "source": source,
                "quem": seller_of(int(item)) if source == "npc" else None,
                "stock": market[str(item)][1] if source == "market" else None,
                "unit": unit,
                "cost": round(cost),
            }
        )
    nodes = []
    for item, qty in result["items"].items():
        entry = info[str(item)]
        npc = entry["price"] if entry["npc"] and entry["price"] else None
        nodes.append(
            {
                "item": int(item),
                "qty": qty,
                "covered": str(item) in shares,
                "npc_price": npc,
                "quem": seller_of(int(item)),
            }
        )
    nodes.sort(key=lambda n: (n["covered"], -n["qty"]))
    return {
        "buy": lines,
        "nodes": nodes,
        "total": round(total),
        "crafts": result["crafts"],
    }


# ---------- the shopping list of Utilidades ----------
def _amounts(given) -> dict[str, float]:
    try:
        return {str(int(i)): float(q) for i, q in (given or {}).items() if 0 < float(q) <= 1e9}
    except (AttributeError, TypeError, ValueError) as e:
        raise ValueError("use só números nas quantidades") from e


def saved() -> dict:
    from bdo_empire.journey_plan import card

    data = progress.load(SAVED) or {}
    crafts = _amounts(data.get("receitas"))
    return {
        "receitas": crafts,
        "jornada": data.get("jornada"),
        "lista": data.get("lista"),
        "itens": [card(i) for i in crafts],
    }


def calculate(data: dict) -> dict:
    """Price everything the crafts take, compare it with a journey when one is given."""
    from bdo_empire import journey_plan, journeys

    crafts, journey = _amounts(data.get("receitas")), data.get("jornada") or None
    if not crafts:
        raise ValueError("diga quantos vai fazer de pelo menos uma receita")
    shares = {}
    if journey:
        shares = journey_plan.goal_shares(journey_plan.load(journeys.path(journey)))
    region = (character.load() or character.empty())["servidor"]
    recipes = journey_plan.game()["recipes"]["recipes"]
    result = build_shopping({int(i): q for i, q in crafts.items()}, recipes, shares, region=region)
    for line in (*result["buy"], *result["nodes"]):
        line["nome"] = journey_plan.name(line["item"])
    listed = {k: result[k] for k in ("buy", "nodes", "total")}
    progress.save(SAVED, {"receitas": crafts, "jornada": journey, "lista": listed})
    return listed
