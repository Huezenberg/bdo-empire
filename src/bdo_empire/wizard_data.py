# wizard_data.py
"""The game's items for the journeys: Portuguese item names, icons and categories.

The items are the ones in use on this computer (see item_base.py). Icons are downloaded on
demand from bdocodex and kept in the data folder, so the app works offline afterwards.
"""

import json
import re
import ssl
import time
from pathlib import Path
from urllib import parse, request

import bdo_empire.data_store as ds
from bdo_empire.craft_goals import (
    EXTRAS_FILE,
    expand_targets,
    load_recipes,
    node_counts,
    node_items,
)

CODEX = "https://bdocodex.com"
ICONS_DIR = "icons"
ICON_AGAIN = 1800  # seconds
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
    if not refresh:
        return ds.codex("catalog")
    raw = json.loads(fetch_bytes(f"{CODEX}/query.php?a=items&l=pt", timeout=300))[
        "aaData"
    ]
    return parse_items(raw)


_no_icon: dict[str, float] = {}  # items without a picture, and when to ask for it again


def forget_icon(item: int | str) -> None:
    """Download the icon again the next time a screen asks for it."""
    _no_icon.pop(str(item), None)
    ds.path().joinpath(ICONS_DIR, f"{item}.webp").unlink(missing_ok=True)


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
    if not entry or not entry.get("icon") or time.monotonic() < _no_icon.get(str(item), 0):
        return None
    try:
        data = fetch_bytes(CODEX + parse.quote(entry["icon"]), timeout=30)
    except OSError:
        data = b""
    if data[:4] != b"RIFF":  # the site has no picture yet, or answered with a page instead
        _no_icon[str(item)] = time.monotonic() + ICON_AGAIN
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
