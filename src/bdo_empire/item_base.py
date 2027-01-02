# item_base.py
"""The game's items on this computer, and how they compare with the published ones.

Three layers, from the oldest to what the screens use:

    shipped     data/codex.json.gz and web/culinaria/receitas.js, which come with the program
    changes     what this computer took since then, or removed: progresso/base/mudancas.json.gz
    in use      the two together

Every day a job on GitHub reads BDO Codex, refuses a result that looks broken and publishes one
file with everything (scripts/coletar_base.py). This module downloads that file, checks its
SHA-256 and its contents, and compares it item by item with what is in use. In the automatic
mode new and changed items come in by themselves. Nothing is removed without the player asking,
and an item the player decided to keep as it is stays so. A damaged or missing file never stops
the program: it goes on with what it had.

A base is {part: {item: entry}}:

    itens     {"name", "icon", "grade"}, with the Portuguese name
    receitas  [{"id", "kind", "out", "in": [[item, quantity, is a group]]}]
    nomes     the product's name in English
    npc       {"npc": is it sold, "price"}
    pesos     {"nome", "peso", "grade"}, for the cooking cycles
    ciclos    the cooking recipes that make the item, as the calculator reads them
"""

import gzip
import hashlib
import json
import math
import re
import sys
import threading
from datetime import UTC, datetime, timedelta
from functools import cache
from http.client import HTTPException
from pathlib import Path

import bdo_empire.data_store as ds
from bdo_empire import progress, updates

FORMAT = 1
PARTS = ("itens", "receitas", "nomes", "npc", "pesos", "ciclos")
ADDRESS = f"{updates.FILES}base-de-itens/"
MANIFEST = f"{ADDRESS}base.json"  # written by base-de-itens.yml
MAX_PACKED, MAX_OPEN = 20_000_000, 200_000_000  # bytes; the base has about 1 MB, 15 MB open
MODES = ("automatico", "perguntar", "desligado")
EVERY = timedelta(hours=20)  # between two searches that nobody asked for
STATE = "base"
PAGE = 60
KINDS = ("novo", "mudou", "so_aqui")
ICON = re.compile(r"(/items/[\w ./-]+\.webp)?")

_lock = threading.RLock()
_compared: dict[str, dict] | None = None


# ---------- what is in use ----------
def _calculator_file() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "bdo_empire" / "web" / "culinaria" / "receitas.js"


@cache
def _shipped() -> tuple[dict, str]:
    """What came with the program, and from when it is."""
    with gzip.open(ds.path().joinpath("codex.json.gz"), "rt", encoding="utf-8") as f:
        codex = json.load(f)
    text = _calculator_file().read_text(encoding="utf-8")
    cycles = json.loads(text[text.index("{") : text.rindex("}") + 1])
    made: dict[str, list] = {}
    for recipe in cycles["receitas"]:
        made.setdefault(str(recipe["produtos"][0]["id"]), []).append(recipe)
    base = {
        "itens": codex["catalog"],
        "receitas": codex["recipes"]["recipes"],
        "nomes": codex["recipes"]["names"],
        "npc": codex["npc"],
        "pesos": {i: {k: w[k] for k in ("nome", "peso", "grade")} for i, w in cycles["itens"].items()},
        "ciclos": made,
    }
    return base, max(codex.get("gerada", ""), cycles["atualizado"])


def _folder() -> Path:
    return progress.folder() / "base"


def _read(path: Path) -> dict | None:
    """A base kept on this computer, or None when there is none or it is damaged."""
    try:
        with gzip.open(path) as f:
            return json.load(f)
    except (OSError, EOFError, ValueError):
        return None


def _write(path: Path, data: dict) -> None:
    progress._write(path, pack(data))


def pack(data: dict) -> bytes:
    """Always the same bytes for the same content."""
    return gzip.compress(json.dumps(data, ensure_ascii=False, sort_keys=True).encode(), mtime=0)


def _changes(name: str = "mudancas") -> dict:
    """{part: {item: entry, or None when it was removed}}, with the date of their base."""
    found = _read(_folder() / f"{name}.json.gz")
    try:
        known = {p: {i: e for i, e in found[p].items() if e is None or good(p, i, e)} for p in PARTS}
        return {"gerada": str(found["gerada"]), **known}
    except (KeyError, TypeError, AttributeError):
        return {"gerada": "", **{p: {} for p in PARTS}}


@cache
def in_use() -> dict[str, dict]:
    shipped, when = _shipped()
    changes = _changes()
    # a version of the program made after the last update knows better
    old = when > changes["gerada"]
    out = {}
    for part in PARTS:
        new = changes[part]
        if old:
            new = {i: e for i, e in new.items() if i not in shipped[part]}
        out[part] = {i: e for i, e in (shipped[part] | new).items() if e is not None}
    return out


def codex(part: str) -> dict:
    """ "catalog", "recipes" or "npc", as the rest of the program asks for them."""
    base = in_use()
    if part == "recipes":
        return {"recipes": base["receitas"], "names": base["nomes"]}
    return base[{"catalog": "itens", "npc": "npc"}[part]]


@cache
def calculator() -> bytes:
    """receitas.js of the cooking cycles, with the items in use."""
    return calculator_file(in_use(), max(_shipped()[1], _changes()["gerada"]))


def calculator_file(base: dict, when: str) -> bytes:
    recipes = sorted((r for made in base["ciclos"].values() for r in made), key=lambda r: (r["nome"], r["id"]))
    items = {i: {**w, "icone": f"icons/{i}.webp"} for i, w in base["pesos"].items()}
    data = {"fonte": "bdocodex.com", "idioma": "pt", "atualizado": when, "receitas": recipes, "itens": items}
    return f"window.RECEITAS_DB={json.dumps(data, ensure_ascii=False)};\n".encode()


def _forget() -> None:
    """Make every screen read the items again."""
    global _compared
    from bdo_empire import journey_plan

    _compared = None
    in_use.cache_clear()
    calculator.cache_clear()
    for name in ("shopping", "fences", "profession", "warehouses", "guide_build", "report_page", "journey_plan"):
        for thing in list(vars(sys.modules.get(f"bdo_empire.{name}", sys)).values()):
            if getattr(thing, "__module__", "") == f"bdo_empire.{name}" and hasattr(thing, "cache_clear"):
                thing.cache_clear()
    journey_plan.forget_game()


# ---------- what a base must look like ----------
def _number(value, low: float = 0) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value) and value >= low


def _amounts(rows, *keys: str) -> bool:
    return bool(rows) and all(_number(r["id"], 1) and all(_number(r[k]) for k in keys) for r in rows)


def good(part: str, item: str, entry) -> bool:
    """Whether the screens can use this entry."""
    try:
        if not re.fullmatch(r"[1-9]\d{0,9}", item):
            return False
        if part == "itens":
            return (
                isinstance(entry["name"], str)
                and isinstance(entry["icon"], str)
                and ".." not in entry["icon"]
                and bool(ICON.fullmatch(entry["icon"]))
                and entry["grade"] in range(7)
            )
        if part == "receitas":
            return bool(entry) and all(
                isinstance(r["id"], str)
                and isinstance(r["kind"], str)
                and _number(r["out"])
                and r["out"] > 0
                and bool(r["in"])
                and all(_number(i, 1) and _number(q) and isinstance(g, bool) for i, q, g in r["in"])
                for r in entry
            )
        if part == "nomes":
            return isinstance(entry, str) and bool(entry)
        if part == "npc":
            return isinstance(entry["npc"], bool) and (entry["price"] is None or _number(entry["price"]))
        if part == "pesos":
            return isinstance(entry["nome"], str) and _number(entry["peso"]) and entry["grade"] in range(7)
        return bool(entry) and all(
            _number(r["id"], 1)
            and isinstance(r["nome"], str)
            and isinstance(r["nivel"], str)
            and _amounts(r["ingredientes"], "q")
            and _amounts(r["produtos"], "min", "max")
            for r in entry
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def check_contents(base) -> dict:
    """The base itself. ValueError when any entry of it would break a screen."""
    if not isinstance(base, dict) or base.get("formato") != FORMAT:
        raise ValueError("a base publicada é de um formato que esta versão não conhece, atualize o programa")
    for part in PARTS:
        if not isinstance(base.get(part), dict) or not all(good(part, i, e) for i, e in base[part].items()):
            raise ValueError("a base publicada tem itens incompletos, então nada foi mudado")
    if not isinstance(base.get("gerada"), str) or not base["itens"]:
        raise ValueError("a base publicada está incompleta, então nada foi mudado")
    return base


# ---------- getting the published one ----------
def _get(url: str, limit: int) -> bytes:
    try:
        with updates._open(url, 30) as answer:
            content = answer.read(limit + 1)
    except (OSError, HTTPException) as e:
        if getattr(e, "code", None) == 404:
            raise ValueError("a base ainda não foi publicada no GitHub") from e
        raise ValueError(updates._why(e)) from e
    if len(content) > limit:
        raise ValueError("a base publicada é grande demais, então nada foi mudado")
    return content


def _manifest() -> dict:
    try:
        found = json.loads(_get(MANIFEST, 100_000))
        name, digest = found["arquivo"], found["sha256"]
        if re.fullmatch(r"base-[0-9a-f]{12}\.json\.gz", name) and re.fullmatch(r"[0-9a-f]{64}", digest):
            return {"arquivo": name, "sha256": digest, "conferida": str(found["conferida"])}
    except (KeyError, TypeError, json.JSONDecodeError):
        pass
    raise ValueError("a resposta não veio do GitHub, veja se a sua internet pede login")


def _fetch(manifest: dict) -> None:
    content = _get(ADDRESS + manifest["arquivo"], MAX_PACKED)
    if hashlib.sha256(content).hexdigest() != manifest["sha256"]:
        raise ValueError("a base chegou diferente da publicada, tente de novo")
    try:
        import io

        with gzip.open(io.BytesIO(content)) as f:
            opened = f.read(MAX_OPEN + 1)
        if len(opened) > MAX_OPEN:
            raise ValueError
        base = json.loads(opened)
    except (OSError, EOFError, ValueError) as e:
        raise ValueError("a base publicada não abre, então nada foi mudado") from e
    check_contents(base)
    progress._write(_folder() / "publicada.json.gz", content)


@cache
def _published_file(_stamp: int) -> dict | None:
    return _read(_folder() / "publicada.json.gz")


def _published() -> dict | None:
    try:
        return _published_file((_folder() / "publicada.json.gz").stat().st_mtime_ns)
    except OSError:
        return None


# ---------- this computer and the published base, item by item ----------
def compare() -> dict[str, dict]:
    """{item: {"tipo", "partes"}} of every item that is not the same in both."""
    global _compared
    with _lock:
        if _compared is None:
            published, mine = _published(), in_use()
            _compared = {}
            if published and published["gerada"] >= _shipped()[1]:  # not from before this program
                for part in PARTS:
                    for item, entry in published[part].items():
                        if mine[part].get(item) != entry:
                            _compared.setdefault(item, {"tipo": "mudou", "partes": []})["partes"].append(part)
                for item, found in _compared.items():
                    if item not in mine["itens"]:
                        found["tipo"] = "novo"
                for item in mine["itens"].keys() - published["itens"].keys():
                    _compared[item] = {"tipo": "so_aqui", "partes": []}
        return _compared


@cache
def _nodes() -> frozenset[str]:
    from bdo_empire.craft_goals import node_items

    return frozenset(map(str, node_items()))


def _used() -> set[str]:
    """Items that some calculation of the program reads: crafted, an ingredient or from a node."""
    used = set(_nodes())
    for base in (in_use(), _published() or {}):
        for item, recipes in base.get("receitas", {}).items():
            used.add(item)
            used.update(str(i) for r in recipes for i, _, _ in r["in"])
    return used


def _state() -> dict:
    saved = progress.load(STATE) or {}

    def ids(key: str) -> list[str]:
        given = saved.get(key)
        return [str(i) for i in given] if isinstance(given, list) else []

    return {
        "modo": saved.get("modo") if saved.get("modo") in MODES else MODES[0],
        "procurado": str(saved.get("procurado") or ""),
        "conferida": str(saved.get("conferida") or ""),
        "sha256": str(saved.get("sha256") or ""),
        "mantidos": ids("mantidos"),
        "ultima": ids("ultima"),
        "quando": str(saved.get("quando") or ""),
    }


def _save(**changed) -> None:
    progress.save(STATE, _state() | changed)


def _now() -> datetime:
    return datetime.now(UTC)


def _pending(state: dict) -> list[str]:
    kept = set(state["mantidos"])
    return [i for i, found in compare().items() if found["tipo"] != "so_aqui" and i not in kept]


def status(_data=None) -> dict:
    """What the screen shows at the top."""
    with _lock:
        state, used, kept = _state(), _used(), 0
        counts = {k: [0, 0] for k in KINDS}  # all, and the ones that the program uses
        held = set(state["mantidos"])
        for item, found in compare().items():
            if item in held:
                kept += 1
                continue
            counts[found["tipo"]][0] += 1
            counts[found["tipo"]][1] += item in used
        base, published = in_use(), _published()
        return {
            "modo": state["modo"],
            "procurado": state["procurado"],
            "conferida": state["conferida"],
            "aqui": {"itens": len(base["itens"]), "receitas": len(base["receitas"])},
            "publicada": published
            and {"itens": len(published["itens"]), "receitas": len(published["receitas"]), "gerada": published["gerada"]},
            "contagem": {k: {"todos": a, "usados": b} for k, (a, b) in counts.items()} | {"mantidos": kept},
            "ultima": {"itens": len(state["ultima"]), "usados": len(used & set(state["ultima"])), "quando": state["quando"]},
            "desfazer": bool(state["ultima"]) and (_folder() / "anterior.json.gz").is_file(),
        }


def _amount(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _told(part: str, entry, names: dict) -> str:
    """An entry in words, for the comparison."""
    if entry is None:
        return "não tinha"

    def name(item) -> str:
        return names.get(str(item), {}).get("name") or f"Item {item}"

    if part == "receitas":
        listed = [" + ".join(f"{_amount(q)} {name(i)}" for i, q, _ in r["in"]) for r in entry]
        return listed[0] + (f" (e mais {len(listed) - 1})" if len(listed) > 1 else "")
    if part == "npc":
        price = f"{entry['price']:,.0f}".replace(",", ".") if entry["price"] else "sem preço"
        return f"{'vendido por NPC' if entry['npc'] else 'nenhum NPC vende'}, {price}"
    if part == "pesos":
        return f"{_amount(entry['peso'])} LT"
    if part == "ciclos":
        return f"{len(entry)} receita{'s' if len(entry) > 1 else ''}"
    return str(entry)


def _differences(item: str, parts: list[str], names: dict) -> list[dict]:
    mine, published = in_use(), _published() or {}
    rows = []
    for part in parts:
        before, after = mine[part].get(item), published[part][item]
        if part == "itens":
            for key, label in (("name", "Nome"), ("grade", "Grau"), ("icon", "Ícone")):
                old, new = (before or {}).get(key), after[key]
                if old != new:
                    told = ("imagem antiga", "imagem nova") if key == "icon" else (str(old), str(new))
                    rows.append({"o_que": label, "antes": told[0], "depois": told[1]})
        elif part != "nomes":  # the English name shows on no screen
            label = {"receitas": "Receita", "npc": "Preço no NPC", "pesos": "Peso", "ciclos": "Ciclos de culinária"}
            rows.append(
                {"o_que": label[part], "antes": _told(part, before, names), "depois": _told(part, after, names)}
            )
    return rows


def listing(data: dict) -> dict:
    """The items of one kind: novo, mudou, so_aqui, mantidos or ultima."""
    from bdo_empire.journey_plan import fold

    with _lock:
        kind, text = str(data.get("tipo") or "novo"), fold(str(data.get("texto") or ""))
        state, found = _state(), compare()
        kept = set(state["mantidos"])
        if kind == "mantidos":
            chosen = [i for i in state["mantidos"] if i in found]
        elif kind == "ultima":
            chosen = state["ultima"]
        elif kind in KINDS:
            chosen = [i for i, f in found.items() if f["tipo"] == kind and i not in kept]
        else:
            raise ValueError("lista desconhecida")
        used = _used()
        if data.get("usados"):
            chosen = [i for i in chosen if i in used]
        names = (_published() or {"itens": {}})["itens"] | in_use()["itens"]
        if kind != "ultima":
            names = in_use()["itens"] | (_published() or {"itens": {}})["itens"]
        rows = sorted((fold(names.get(i, {}).get("name") or f"Item {i}"), int(i)) for i in chosen)
        rows = [i for name, i in rows if text in name or text == str(i)]
        try:
            start = max(0, int(data.get("desde") or 0))
        except (TypeError, ValueError) as e:
            raise ValueError("página desconhecida") from e
        return {
            "total": len(rows),
            "itens": [
                {
                    "item": i,
                    "nome": names.get(str(i), {}).get("name") or f"Item {i}",
                    "grau": names.get(str(i), {}).get("grade", 0),
                    "pagina": f"https://bdocodex.com/pt/item/{i}/",
                    "mudou": _differences(str(i), found[str(i)]["partes"], names)
                    if found.get(str(i), {}).get("tipo") == "mudou"
                    else [],
                }
                for i in rows[start : start + PAGE]
            ],
        }


# ---------- changing what is in use ----------
def _asked(data: dict, kinds: tuple[str, ...]) -> list[str]:
    given = data.get("itens")
    if not isinstance(given, list) or not given:
        raise ValueError("escolha pelo menos um item")
    found = compare()
    return [i for i in dict.fromkeys(map(str, given)) if found.get(i, {}).get("tipo") in kinds]


def _change(items: list[str], remove: bool = False) -> None:
    """Take these items from the published base, or remove them, keeping what was there."""
    if not items:
        return
    published, found, mine = _published(), compare(), in_use()
    icons = [
        i for i in items if remove or mine["itens"].get(i, {}).get("icon") != published["itens"].get(i, {}).get("icon")
    ]
    shipped, when = _shipped()
    before = _changes()
    # starting over from the program's own base when it is the newer one, as in_use does
    new = {
        p: {i: e for i, e in before[p].items() if when <= before["gerada"] or i not in shipped[p]} for p in PARTS
    }
    for item in items:
        for part in PARTS if remove else found[item]["partes"]:
            if remove:
                if item in mine[part]:
                    new[part][item] = None
            else:
                new[part][item] = published[part][item]
    _write(_folder() / "anterior.json.gz", before)
    _write(_folder() / "mudancas.json.gz", {"gerada": max(when, before["gerada"], published["gerada"]), **new})
    _save(ultima=items, quando=_now().isoformat())
    _drop_icons(icons)
    _forget()


def _drop_icons(items: list[str]) -> None:
    from bdo_empire import wizard_data

    for item in items:
        wizard_data.forget_icon(item)


def search(data: dict) -> dict:
    """Look at GitHub, and in the automatic mode take what is new. `quieto`: nobody asked."""
    with _lock:
        state = _state()
        if data.get("quieto"):
            try:
                recent = _now() - datetime.fromisoformat(state["procurado"]) < EVERY
            except (ValueError, TypeError):
                recent = False
            if state["modo"] == "desligado" or recent:
                return status()
        manifest = _manifest()
        if manifest["sha256"] != state["sha256"] or _published() is None:
            _fetch(manifest)
            _forget()
        _save(procurado=_now().isoformat(), conferida=manifest["conferida"], sha256=manifest["sha256"])
        if state["modo"] == "automatico":
            _change(_pending(state))
        return status()


def update(data: dict) -> dict:
    """Take the chosen items, or all that the player did not decide to keep."""
    with _lock:
        state = _state()
        chosen = _pending(state) if data.get("tudo") is True else _asked(data, ("novo", "mudou"))
        _save(mantidos=[i for i in state["mantidos"] if i not in set(chosen)])
        _change(chosen)
        return status()


def keep(data: dict) -> dict:
    """Keep the chosen items as they are here, or stop keeping them."""
    with _lock:
        held = _state()["mantidos"]
        chosen = _asked(data, KINDS)
        rest = [i for i in held if i not in set(chosen)]
        _save(mantidos=rest if data.get("manter") is False else rest + chosen)
        return status()


def remove(data: dict) -> dict:
    """Remove items that exist only on this computer."""
    with _lock:
        _change(_asked(data, ("so_aqui",)), remove=True)
        return status()


def undo(_data=None) -> dict:
    """Go back to before the last change. What it had brought is kept out until the player asks."""
    with _lock:
        state = _state()
        before = _folder() / "anterior.json.gz"
        if not state["ultima"] or not before.is_file():
            raise ValueError("não há atualização para desfazer")
        _write(_folder() / "mudancas.json.gz", _changes("anterior"))
        before.unlink()
        _forget()
        back = [i for i in state["ultima"] if compare().get(i, {}).get("tipo") in ("novo", "mudou")]
        _save(ultima=[], quando="", mantidos=list(dict.fromkeys(state["mantidos"] + back)))
        _drop_icons(state["ultima"])
        return status()


def set_mode(data: dict) -> dict:
    with _lock:
        if data.get("modo") not in MODES:
            raise ValueError("escolha desconhecida")
        _save(modo=data["modo"])
        if data["modo"] == "automatico":
            _change(_pending(_state()))
        return status()
