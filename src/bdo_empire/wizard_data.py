# wizard_data.py
"""The game's items for the journeys: Portuguese item names, icons and categories.

Everything is downloaded on demand from bdocodex and cached in the data folder
(next to the exe in the portable build), so the app works offline afterwards.
"""

import json
import re
import ssl
from pathlib import Path
from urllib import request

import bdo_empire.data_store as ds
from bdo_empire.craft_goals import (
    EXTRAS_FILE,
    expand_targets,
    load_recipes,
    node_counts,
    node_items,
)

CODEX = "https://bdocodex.com"
CATALOG_FILE = "catalog_pt.json"
ICONS_DIR = "icons"
SHIPPED_ICONS = Path(__file__).parent / "assets" / "icones"

# Finished consumables only: a recipe kind, the icon folders bdocodex uses for them,
# and at least one ingredient (at any depth) that worker nodes can bring.
CATEGORY_KINDS = {
    "culinaria": {"Cooking"},
    "alquimia": {"Alchemy", "Simple Alchemy"},
}
CATEGORY_ICON_DIRS = {
    "culinaria": {"03_etc/07_productmaterial", "03_etc/08_potion", "03_etc"},
    "alquimia": {"03_etc/08_potion"},
}

_ICON_RE = re.compile(r'img src="([^"]+\.webp)"')
_NAME_RE = re.compile(r"<b>(?:<span></span>)?(.*?)</b>")
_GRADE_RE = re.compile(r"item_grade_(\d)")


def _ssl_context() -> ssl.SSLContext:
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def fetch_bytes(url: str, timeout: float = 60) -> bytes:
    req = request.Request(url, headers={"User-Agent": "bdo-empire-goals-wizard"})
    with request.urlopen(req, context=_ssl_context(), timeout=timeout) as response:
        return response.read()


def _clean(name: str) -> str:
    return (
        name.replace("&#39;", "'").replace("&amp;", "&").replace("&quot;", '"').strip()
    )


def parse_items(rows: list) -> dict[str, dict]:
    catalog = {}
    for row in rows:
        name = _NAME_RE.search(row[2])
        if not name:
            continue
        icon = _ICON_RE.search(row[1])
        grade = _GRADE_RE.search(row[2])
        catalog[str(row[0])] = {
            "name": _clean(name.group(1)),
            "icon": icon.group(1) if icon else "",
            "grade": int(grade.group(1)) if grade else 0,
        }
    return catalog


def load_catalog(refresh: bool = False) -> dict[str, dict]:
    """{item key: {"name": pt name, "icon": codex icon path, "grade": 0..5}}."""
    if not refresh and ds.is_file(CATALOG_FILE):
        # one downloaded long ago lacks what the game got since
        return ds.codex("catalog") | json.loads(ds.read_text(CATALOG_FILE))
    if not refresh:
        return ds.codex("catalog")
    raw = json.loads(fetch_bytes(f"{CODEX}/query.php?a=items&l=pt", timeout=300))[
        "aaData"
    ]
    catalog = parse_items(raw)
    ds.path().joinpath(CATALOG_FILE).write_text(
        json.dumps(catalog, ensure_ascii=False), encoding="utf-8"
    )
    return catalog


def icon_path(item: int | str, catalog: dict) -> Path | None:
    """Local icon file for an item, downloaded once. None when there is no icon."""
    shipped = SHIPPED_ICONS / f"{item}.webp"  # from the patch notes, where bdocodex has none yet
    if shipped.is_file():
        return shipped
    folder = ds.path().joinpath(ICONS_DIR)
    target = folder.joinpath(f"{item}.webp")
    if target.is_file():
        return target
    entry = catalog.get(str(item))
    if not entry or not entry.get("icon"):
        return None
    try:
        data = fetch_bytes(CODEX + entry["icon"], timeout=30)
    except OSError:
        return None
    if data[:4] != b"RIFF":  # the site answered with a page instead
        return None
    folder.mkdir(exist_ok=True)
    target.write_bytes(data)
    return target


def load_everything(refresh: bool = False) -> dict:
    """Catalog, recipes and the item lists of each category."""
    catalog = load_catalog(refresh)
    recipes = load_recipes(refresh)
    categories: dict[str, list[int]] = {k: [] for k in CATEGORY_KINDS}
    drops = node_items()
    taught = ds.read_json(EXTRAS_FILE)["know"]  # the special Gukbaps are made by processing
    for product, options in recipes["recipes"].items():
        if str(product) not in catalog:
            continue
        kinds = {o["kind"] for o in options}
        folder = "/".join(catalog[str(product)]["icon"].split("/")[3:-1])
        for cat, wanted in CATEGORY_KINDS.items():
            if (
                (kinds & wanted or (cat == "culinaria" and product in taught))
                and folder in CATEGORY_ICON_DIRS[cat]
                and expand_targets({int(product): 1}, recipes["recipes"], drops)[
                    "items"
                ]
            ):
                categories[cat].append(int(product))
    categories["materiais"] = sorted(i for i in drops if str(i) in catalog)
    for items in categories.values():
        items.sort(key=lambda i: catalog[str(i)]["name"])
    return {
        "catalog": catalog,
        "recipes": recipes,
        "categories": categories,
        "node_counts": node_counts(),
    }
