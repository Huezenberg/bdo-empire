# craft_goals.py
"""Turn crafting targets (e.g. "1 Harmony Draught per day") into daily node item goals.

Recipes come from bdocodex's public recipe lists (cooking, alchemy and the
processing/simple-crafting "mrecipes"). They are downloaded on demand into the
local data folder (not committed) and re-used until `refresh=True`.

Each recipe is expanded recursively until an ingredient is either:
  - dropped by a worker node (plantzone_drops.json): it becomes an item goal, or
  - not craftable / listed in `buy`: it goes to the shopping list.

Usage (command line):
    python -m bdo_empire.craft_goals targets.json goals.json

targets.json:
    {
      "targets": {"1399": 1, "9601": 10, "9609": 10},   # item key -> crafted units per day
      "crates": {"9609": 5},                            # optional: workshop crate recipe -> crates per day
      "buy": [9001, 9059],                              # optional: never expand these
      "recipe_choice": {"6656": "mrecipe-123"}          # optional: force a recipe per item
    }

The output file is accepted by the optimizer's "Item Goals" input.
"""

import json
import re
import sys
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import bdo_empire.data_store as ds

CODEX_URL = "https://bdocodex.com/query.php?{query}&l=us"
CODEX_DATASETS = {
    "cooking": "a=recipes&type=culinary&id=1",
    "alchemy": "a=recipes&type=alchemy&id=1",
    "mrecipes": "a=mrecipes&id=1",
}
RECIPES_FILE = "codex_recipes.json"
EXTRAS_FILE = "receitas_extras.json"  # what the site's lists lack, and who teaches each recipe

# When an item has several recipes the first kind in this list wins, unless overridden.
KIND_PRIORITY = [
    "Cooking",
    "Alchemy",
    "Simple Alchemy",
    "Simple Cooking",
    "Grinding",
    "Chopping",
    "Drying",
    "Filtering",
    "Heating",
    "Shaking",
    "Manufacture",
]
# Kinds that never make sense for a node-based plan (e.g. Imperial packaging of the same item).
SKIPPED_KINDS = {"Imperial Cuisine", "Imperial Alchemy", "Guild Processing"}

_ITEM = re.compile(r'item--(\d+)"')
_QTY = re.compile(r'quantity_small nowrap">([^<]*)<')
_NAME = re.compile(r"<b>(?:<span></span>)?(.*?)</b>")


def _qty(text: str) -> float:
    """'10' -> 10, '1~4' -> 2.5 (average), "1'600" -> 1600, '10k' -> 10000."""
    def num(s: str) -> float:
        s = s.strip()
        if s.endswith("k"):
            return float(s[:-1]) * 1000
        return float(s or 1)

    t = text.replace("'", "").replace(",", "").strip().lower()
    if "~" in t:
        lo, hi = t.split("~", 1)
        return (num(lo) + num(hi)) / 2
    return num(t)


def _slots(html: str) -> list[tuple[int, float, bool]]:
    slots = []
    for block in html.split("iconset_wrapper_medium")[1:]:
        item = _ITEM.search(block)
        if not item:
            continue
        qty = _QTY.search(block)
        slots.append((int(item.group(1)), _qty(qty.group(1)) if qty else 1.0, 'alt="group"' in block))
    return slots


def parse_codex(raw: dict[str, list]) -> dict[str, Any]:
    """Compact bdocodex rows into {"recipes": {product: [recipe...]}, "names": {item: name}}."""
    recipes: dict[int, list] = defaultdict(list)
    names: dict[int, str] = {}
    for source, rows in raw.items():
        prefix = "recipe" if source in ("cooking", "alchemy") else "mrecipe"
        for row in rows:
            kind = row[3]
            if kind in SKIPPED_KINDS:
                continue
            inputs = _slots(row[6])
            outputs = _slots(row[8])
            if not inputs or not outputs:
                continue
            name = _NAME.search(row[2])
            product, out_qty, _ = outputs[0]
            recipes[product].append(
                {
                    "id": f"{prefix}-{row[0]}",
                    "kind": kind,
                    "out": out_qty,
                    "in": [[i, q, g] for i, q, g in inputs],
                }
            )
            if name and product not in names:
                names[product] = name.group(1).replace("&#39;", "'")
    return {"recipes": {str(k): v for k, v in recipes.items()}, "names": {str(k): v for k, v in names.items()}}


def _by_number(data: dict[str, Any]) -> dict[str, Any]:
    """With whole numbers as item keys, as ds.read_json gives them."""
    return {part: {int(k): v for k, v in rows.items()} for part, rows in data.items()}


def _with_extras(data: dict[str, Any]) -> dict[str, Any]:
    """Add the recipes that the lists lack. As soon as the site lists one, its own is used."""
    extras = ds.read_json(EXTRAS_FILE)
    return {part: extras[part] | rows for part, rows in data.items()}


def load_recipes(refresh: bool = False) -> dict[str, Any]:
    if not refresh and ds.is_file(RECIPES_FILE):
        return _with_extras(ds.read_json(RECIPES_FILE))
    if not refresh:
        return _with_extras(_by_number(ds.codex("recipes")))
    raw = {}
    for name, query in CODEX_DATASETS.items():
        print(f"Downloading {name} recipes from bdocodex...")
        content = ds.request_content(CODEX_URL.format(query=query))
        if not content:
            raise RuntimeError(f"Could not download {name} recipes from bdocodex.")
        raw[name] = json.loads(content)["aaData"]
    parsed = parse_codex(raw)
    ds.write_json(RECIPES_FILE, parsed)
    return _with_extras(_by_number(parsed))


def node_items() -> set[int]:
    drops = ds.read_json("plantzone_drops.json")
    items = set()
    for d in drops.values():
        for key in ("unlucky", "lucky", "unlucky_gi"):
            items.update(int(i) for i in d.get(key, {}))
    return items


def node_counts() -> dict[int, int]:
    """How many worker nodes drop each item."""
    drops = ds.read_json("plantzone_drops.json")
    counts: dict[int, int] = defaultdict(int)
    for d in drops.values():
        items = set()
        for key in ("unlucky", "lucky", "unlucky_gi"):
            items.update(int(i) for i in d.get(key, {}))
        for i in items:
            counts[i] += 1
    return dict(counts)


def choose_recipe(
    item: int, recipes: dict, recipe_choice: dict, drop_items: set[int] = frozenset()
) -> dict | None:
    """The first kind of KIND_PRIORITY. When the same dish also takes a grade that nodes drop,
    that one: cooked rice from common rice, and not from special rice, which nobody sells."""
    from bdo_empire.shopping import sold

    options = recipes.get(str(item)) or recipes.get(item)
    if not options:
        return None
    forced = recipe_choice.get(str(item)) or recipe_choice.get(item)
    if forced:
        for r in options:
            if r["id"] == forced:
                return r
    rank = {k: i for i, k in enumerate(KIND_PRIORITY)}
    first = min(options, key=lambda r: rank.get(r["kind"], len(rank)))
    if first["kind"] != "Cooking":
        return first
    takes = {int(i) for i, _, _ in first["in"]}
    for other in options:
        if other["kind"] == first["kind"]:
            also = {int(i) for i, _, _ in other["in"]}
            less, more = takes - also, also - takes
            if len(less) == len(more) == 1 and more <= drop_items and not less & (drop_items | sold().keys()):
                return other
    return first


def expand_targets(
    targets: dict[int, float],
    recipes: dict,
    drop_items: set[int],
    buy: set[int] | None = None,
    recipe_choice: dict | None = None,
    max_depth: int = 12,
    seller: Callable[[int, str], int | None] | None = None,
) -> dict[str, Any]:
    """Expand crafted targets into node item goals, a shopping list and the crafting steps.

    `seller(item, kind of recipe)` is what an NPC sells that does for the item, or None. Those
    go in "npc" and not in the goals: they need no node.

    Recipes with the same "batch" come out of one craft (soy sauce and soybean paste), which is
    made as many times as the one that needs it the most.
    """
    buy = buy or set()
    recipe_choice = recipe_choice or {}
    goals: dict[int, float] = defaultdict(float)
    shopping: dict[int, float] = defaultdict(float)
    from_npc: dict[int, float] = defaultdict(float)
    crafts: dict[str, dict] = {}
    groups: set[int] = set()
    batches: dict[str, dict[int, tuple]] = {}

    def walk(item: int, qty: float, path: tuple[int, ...], kind: str = ""):
        sold = seller(item, kind) if seller else None
        if sold is not None:
            from_npc[sold] += qty
            return
        if item in drop_items and path:
            goals[item] += qty
            return
        recipe = None if (item in buy or item in path or len(path) > max_depth) else choose_recipe(
            item, recipes, recipe_choice, drop_items
        )
        if recipe is None:
            if item in drop_items:
                goals[item] += qty
            else:
                shopping[item] += qty
            return
        runs = qty / recipe["out"]
        if "batch" in recipe:
            made = batches.setdefault(recipe["batch"], {})
            made[item] = (made[item][0] if item in made else 0.0) + runs, recipe, path
            return
        craft(item, recipe, runs, path)

    def craft(item: int, recipe: dict, runs: float, path: tuple[int, ...]):
        step = crafts.setdefault(recipe["id"], {"item": item, "kind": recipe["kind"], "runs": 0.0})
        step["runs"] += runs
        for ingredient, per_run, is_group in recipe["in"]:
            if is_group:
                groups.add(ingredient)
            walk(int(ingredient), per_run * runs, path + (item,), recipe["kind"])

    for item, qty in targets.items():
        walk(int(item), float(qty), ())
    while batches:
        _, made = batches.popitem()
        item = max(made, key=lambda i: made[i][0])
        runs, recipe, path = made[item]
        craft(item, recipe, runs, path)

    return {
        "items": {str(k): round(v, 2) for k, v in sorted(goals.items(), key=lambda x: -x[1])},
        "buy": {str(k): round(v, 2) for k, v in sorted(shopping.items(), key=lambda x: -x[1])},
        "npc": {str(k): round(v, 2) for k, v in sorted(from_npc.items(), key=lambda x: -x[1])},
        "crafts": crafts,
        "substitutable": sorted(groups),
    }


def build_goals(spec: dict, data: dict | None = None, refresh: bool = False) -> dict[str, Any]:
    """Expand a targets spec ({"targets", "crates", "buy", "recipe_choice"}) into goals."""
    data = data or load_recipes(refresh=refresh)
    targets = {int(k): float(v) for k, v in spec.get("targets", {}).items()}
    if spec.get("crates"):
        from bdo_empire.trade_crates import crate_material_targets, load_workerman

        for item, qty in crate_material_targets(load_workerman(), spec["crates"]).items():
            targets[item] = targets.get(item, 0) + qty
    result = expand_targets(
        targets,
        data["recipes"],
        node_items(),
        buy={int(i) for i in spec.get("buy", [])},
        recipe_choice=spec.get("recipe_choice", {}),
    )
    names = data["names"]
    result["names"] = {
        k: names.get(k) or names.get(int(k)) or "" for k in list(result["items"]) + list(result["buy"])
    }
    return result


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__)
        sys.exit(1)
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    result = build_goals(spec, refresh="--refresh" in argv)
    Path(argv[1]).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(result['items'])} node item goals, {len(result['buy'])} items to buy -> {argv[1]}")


if __name__ == "__main__":
    main()
