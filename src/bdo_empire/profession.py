# profession.py
"""What a whole life skill uses, for a journey's focus.

A focus is broad: it favours the node materials that most recipes of the profession need,
whatever the player ends up making. Asking for one item in particular is the backpack's job.
So a focus sets no goals. It only makes those materials count for more than their silver when
the optimizer compares nodes, the more recipes use them the more they count.
"""

from collections import Counter
from functools import cache

from bdo_empire import fences

KINDS = {"culinaria": ("Cooking",), "alquimia": ("Alchemy", "Simple Alchemy")}
OF_FOCUS = {
    "culinaria": ["culinaria"],
    "alquimia": ["alquimia"],
    "misto": ["culinaria", "alquimia"],
}
EXTRA = 3.0  # how much more than its silver the most used material counts


@cache
def uses(profession: str) -> dict[int, int]:
    """{node material: how many products of the profession need it}, substitutes included."""
    from bdo_empire.craft_goals import expand_targets
    from bdo_empire.journey_plan import game

    data = game()
    recipes, drops = data["recipes"]["recipes"], set(data["node_counts"])
    kinds = KINDS[profession]
    found: Counter[int] = Counter()
    for product, options in recipes.items():
        recipe = next((r for kind in kinds for r in options if r["kind"] == kind), None)
        if recipe is None or str(product) not in data["catalog"]:
            continue
        needs: set[int] = set()
        for item, _, _ in recipe["in"]:
            # a recipe that takes wheat takes any grain
            same = {i for i in fences.group(int(item), recipe["kind"])[0] if i in drops}
            needs |= same or {
                int(i) for i in expand_targets({int(item): 1}, recipes, drops)["items"]
            }
        found.update(needs)
    return dict(found)


def weights(focus: str | None) -> dict[int, float]:
    """{node material: 0 to 1}, 1 for the one that most recipes use."""
    out: dict[int, float] = {}
    for profession in OF_FOCUS.get(focus or "", []):
        count = uses(profession)
        most = max(count.values(), default=1)
        for item, n in count.items():
            out[item] = max(out.get(item, 0.0), round((n / most) ** 0.5, 3))
    return out


def most_used(profession: str, many: int = 8) -> list[int]:
    count = uses(profession)
    return sorted(count, key=lambda i: (-count[i], i))[:many]


def favour(plant_values: dict, prices: dict, weight: dict[int, float]) -> None:
    """Raise every node's value by the materials of the focus, keeping its true silver aside."""
    price = {int(i): v for i, v in prices.items() if str(i).lstrip("-").isdigit()}
    for towns in plant_values.values():
        for prize in towns.values():
            prize["silver"] = prize["value"]
            prize["value"] += EXTRA * sum(
                q * price.get(int(i), 0) * weight.get(int(i), 0.0)
                for i, q in prize.get("yields", {}).items()
            )


def restore(G, plant_values: dict) -> None:
    """Back to true silver, once the empire is chosen."""
    for t in G.attrs["terminals"]:
        towns = plant_values.get(G[t]["waypoint_key"], {})
        for r in G[t]["prizes"]:
            prize = towns.get(G[r]["region_key"], {})
            if "silver" in prize:
                G[t]["prizes"][r] = int(prize["silver"])
    for towns in plant_values.values():
        for prize in towns.values():
            prize["value"] = prize.pop("silver", prize["value"])
