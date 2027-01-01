# lodging.py
"""Lodging the player got for each town, with pearls or mileage, on top of the free bed and the houses.

The profile keeps {region key: beds} for each way of buying (KINDS), and `total` adds them up:
to the empire it makes no difference where a bed came from. A bought bed costs no contribution
points, so the optimizer, Workerman ("lodgingP2W") and the guide all have to know about the
same ones.
"""

LIMIT = 20  # most beds a town takes here, as in Workerman
# profile fields: pearls and mileage. The mileage goes back to zero every year, but what it bought
# stays and can't be bought again, so there is one count for all the years
KINDS = ("alojamentos", "alojamentos_milhagem")
LEGACY = "alojamentos_legacy"  # up to 2.0.63, the mileage beds of the years already closed
PEARLS = 5  # the pearl shop sells this many for a town, once per family
# region key: (name in Regioninfo.csv, most beds known to be sold there). Not confirmed in the
# game, nor if it counts the ones from mileage, so a player may type more, up to LIMIT
TOWNS = {
    5: ("Velia", 7),
    32: ("Heidel", 7),
    52: ("Glish", 6),
    77: ("Calpheon City", 7),
    88: ("Olvia", 6),
    107: ("Keplan", 6),
    120: ("Port Epheria", 5),
    126: ("Trent", 6),
    182: ("Iliya Island", 0),
    202: ("Altinova", 8),
    221: ("Tarif", 6),
    229: ("Valencia City", 7),
    601: ("Shakatu", 6),
    605: ("Sand Grain Bazaar", 5),
    619: ("Ancado Inner Harbor", 0),
    693: ("Arehaza", 5),
    706: ("Old Wisdom Tree", 6),
    735: ("Grána", 7),
    873: ("Duvencrune", 7),
    955: ("O'draxxia", 9),
    1124: ("Eilton", 6),
    1210: ("Dalbeol Village", 6),
    1219: ("Nampo's Moodle Village", 6),
    1246: ("Nopsae's Byeot County", 6),
    218: ("Asparkan", 5),
    1375: ("Muzgar", 5),
    1420: ("Yukjo Street", 5),
    1424: ("Godu Village", 6),
    1444: ("Bukpo", 6),
    1553: ("Hakinza Sanctuary", 7),
    1733: ("Angavu Outpost", 6),
}


def specifications(owned: dict | None = None) -> dict[str, dict]:
    """What the optimizer reads for every town, with the beds the player owns."""
    owned = clean(owned)
    return {
        town: {"bonus": beds, "reserved": 0, "prepaid": 0, "bonus_ub": max(most, beds)}
        for key, (town, most) in TOWNS.items()
        for beds in [owned.get(str(key), 0)]
    }


def total(profile: dict) -> dict[str, int]:
    """The beds of each town, however they were bought."""
    kinds = [profile.get(kind) or {} for kind in KINDS]
    return clean({k: sum(beds.get(k, 0) for beds in kinds) for k in {k for b in kinds for k in b}})


def merge_legacy(profile: dict) -> dict:
    """An older profile with its "Legacy" beds counted as mileage: the player still has them."""
    profile = dict(profile)
    old, now = clean(profile.pop(LEGACY, None)), profile.get("alojamentos_milhagem")
    if old:
        now = clean(now)
        profile["alojamentos_milhagem"] = {k: now.get(k, 0) + old.get(k, 0) for k in {**now, **old}}
    return profile


def clean(owned) -> dict[str, int]:
    """Only known towns with at least one bed, never more than LIMIT."""
    out = {}
    for key, (_, most) in TOWNS.items():
        beds = owned.get(str(key)) if isinstance(owned, dict) else None
        if most and isinstance(beds, int) and not isinstance(beds, bool) and beds > 0:
            out[str(key)] = min(beds, LIMIT)
    return out


def options() -> list[dict]:
    """The towns that sell beds, by territory, as the page draws them."""
    from bdo_empire.guide_build import town_place

    groups: dict[str, list[dict]] = {}
    for key, (_, most) in TOWNS.items():
        if most:
            name, territory = town_place(key)
            groups.setdefault(territory, []).append({"id": str(key), "nome": name, "perolas": PEARLS})
    return [{"regiao": k, "cidades": v} for k, v in groups.items()]
