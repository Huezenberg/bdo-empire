"""Read the game's items from BDO Codex into one file for every BDO Empire, once a day.

    python scripts/coletar_base.py FOLDER [--forcar]

FOLDER may have the files of the last time (base.json and the base it names). Writes there the
new base.json and, when anything changed, the new base. Run by .github/workflows/base-de-itens.yml.

Nothing is written when the result looks broken: a site that changed its pages, or that answered
with half of a list, must not reach anyone's computer. --forcar accepts a result that changed
more than usual, for a big patch that someone looked at; entries that would break a screen are
refused even then.
"""

import hashlib
import html
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from bdo_empire import item_base
from bdo_empire.craft_goals import CODEX_DATASETS, CODEX_URL, expand_targets, node_items, parse_codex
from bdo_empire.shopping import parse_item_page
from bdo_empire.wizard_data import CODEX, fetch_bytes, parse_items

PAUSE = 0.5  # seconds between two pages, to be light on the site
MAX_PAGES = 400  # single pages in one run; what is left waits for the next day
WEIGHT_OF = ("16001", 0.1)  # the Black Stone weighs 0.10 LT; the site shows weights in another scale
STAPLES = (9601, 9609, 1399)  # meals and a draught whose materials must always be found
ODD = 20  # entries of each part that may be in a format nobody expected
SHRINK, CHANGE = 0.98, 0.10  # how much of each part must still be there, and may be different

_TIP_NAME = re.compile(r'id="item_name"><b>([^<]*)</b>')
_TIP_WEIGHT = re.compile(r"Peso\s*:\s*([\d.,]+)\s*LT")
_TIP_GRADE = re.compile(r"item_grade_(\d)")
_SLOT = re.compile(r"item--(\d+)")
_SLOT_QTY = re.compile(r'quantity_small nowrap">([^<]*)')


def read(url: str, tries: int = 4) -> str:
    for again in range(1, tries + 1):
        try:
            text = fetch_bytes(url, timeout=600).decode("utf-8")
            time.sleep(PAUSE)
            return text
        except OSError as e:
            if again == tries:
                raise SystemExit(f"{url}: {e}") from e
            time.sleep(5 * 2**again)
    raise AssertionError


def rows(query: str) -> list:
    try:
        return json.loads(read(f"{CODEX}/query.php?{query}"))["aaData"]
    except (ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"{query}: a resposta não é a lista esperada") from e


def plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _slots(text: str) -> list[dict]:
    found = []
    for block in text.split("iconset_wrapper_medium")[1:]:
        item = _SLOT.search(block)
        if not item:
            continue
        qty = _SLOT_QTY.search(block)
        low, _, high = (qty.group(1) if qty else "1").replace("'", "").replace(",", "").strip().partition("~")
        low = float(low or 1)
        found.append({"id": int(item.group(1)), "min": low, "max": float(high or low), "grupo": "recipekey" in block})
    return [s | {k: int(s[k]) for k in ("min", "max") if s[k].is_integer()} for s in found]


def cycles(listed: list) -> dict[str, list]:
    """The cooking recipes as the cycles calculator reads them, by the item they make."""
    made: dict[str, list] = {}
    for row in listed:
        level = row[4] if isinstance(row[4], dict) else {"display": str(row[4] or ""), "sort_value": 0}
        takes, gives = _slots(row[6]), _slots(row[8])
        if takes and gives:
            made.setdefault(str(gives[0]["id"]), []).append(
                {
                    "id": row[0],
                    "nome": plain(row[2]),
                    "nivel": plain(str(level["display"])),
                    "nivelOrdem": level["sort_value"],
                    "exp": int(row[5]) if str(row[5]).isdigit() else 0,
                    "ingredientes": [{"id": s["id"], "q": s["min"], "grupo": s["grupo"]} for s in takes],
                    "produtos": [{k: s[k] for k in ("id", "min", "max")} for s in gives],
                }
            )
    return made


def tip(page: str) -> dict | None:
    name, weight, grade = _TIP_NAME.search(page), _TIP_WEIGHT.search(page), _TIP_GRADE.search(page)
    if not name or not weight:
        return None
    shown = float(weight.group(1).replace(",", ""))
    return {"nome": plain(name.group(1)), "peso": shown, "grade": int(grade.group(1)) if grade else 0}


def collect(last: dict) -> dict:
    """Everything the site has now. What it does not list stays as it was the last time."""
    items = parse_items(rows("a=items&l=pt"))
    raw = {name: rows(f"{query}&l=us") for name, query in CODEX_DATASETS.items()}
    recipes = parse_codex(raw)
    made = cycles(rows("a=recipes&type=culinary&id=1&l=pt"))
    base = {
        "itens": items,
        "receitas": last["receitas"] | recipes["recipes"],
        "nomes": last["nomes"] | recipes["names"],
        "npc": dict(last["npc"]),
        "pesos": dict(last["pesos"]),
        "ciclos": last["ciclos"] | made,
    }
    pages = MAX_PAGES

    # prices: the ones known, and what the recipes that are new ask for
    wanted = set(base["npc"])
    for item, options in base["receitas"].items():
        if item not in last["receitas"]:
            wanted.update(str(i) for r in options for i, _, _ in r["in"])
    for item in sorted(wanted & items.keys(), key=lambda i: (i in base["npc"], int(i)))[: pages // 2]:
        page = read(f"{CODEX}/us/item/{item}/")
        pages -= 1
        if "get_jhash" in page:  # the page that asks for a browser
            continue
        found = parse_item_page(page)
        if found["price"] is not None or item not in base["npc"]:
            base["npc"][item] = found

    # weights: only of what the cycles calculator did not know
    needed = {str(s["id"]) for options in base["ciclos"].values() for r in options for s in r["ingredientes"] + r["produtos"]}
    missing = sorted(needed - base["pesos"].keys(), key=int)[:pages]
    if missing:
        stone = tip(read(f"{CODEX}/tip.php?id=item--{WEIGHT_OF[0]}&l=pt"))
        if stone is None or not stone["peso"]:
            raise SystemExit("não achei o peso que serve de medida: as páginas do site mudaram")
        for item in missing:
            found = tip(read(f"{CODEX}/tip.php?id=item--{item}&l=pt"))
            if found:
                base["pesos"][item] = found | {"peso": round(found["peso"] * WEIGHT_OF[1] / stone["peso"], 3)}
    return base


def without_odd_ones(base: dict, last: dict) -> dict:
    """A few odd entries stay as they were the last time, or out. Many mean that the site changed."""
    out = {}
    for part in item_base.PARTS:
        bad = [i for i, e in base[part].items() if not item_base.good(part, i, e)]
        out[part] = base[part]
        if 0 < len(bad) <= ODD:
            print(f"{part}: deixados de lado {', '.join(bad)}")
            out[part] = {i: e for i, e in base[part].items() if i not in bad}
            out[part] |= {i: last[part][i] for i in bad if i in last[part]}
    return out


def problems(base: dict, last: dict, force: bool = False) -> list[str]:
    """Why this base must not be published; empty when it is fine."""
    found = []
    for part in item_base.PARTS:
        bad = [i for i, e in base[part].items() if not item_base.good(part, i, e)]
        if bad:
            found.append(f"{part}: {len(bad)} com formato errado, como {bad[0]}: {base[part][bad[0]]}")
    if found:
        return found
    unnamed = sum(not e["name"] for e in base["itens"].values())
    if unnamed > 0.01 * len(base["itens"]):
        found.append(f"itens: {unnamed} sem nome")
    recipes = {int(i): r for i, r in base["receitas"].items()}
    drops = node_items()
    for item in STAPLES:
        if not expand_targets({item: 1}, recipes, drops)["items"]:
            found.append(f"receitas: nenhum material de node para o item {item}")
    if force:
        return found
    for part in item_base.PARTS:
        both = base[part].keys() & last[part].keys()
        if len(both) < SHRINK * len(last[part]):
            found.append(f"{part}: sumiram {len(last[part]) - len(both)} de {len(last[part])}")
        changed = sum(base[part][i] != last[part][i] for i in both)
        if changed > max(20, CHANGE * len(both)):
            found.append(f"{part}: mudaram {changed} de {len(both)}")
    return found


def previous(folder: Path) -> dict:
    """The base published the last time, or the one that comes with the program."""
    try:
        manifest = json.loads((folder / "base.json").read_text(encoding="utf-8"))
        packed = (folder / manifest["arquivo"]).read_bytes()
    except FileNotFoundError:
        shipped, when = item_base._shipped()
        return {"formato": item_base.FORMAT, "gerada": when, **shipped}
    if hashlib.sha256(packed).hexdigest() != manifest["sha256"]:
        raise SystemExit("a base publicada não confere com o base.json")
    return item_base.check_contents(item_base._read(folder / manifest["arquivo"]))


def publish(folder: Path, base: dict, last: dict, now: datetime) -> bool:
    """Write base.json, and the base when it is not the one published. True when it is new."""
    same = all(base[p] == last[p] for p in item_base.PARTS)
    when = last["gerada"] if same else now.isoformat()
    packed = item_base.pack({"formato": item_base.FORMAT, "gerada": when, **{p: base[p] for p in item_base.PARTS}})
    digest = hashlib.sha256(packed).hexdigest()
    name = f"base-{digest[:12]}.json.gz"
    new = not (folder / name).is_file()
    (folder / name).write_bytes(packed)
    manifest = {"formato": item_base.FORMAT, "arquivo": name, "sha256": digest, "gerada": when, "conferida": now.isoformat()}
    (folder / "base.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return new


def main(argv: list[str]) -> int:
    folder = Path(argv[0])
    last = previous(folder)
    base = without_odd_ones(collect(last), last)
    wrong = problems(base, last, force="--forcar" in argv)
    if wrong:
        print("A base não foi publicada:", *wrong, sep="\n  ")
        return 1
    new = publish(folder, base, last, datetime.now(UTC))
    for part in item_base.PARTS:
        before, after = last[part], base[part]
        changed = sum(after[i] != before[i] for i in after.keys() & before.keys())
        print(f"{part}: {len(after)}, {len(after.keys() - before.keys())} novos, {changed} mudaram")
    print("Base nova." if new else "Nada mudou.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
