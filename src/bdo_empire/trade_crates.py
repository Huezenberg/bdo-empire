# trade_crates.py
"""Rank workshop trade crates by profit and turn chosen crates into material targets.

Pricing mirrors Workerman's trading page (TradingConfig.vue):
    sell = crate base price * (1 + distance bonus) * (1 + trade level * 0.5%)
    distance bonus = distance(craft town, trade manager) * 68e-8, capped at 150%
    transport fee = crate weight * distance * 0.18 / 60000
Trade level counts every level: Beginner 1 = 1, Master 1 = 61, Guru 1 = 91.

Material cost uses market prices (selling the materials instead is the alternative),
so "profit" is what crafting the crate adds on top of selling its inputs.
Workshop worker time and wagon CP are not included.

Usage (command line):
    python -m bdo_empire.trade_crates rank --level 91 --region sa [--out ranking.json]
"""

import argparse
import json
import math
import time
from typing import Any
from urllib.parse import urlencode

import bdo_empire.data_store as ds

WORKERMAN_FILES = [
    "house_craft_inputs.json",
    "house_craft_outputs.json",
    "house_craft_info.json",
    "houseinfo.json",
    "houseinforeceipe.json",
    "regioninfo.json",
    "origins.json",
    "destinations.json",
    "item_info.json",
    "loc.json",
]
MAX_DISTANCE_BONUS = 1.5


def load_workerman() -> dict[str, Any]:
    data = {}
    for f in WORKERMAN_FILES:
        if not ds.is_file(f):
            ds.download_json(f)
        data[f.removesuffix(".json")] = json.loads(ds.read_text(f))
    return data


def names_pt() -> dict[str, str]:
    """{English node name: Portuguese name}, for the towns in the ranking."""
    english = json.loads(ds.read_text("loc.json"))["en"]["node"]
    portuguese = json.loads(ds.read_text("nodes_pt.json"))
    return {en: portuguese.get(key, en) for key, en in english.items()}


def distance_bonus(origin: list[float], destination: list[float]) -> float:
    dist = math.hypot(origin[0] - destination[0], origin[1] - destination[1])
    return min(dist * 68 / 1e8, MAX_DISTANCE_BONUS)


def transport_fee(origin: list[float], destination: list[float], weight: float) -> float:
    dist = math.hypot(origin[0] - destination[0], origin[1] - destination[1])
    return weight * dist * 0.18 / 60000


def crate_recipes(wm: dict) -> list[str]:
    names = wm["loc"]["en"]["recipe"]
    return [
        k
        for k, v in names.items()
        if "Crate" in v and "x5" not in v.lower() and k in wm["house_craft_inputs"] and k in wm["house_craft_outputs"]
    ]


def towns_per_recipe(wm: dict) -> dict[str, set[str]]:
    """Town node keys (as in origins.json) whose houses can craft each recipe."""
    tk2tnk = {str(r["key"]): str(r["waypoint"]) for r in wm["regioninfo"].values() if r.get("waypoint")}
    ret: dict[str, set[str]] = {}
    for house in wm["houseinfo"].values():
        town = tk2tnk.get(str(house["affTown"]))
        if town is None:
            continue
        for craft_type, level in house["CraftList"].items():
            for group in wm["houseinforeceipe"].get(str(craft_type), {}).get("groups", [])[:level]:
                for rcp in group:
                    ret.setdefault(str(rcp), set()).add(town)
    return ret


def fetch_market_prices(item_keys: list[str], region: str, report=None) -> dict[str, float]:
    """Base prices from arsha.io (the same API Workerman falls back to)."""
    prices: dict[str, float] = {}
    for i in range(0, len(item_keys), 10):
        batch = item_keys[i : i + 10]
        query = urlencode([("id", k) for k in batch] + [("lang", "en")])
        content = ds.request_content(f"https://api.arsha.io/v2/{region}/item?{query}")
        if content:
            entries = json.loads(content)
            for e in entries if isinstance(entries, list) else [entries]:
                if e.get("basePrice"):
                    prices[str(e["id"])] = e["basePrice"]
        if report:  # units done, of how many
            report(min(i + 10, len(item_keys)), len(item_keys))
        time.sleep(0.3)
    return prices


def rank_crates(wm: dict, prices: dict[str, float], trade_level: int) -> list[dict]:
    """Best (craft town, trade manager) per crate recipe, sorted by profit per crate."""
    bargain = trade_level * 0.005
    item_info = wm["item_info"]
    names = wm["loc"]["en"]
    towns = towns_per_recipe(wm)

    def price(item: str) -> float:
        return prices.get(item) or item_info.get(item, {}).get("vendorPrice", math.nan)

    rows = []
    for rcp in crate_recipes(wm):
        inputs = wm["house_craft_inputs"][rcp]
        crate = str(wm["house_craft_outputs"][rcp][0])
        per_craft = wm["house_craft_info"][rcp].get("aoc", 1) or 1
        base = item_info[crate]["vendorPrice"]
        weight = item_info[crate]["weight"]
        cost = sum(price(i) * q for i, q in inputs.items()) / per_craft
        best = None
        for origin in towns.get(rcp, ()):
            if origin not in wm["origins"]:
                continue
            for dest, dpos in wm["destinations"].items():
                opos = wm["origins"][origin]
                bonus = distance_bonus(opos, dpos)
                sell = base * (1 + bonus) * (1 + bargain)
                net = sell - transport_fee(opos, dpos, weight)
                if best is None or net > best["net"]:
                    best = {"origin": origin, "destination": dest, "bonus": bonus, "sell": sell, "net": net}
        if best is None:
            continue
        rows.append(
            {
                "recipe": rcp,
                "crate": crate,
                "name": names["recipe"].get(rcp, crate),
                "craft_in": names["node"].get(best["origin"], best["origin"]),
                "deliver_to": names["node"].get(best["destination"], best["destination"]),
                "distance_bonus": round(best["bonus"], 4),
                "sell": round(best["sell"]),
                "material_cost": round(cost),
                "transport_fee": round(best["sell"] - best["net"]),
                "profit": round(best["net"] - cost),
                "inputs_per_crate": {i: q / per_craft for i, q in inputs.items()},
            }
        )
    rows.sort(key=lambda r: -r["profit"])
    return rows


def crate_material_targets(wm: dict, crates_per_day: dict[str, float]) -> dict[int, float]:
    """{recipe key: crates/day} -> {input item: quantity/day} (to expand with craft_goals)."""
    targets: dict[int, float] = {}
    for rcp, per_day in crates_per_day.items():
        rcp = str(rcp)
        per_craft = wm["house_craft_info"][rcp].get("aoc", 1) or 1
        for item, qty in wm["house_craft_inputs"][rcp].items():
            targets[int(item)] = targets.get(int(item), 0) + qty / per_craft * float(per_day)
    return targets


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["rank"])
    parser.add_argument("--level", type=int, default=91, help="trade level, Guru 1 = 91")
    parser.add_argument("--region", default="sa", help="market region for arsha.io prices")
    parser.add_argument("--out", default=None, help="write the ranking to this json file")
    args = parser.parse_args(argv)

    wm = load_workerman()
    needed = sorted({i for r in crate_recipes(wm) for i in wm["house_craft_inputs"][r]})
    prices = fetch_market_prices(needed, args.region)
    rows = rank_crates(wm, prices, args.level)
    for r in rows[:30]:
        print(
            f"{r['name'][:32]:32} {r['craft_in'][:14]:>14} -> {r['deliver_to'][:14]:14}"
            f" +{r['distance_bonus'] * 100:5.1f}%  profit {r['profit']:>9,}"
        )
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
