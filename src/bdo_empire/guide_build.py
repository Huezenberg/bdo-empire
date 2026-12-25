# guide_build.py
"""The mission guide of a journey, made from its empire as Workerman lays it out.

The app's page reads the open Workerman (lerWorkerman in web/app.js): towns, houses, workers and the
road of each one. build() turns that into chapters and missions, render() puts them in the
page (assets/guia.html). Only the data is kept with the journey: the page is drawn again each
time, and texts from a journey someone else exported can't become part of it as code.
"""

import json
import re
import time
from collections import Counter
from functools import cache
from pathlib import Path

from bdo_empire import data_store as ds
from bdo_empire.deco import assets_dir

DATA = "guia_dados"

TERRITORY = {
    0: "Balenos", 1: "Serendia", 2: "Calpheon", 3: "Mediah", 4: "Valência",
    6: "Kamasylvia", 7: "Drieghan", 8: "O'dyllita", 9: "Montanha do Inverno Sem Fim",
    10: "Terra do Amanhecer", 11: "Ulukita", 12: "Edania", 13: "Edania",
}  # fmt: skip
ACTIVITY = {
    "Lumbering": "Lenha", "Gathering": "Coleta", "Mining": "Mina", "Excavation": "Escav",
    "Farming": "Cultivo", "Potato Farming": "Batata", "Wheat Farming": "Trigo",
    "Corn Farming": "Milho", "Barley Farming": "Cevada", "Cinnamon Farming": "Canela",
    "Chicken Meat Production": "Frango", "Teff": "Teff", "Fig": "Figo", "Date Palm": "Tâmara",
    "Nutmeg": "Noz-moscada", "Star Anise": "Anis", "Freekeh": "Freekeh", "Fish Drying Yard": "Peixe",
    "Fleece Production": "Lã", "Grape Farming": "Uva", "Specialties": "Especial",
}  # fmt: skip
STOP = {"de", "da", "do", "das", "dos", "a", "o", "e", "na", "no", "em"}
# words that say little about a place, dropped first from a 16 letter worker name
GENERIC = {
    "fazenda", "colina", "colinas", "floresta", "mina", "minas", "ruinas", "ruínas", "vila", "acampamento",
    "pedreira", "lago", "vale", "canion", "cânion", "templo", "posto", "ponto", "sitio", "sítio", "castelo",
    "caverna", "planicie", "planície", "montanha", "bosque", "rancho", "porto", "ilha", "oasis", "oásis",
    "farm", "hill", "hills", "forest", "mine", "ruins", "village", "camp", "quarry", "lake", "valley",
    "canyon", "temple", "post", "site", "castle", "cave", "plains", "mountain", "woods", "ranch", "port",
    "island", "oasis", "of", "the", "escavação", "escavacao", "excavation", "coleta", "madeira", "plantação", "plantacao", "pasto", "jardim", "garden", "pasture", "field", "fields", "campo", "campos", "estrada", "rua", "lenhadores", "santuário", "santuario", "penhasco", "costeiro", "zona", "deserto", "cidade", "arruinada", "aldeia", "base", "cabine", "palácio", "palacio", "antigo", "antiga", "cordilheira", "monte", "ravina", "sertões", "sertoes", "órbita", "orbita", "planalto", "planície", "plain", "highlands",
}  # fmt: skip


def _roman(n: int) -> str:
    out = ""
    for value, digits in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        out += digits * (n // value)
        n %= value
    return out


@cache
def _game() -> dict:
    from bdo_empire.workerman_server import site_dir

    site = site_dir() / "data"

    def read(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    own = {f: json.loads(ds.read_text(f"{f}.json")) for f in ("nodes_pt", "npcs_pt", "skills_pt", "exploration")}
    return {
        **own,
        "zones": read(site / "plantzone.json"),
        "en": read(site / "loc.json")["en"],
        "effects": read(site / "manual" / "skills.json"),
    }


def _node(key) -> tuple[str, str]:
    english = _game()["en"]["node"].get(str(key), str(key))
    return _game()["nodes_pt"].get(str(key)) or english, english


def town_place(region: int) -> tuple[str, str]:
    """A town's name and its territory, from its region key."""
    for key, place in _game()["exploration"].items():
        if place.get("region_key") == region and place.get("is_worker_npc_town"):
            return _node(key)[0], TERRITORY.get(place.get("territory_key"), "")
    raise ValueError(f"cidade desconhecida: {region}")


def _npc(key, fallback) -> str:
    return _game()["npcs_pt"].get(str(key)) or fallback


def _item(key) -> tuple[str, str]:
    from bdo_empire.journey_plan import game

    english = _game()["en"]["item"].get(str(key), "")
    return game()["catalog"].get(str(key), {}).get("name") or english, english


def _effect(skill: str) -> str:
    f = _game()["effects"].get(skill, {})
    parts = []
    if "wspd" in f:
        parts.append(f"+{f['wspd']:g} vel. trabalho")
    if "mspd" in f:
        parts.append(f"+{f['mspd']:g}% movimento")
    if "luck" in f:
        parts.append(f"+{f['luck']:g} sorte")
    for key, text in (
        ("lvlup_wspd", "+vel. trabalho por nível"),
        ("lvlup_luck", "+sorte por nível"),
        ("base_mspd", "+movimento base"),
    ):
        if key in f:
            parts.append(text)
    return ", ".join(parts)


def short_name(parent_pt, act, limit=16):
    words = [w for w in re.split(r"[\s\-]+", parent_pt) if w and w.lower() not in STOP and w.lower() not in {"of", "the"}]
    def join(ws, a):
        return (" ".join(ws) + " " + a).strip()
    if len(join(words, act)) <= limit:
        return join(words, act)
    # 1) drop generic words (Fazenda, Colina, Floresta...) keeping at least one word
    core = [w for w in words if w.lower() not in GENERIC] or words[-1:]
    if len(join(core, act)) <= limit:
        return join(core, act)
    a = act
    # 2) initials for all but the last (most specific) word: "N. Mediah Lenha"
    ws = [w[0] + "." for w in core[:-1]] + core[-1:]
    if len(join(ws, a)) <= limit:
        return join(ws, a)
    # 3) only the last word
    ws = core[-1:]
    if len(join(ws, a)) <= limit:
        return join(ws, a)
    # 4) truncate the place word
    room = limit - len(a) - 1
    ws = [core[-1][: max(3, room - 1)] + "."]
    return join(ws, a)[:limit].strip()


def _houses(town: dict) -> list[dict]:
    rented = [h for h in town["houses"] if h["state"]]
    names = {h["hk"]: _npc(h["hk"], h.get("name") or str(h["hk"])) for h in rented}
    return [
        {
            "hk": h["hk"],
            "pt": names[h["hk"]],
            "en": h.get("name") or "",
            "cp": h["cp"],
            "uso": "Alojamento" if h["state"] == 2 else "Armazém",
            "vagas": h["lodging"] if h["state"] == 2 else h["storage"],
            "need": h["need"] or None,
            "needPt": names.get(h["need"]),
        }
        for h in rented
    ]


def _road(worker: dict, claimed: set[int], costs: dict[int, int], towns: set[int]) -> list[dict]:
    """The nodes this worker is the first to need, from the town outwards."""
    invest = []
    for key in reversed(worker["path"]):
        if key in claimed:
            continue
        claimed.add(key)
        if not costs.get(key, 0) and key in towns:
            continue
        pt, en = _node(key)
        invest.append({"nk": key, "pt": pt, "en": en, "cp": costs.get(key, 0)})
    return invest


def _free_name(place: str, activity: str, used: set[str]) -> str:
    base = name = short_name(place, activity)
    n = 2
    while name in used:
        name = f"{base[: 16 - len(f' {n}')].rstrip()} {n}"
        n += 1
    used.add(name)
    return name


def build(found: dict) -> dict:
    """Chapters and missions from what the page read in Workerman. ValueError when it can't."""
    try:
        return _build(found)
    except (AttributeError, IndexError, KeyError, TypeError) as e:
        raise ValueError(f"o Workerman respondeu em um formato desconhecido ({e})") from e


def _build(found: dict) -> dict:
    game = _game()
    workers = [w for w in found["workers"] if w.get("pzk")]
    if not workers:
        raise ValueError("este império não tem trabalhadores em nodes")
    towns = {int(k): v for k, v in found["towns"].items()}
    costs = {int(k): v["cp"] for k, v in found["nodes"].items()}
    town_nodes = {v["tnk"] for v in towns.values()}
    names = {tk: _node(t["tnk"])[0] for tk, t in towns.items()}

    def place(tk):
        e = game["exploration"].get(str(towns[tk]["tnk"]), {})
        return e.get("territory_key", 99), e.get("region_key", tk)

    chapters, claimed, used = [], set(), set()
    active = [
        tk
        for tk, t in towns.items()
        if any(w["tk"] == tk for w in workers) or any(h["state"] for h in t["houses"])
    ]
    for number, tk in enumerate(sorted(active, key=place), 1):
        town, houses, missions = towns[tk], _houses(towns[tk]), []
        mine = sorted((w for w in workers if w["tk"] == tk), key=lambda w: -(w.get("income") or 0))
        for w in mine:
            zone = game["zones"][str(w["pzk"])]
            (parent_pt, parent_en), (zone_pt, zone_en) = _node(zone["parent"]), _node(w["pzk"])
            invest = _road(w, claimed, costs, town_nodes)
            activity = ACTIVITY.get(zone_en, zone_pt.split(" ")[0])
            race = _npc(w["charkey"], w["charName"])
            short = re.sub(
                r"\b(Trabalhador(a)?|Artesão|Artesã|Mestre|Profissional|Treinado|de|da|do)\b", "", race
            )
            product_pt, product_en = _item(zone["peg"]["subgroup"]["drops"][0])
            store = w.get("storageTk")
            missions.append(
                {
                    "id": w["pzk"],
                    "pzPt": zone_pt,
                    "pzEn": zone_en,
                    "parentPt": parent_pt,
                    "parentEn": parent_en,
                    "activity": activity,
                    "invest": invest,
                    "cp": sum(i["cp"] for i in invest),
                    "charkey": w["charkey"],
                    "charPt": race,
                    "charEn": w["charName"],
                    "race": re.sub(r"\s+", " ", short).strip() or race,
                    "skills": [str(s) for s in w["skills"]],
                    "storageTk": store,
                    "storagePt": names.get(store),
                    "storageEn": towns.get(store, {}).get("name"),
                    "income": round(w.get("income") or 0, 3),
                    "name": _free_name(parent_pt, activity, used),
                    "productPt": product_pt,
                    "productEn": product_en,
                    "stats": w.get("stats"),
                }
            )
        lodging = town["lodging"] if town["success"] else None
        place_ = game["exploration"].get(str(town["tnk"]), {})
        chapters.append(
            {
                "tk": tk,
                "numeral": _roman(number),
                "pt": names[tk],
                "en": town["name"],
                "territory": TERRITORY.get(place_.get("territory_key"), ""),
                "workers": len(mine),
                "lodgingWanted": max(0, town["wantLodging"] or 0),
                "lodgingHouses": lodging,
                "p2w": town["p2wLodging"],
                "storageWanted": max(0, town["wantStorage"] or 0),
                "houses": houses,
                "cpHouses": sum(h["cp"] or 0 for h in houses),
                "missions": missions,
                "storesFor": sorted(
                    {names[w["tk"]] for w in workers if w.get("storageTk") == tk and w["tk"] != tk}
                ),
                "slotsPlan": (lodging or 0) + (town["p2wLodging"] or 0) + 1,
            }
        )

    # several zones of the same place are told apart by their number
    total = Counter(m["parentEn"] for c in chapters for m in c["missions"])
    for c in chapters:
        seen = Counter()
        for m in c["missions"]:
            seen[m["parentEn"]] += 1
            m["siblings"], m["sibIndex"] = total[m["parentEn"]], seen[m["parentEn"]]
    skills = game["en"]["skill"]
    return {
        "generated": time.strftime("%Y-%m-%d"),
        "settings": found["settings"],
        "totals": {
            "cpWorkerman": found["totals"]["cp"],
            "cpNodesWorkerman": found["totals"]["nodesCP"],
            "cpHousesWorkerman": found["totals"]["lodgage"],
            "cpNodes": sum(m["cp"] for c in chapters for m in c["missions"]),
            "cpHouses": sum(c["cpHouses"] for c in chapters),
            "profit": found["totals"]["profit"],
            "workers": len(workers),
            "chapters": len(chapters),
        },
        "leftover": [k for k in found["autotaken"] if k not in claimed and costs.get(k, 0) > 0],
        "skills": {
            k: {"pt": game["skills_pt"].get(k) or en, "en": en, "fx": _effect(k)}
            for k, en in skills.items()
        },
        "chapters": chapters,
        "towns": [
            {"tk": tk, "pt": names[tk], "en": towns[tk]["name"]} for tk in sorted(towns, key=place)
        ],
    }


def _harmless(value):
    """The same data without the characters that could make markup out of a text."""
    if isinstance(value, str):
        return re.sub(r'[<>"`]', "", value)
    if isinstance(value, list):
        return [_harmless(v) for v in value]
    if isinstance(value, dict):
        return {_harmless(k): _harmless(v) for k, v in value.items()}
    return value


def render(data: dict) -> str:
    template = assets_dir() / "guia.html"
    text = json.dumps(_harmless(data), ensure_ascii=False).replace("</", "<\\/")
    return template.read_text(encoding="utf-8").replace("__DATA__", text)
