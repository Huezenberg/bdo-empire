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
from typing import Any

import bdo_empire.data_store as ds
from bdo_empire.craft_goals import expand_targets, node_items

NPC_FILE = "npc_prices.json"
ITEM_URL = "https://bdocodex.com/us/item/{item}/"
_BUY = re.compile(r"Buy price:\s*([\d,'.]+)")


def parse_item_page(html: str) -> dict[str, Any]:
    m = _BUY.search(html)
    price = float(re.sub(r"[^\d]", "", m.group(1))) if m else None
    return {"npc": "Sold by NPC" in html, "price": price}


def npc_prices(items: list[int], progress=None) -> dict[str, dict]:
    cache = ds.read_json(NPC_FILE) if ds.is_file(NPC_FILE) else {}
    cache = {str(k): v for k, v in cache.items()}
    missing = [str(i) for i in items if str(i) not in cache]
    for n, item in enumerate(missing, 1):
        if progress:
            progress(n, len(missing))
        html = ds.request_content(ITEM_URL.format(item=item))
        if html:
            cache[item] = parse_item_page(html)
    if missing:
        ds.write_json(NPC_FILE, json.dumps(cache))
    return {str(i): cache.get(str(i), {"npc": False, "price": None}) for i in items}


def build_shopping(
    crafts: dict[int, float],
    recipes: dict,
    shares: dict[str, float] | None = None,
    buy: set[int] | None = None,
    region: str = "sa",
    progress=None,
) -> dict[str, Any]:
    """Total materials for `crafts` ({item: units to craft}) with prices and goal coverage."""
    shares = {str(k): v for k, v in (shares or {}).items()}
    result = expand_targets(
        {int(k): float(v) for k, v in crafts.items() if v > 0},
        recipes,
        node_items(),
        buy=buy,
    )
    to_buy = [int(i) for i in result["buy"]]
    node_mats = [int(i) for i in result["items"]]
    info = npc_prices(to_buy + node_mats, progress)
    market_needed = [str(i) for i in to_buy if not info[str(i)]["npc"]]
    market = {}
    if market_needed:
        from bdo_empire.trade_crates import fetch_market_prices

        try:
            market = fetch_market_prices(market_needed, region)
        except Exception:  # noqa: BLE001
            market = {}
    lines = []
    total = 0.0
    for item, qty in result["buy"].items():
        entry = info[str(item)]
        if entry["npc"] and entry["price"]:
            source, unit = "npc", entry["price"]
        elif str(item) in market:
            source, unit = "market", float(market[str(item)])
        else:
            source, unit = "unknown", None
        cost = unit * qty if unit else 0.0
        total += cost
        lines.append(
            {
                "item": int(item),
                "qty": qty,
                "source": source,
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
            }
        )
    nodes.sort(key=lambda n: (n["covered"], -n["qty"]))
    return {
        "buy": lines,
        "nodes": nodes,
        "total": round(total),
        "crafts": result["crafts"],
    }
