# character.py
"""Meu personagem: the player's facts, asked once and used by every screen.

One profile per computer, saved as perfil.json in the progress folder. A field the player
has not filled in stays None: nothing is guessed on their behalf.
"""

import math

from bdo_empire import lodging, progress, storage

PROFILE = "perfil"

SERVERS = ["sa", "na", "eu", "sea", "kr", "jp", "tw", "th", "mena", "ru"]

# Market: the seller keeps 65% of the price, and each bonus raises that share.
MARKET_KEPT = 0.65
VALUE_PACK_BONUS = 0.30
MERCHANT_RING_BONUS = 0.05
FAME_BONUSES = [0, 0.5, 1, 1.5]  # percent, for family fame of 0, 1000, 4000 and 7000

FAIRY_LEVELS = 5  # Passos Leves: each level raises the weight limit by 5%
FAIRY_STEP = 0.05

# grade key, label, highest level
GRADES = [
    ("novato", "Novato", 10),
    ("aprendiz", "Aprendiz", 10),
    ("habil", "Hábil", 10),
    ("profissional", "Profissional", 10),
    ("artesao", "Artesão", 10),
    ("mestre", "Mestre", 30),
    ("guru", "Guru", 80),
]

# life skill key, label, has mastery points in the game
LIFE_SKILLS = [
    ("culinaria", "Culinária", True),
    ("alquimia", "Alquimia", True),
    ("processamento", "Processamento", True),
    ("coleta", "Coleta", True),
    ("cultivo", "Cultivo", False),
    ("comercio", "Comércio", False),
    ("pesca", "Pesca", True),
    ("caca", "Caça", True),
    ("adestramento", "Treinamento", True),
    ("navegacao", "Navegação", True),
    ("escambo", "Permuta", False),
]

# key: (lowest, highest, whole number)
NUMBERS = {
    "cp": (0, 2000, True),
    "energia": (0, 5000, True),
    "peso_total": (0, 100_000, False),
    "peso_usado": (0, 100_000, False),
    "tempo_culinaria": (0.1, 60, False),
    "tempo_alquimia": (0.1, 60, False),
}
MASTERY = (0, 5000, True)
SLOTS = 176  # a warehouse stops at 192, and starts with 16 on most servers

# what the calculations can't do without; the rest is optional
REQUIRED = ["cp", "peso_total", "peso_usado"]
REQUIRED_SKILLS = ["culinaria", "alquimia", "cultivo", "comercio"]


class Invalid(ValueError):
    """Refused values, as {field: message for the player}."""

    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def empty() -> dict:
    return {
        "v": 1,
        **dict.fromkeys(NUMBERS),
        "servidor": "sa",
        "pacote_valor": False,
        "anel_comerciante": False,
        "fama": 0,
        "passos_leves": 0,
        **{kind: {} for kind in lodging.KINDS},
        "armazens": {},  # warehouse slots bought with pearls, by region key
        "armazens_max": [],  # the warehouses that already have every slot, however they got them
        "vidas": {
            key: {"grau": None, "nivel": None, **({"maestria": None} if mastery else {})}
            for key, _, mastery in LIFE_SKILLS
        },
    }


def _br(n: float) -> str:
    """1234.5 -> "1.234,5"."""
    return f"{n:,}".translate(str.maketrans(",.", ".,"))


def _number(value, low, high, whole):
    """The number, or None when left blank. ValueError carries the message."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError("Digite um número.")
    if whole and value != int(value):
        raise ValueError("Use um número inteiro.")
    if not low <= value <= high:
        raise ValueError(f"Use um valor entre {_br(low)} e {_br(high)}.")
    return int(value) if whole else value


def _life_skill(given: dict, mastery: bool) -> dict:
    grades = {key: top for key, _, top in GRADES}
    grade = given.get("grau") or None
    if grade is not None and grade not in grades:
        raise ValueError("Escolha um grau da lista.")
    out = {
        "grau": grade,
        "nivel": (_number(given.get("nivel"), 1, grades[grade], True) or 1) if grade else None,
    }
    if mastery:
        out["maestria"] = _number(given.get("maestria"), *MASTERY)
    return out


def clean(data) -> dict:
    """A complete, checked profile. Raises Invalid with every refused field."""
    if not isinstance(data, dict):
        raise Invalid({"": "Formato desconhecido."})
    out, errors = empty(), {}

    def take(field, read):
        try:
            return read()
        except ValueError as e:
            errors[field] = str(e)
            return None

    for key, (low, high, whole) in NUMBERS.items():
        out[key] = take(key, lambda k=key, a=low, b=high, w=whole: _number(data.get(k), a, b, w))
    if data.get("servidor", "sa") in SERVERS:
        out["servidor"] = data.get("servidor", "sa")
    else:
        errors["servidor"] = "Escolha um servidor da lista."
    for key in ("pacote_valor", "anel_comerciante"):
        out[key] = data.get(key) is True
    if data.get("fama", 0) in FAME_BONUSES:
        out["fama"] = data.get("fama", 0)
    else:
        errors["fama"] = "Escolha 0%, 0,5%, 1% ou 1,5%."
    if data.get("passos_leves", 0) in range(FAIRY_LEVELS + 1):
        out["passos_leves"] = data.get("passos_leves", 0)
    else:
        errors["passos_leves"] = "Escolha um nível de 0 a 5."
    for key, (_, most) in lodging.TOWNS.items():
        left = lodging.LIMIT if most else 0
        for kind in lodging.KINDS:
            beds = data.get(kind) if isinstance(data.get(kind), dict) else {}
            given = beds.get(str(key))
            n = take(f"{kind}.{key}", lambda v=given, m=left: _number(v, 0, m, True))
            if n is None and most and left < lodging.LIMIT and f"{kind}.{key}" in errors:
                errors[f"{kind}.{key}"] = f"A soma vai até {lodging.LIMIT}."
            if n:
                out[kind][str(key)] = n
                left -= n
    slots = data.get("armazens") if isinstance(data.get("armazens"), dict) else {}
    for key in map(str, lodging.TOWNS):
        n = take(f"armazens.{key}", lambda v=slots.get(key): _number(v, 0, SLOTS, True))
        if n:
            out["armazens"][key] = n
    full = data.get("armazens_max") if isinstance(data.get("armazens_max"), list) else []
    out["armazens_max"] = [key for key in map(str, lodging.TOWNS) if key in full]
    skills = data.get("vidas") if isinstance(data.get("vidas"), dict) else {}
    for key, _, mastery in LIFE_SKILLS:
        given = skills.get(key) if isinstance(skills.get(key), dict) else {}
        skill = take(f"vidas.{key}", lambda g=given, m=mastery: _life_skill(g, m))
        if skill:
            out["vidas"][key] = skill
    if errors:
        raise Invalid(errors)
    return out


def load() -> dict | None:
    """The saved profile, or None when the player never filled it in."""
    saved = progress.load(PROFILE)
    if saved is None:
        return None
    if isinstance(saved, dict):
        saved = lodging.merge_legacy(saved)
    try:
        return clean(saved)
    except Invalid as e:
        # keep what is still good when a newer or hand-edited file has a bad field
        for field in e.errors:
            group, _, key = field.partition(".")
            if key and isinstance(saved.get(group), dict):
                saved[group].pop(key, None)
            else:
                saved.pop(group, None)
        return clean(saved)


def save(data) -> dict:
    profile = clean(data)
    progress.save(PROFILE, profile)
    return profile


# ---------- what the other screens use ----------
def market_kept(profile: dict) -> float:
    """Share of the market price that reaches the seller, e.g. 0.88725."""
    bonus = (
        (VALUE_PACK_BONUS if profile["pacote_valor"] else 0)
        + (MERCHANT_RING_BONUS if profile["anel_comerciante"] else 0)
        + profile["fama"] / 100
    )
    return round(MARKET_KEPT * (1 + bonus), 6)


def weight_limit(profile: dict) -> float | None:
    """LT the character can carry with the fairy's Passos Leves."""
    if profile["peso_total"] is None:
        return None
    return round(profile["peso_total"] * (1 + FAIRY_STEP * profile["passos_leves"]), 2)


def level_label(skill: dict) -> str | None:
    """The journey's label for a life skill level: "Guru 1", "Mestre 3" or "Nível 24"."""
    if not skill["grau"]:
        return None
    keys = [key for key, _, _ in GRADES]
    if skill["grau"] in ("mestre", "guru"):
        return f"{dict((k, n) for k, n, _ in GRADES)[skill['grau']]} {skill['nivel']}"
    return f"Nível {keys.index(skill['grau']) * 10 + skill['nivel']}"


def slots(profile: dict, start: int | None = None) -> dict[str, int]:
    """{region key: warehouse slots on top of the `start` ones, which every town has}.

    A warehouse marked as complete has all that the game allows, whatever was typed for it.
    """
    if start is None:
        start = storage.free_slots(profile["servidor"], profile["pacote_valor"])
    return {**profile["armazens"], **dict.fromkeys(profile["armazens_max"], storage.MOST - start)}


def missing(profile: dict) -> list[str]:
    """The required fields still blank, as the page names them."""
    skills = [f"vidas.{k}" for k in REQUIRED_SKILLS if not profile["vidas"][k]["grau"]]
    return [k for k in REQUIRED if profile[k] is None] + skills


def warehouse_towns() -> list[dict]:
    from bdo_empire import warehouses

    return warehouses.towns()


def options() -> dict:
    """Everything the page needs to draw the form and preview the tax."""
    return {
        "servidores": SERVERS,
        "famas": FAME_BONUSES,
        "graus": [{"id": k, "nome": n, "max": m} for k, n, m in GRADES],
        "vidas": [{"id": k, "nome": n, "maestria": m} for k, n, m in LIFE_SKILLS],
        "imposto": {
            "base": MARKET_KEPT,
            "pacote": VALUE_PACK_BONUS,
            "anel": MERCHANT_RING_BONUS,
        },
        "obrigatorios": [*REQUIRED, *(f"vidas.{k}" for k in REQUIRED_SKILLS)],
        "alojamentos": lodging.options(),
        "armazens": warehouse_towns(),
        "fada": {"niveis": FAIRY_LEVELS, "passo": FAIRY_STEP},
    }
