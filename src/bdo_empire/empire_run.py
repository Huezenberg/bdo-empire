# empire_run.py
"""The optimizer pipeline without a window, for the guided journey.

    prices = fetch_prices("sa", 0.845, report)        # market + vendor prices, like workerman
    result = run(budget=300, shares=..., prices=prices, controller=..., report=...)

`report(step, text)` receives progress for the UI; `step` is one of STEPS.
"""

import json
import time
import urllib.request
from collections.abc import Callable
from math import inf, isfinite

from bdo_empire import data_store as ds
from bdo_empire import profession
from bdo_empire.api_common import FARMING_WORKER_SILVER_PER_DAY_KEY
from bdo_empire.storage import Plan

STEPS = ("prices", "values", "graph", "solve", "export")

ARSHA_REGION = {"sea": "sea", "th": "th", "mena": "mena"}
WORKERMAN_REGION = {
    "sa": "SA",
    "na": "NA",
    "eu": "EU",
    "ru": "RU",
    "kr": "KR",
    "jp": "JP",
    "tw": "TW",
    "mena": "MENA",
    "sea": "ASIA",
    "th": "ASIA",
}
TAX_OPTIONS = [  # label, market tax kept (same table as workerman's settings)
    ("Sem Pacote Econômico, fama < 1000", 0.65),
    ("Sem Pacote Econômico, fama 1000+", 0.65325),
    ("Sem Pacote Econômico, fama 4000+", 0.6565),
    ("Sem Pacote Econômico, fama 7000+", 0.65975),
    ("Com Pacote Econômico, fama < 1000", 0.845),
    ("Com Pacote Econômico, fama 1000+", 0.84825),
    ("Com Pacote Econômico, fama 4000+", 0.8515),
    ("Com Pacote Econômico, fama 7000+", 0.85475),
    ("Com Pacote Econômico, fama 7000+ e Anel de Comerciante Rico", 0.88725),
    ("Não vou vender nada (guardar tudo)", 1.0),
]
TIME_OPTIONS = [  # label, solver time limit in seconds
    ("Rápido: até 5 minutos", 300),
    ("Recomendado: até 15 minutos", 900),
    ("Caprichado: até 30 minutos", 1800),
    ("Máximo: até 60 minutos", 3600),
]

Report = Callable[[str, str], None]


def drop_items() -> list[str]:
    pz = ds.read_json("plantzone_drops.json")
    keys = ("unlucky", "lucky", "unlucky_gi", "lucky_gi")
    return sorted(
        {str(i) for d in pz.values() for k in keys for i in (d.get(k) or {})}, key=int
    )


def _arsha(region: str, ids: list[str]) -> dict[str, tuple[int, int]]:
    """{item: (base price, units for sale)} of the ones the market lists."""
    query = "&".join(f"id={i}" for i in ids)
    url = f"https://api.arsha.io/v2/{ARSHA_REGION.get(region, region)}/item?{query}&lang=en"
    req = urllib.request.Request(url, headers={"User-Agent": "bdo-empire"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    out = {}
    for e in data if isinstance(data, list) else [data]:
        if isinstance(e, dict) and e.get("basePrice", 0) > 0:
            out[str(e["id"])] = int(e["basePrice"]), int(e.get("currentStock", 0))
    return out


def fetch_prices(
    region: str, tax: float, report: Report | None = None, max_age_h: float = 1.0
) -> dict:
    """Effective prices for every node drop: market x tax, vendor price, or computed sacks.

    Mirrors workerman's prices getter. Market prices are cached per region for an hour,
    and the last cache is used when the market can't be reached.
    """
    report = report or (lambda *_: None)
    vendor = {str(k): v for k, v in ds.read_json("vendor_prices.json").items()}
    calculated = {
        str(k): {str(c): q for c, q in comp.items()}
        for k, comp in ds.read_json("calculated_prices.json").items()
    }
    info = (
        {str(k): v for k, v in ds.read_json("item_info.json").items()}
        if ds.is_file("item_info.json")
        else {}
    )
    items = drop_items()
    need = sorted(
        {*items, *(c for comp in calculated.values() for c in comp)}
        - set(vendor)
        - set(calculated),
        key=int,
    )

    cache_file = ds.path() / f"market_prices_{region}.json"
    cache = {}
    if cache_file.is_file():
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except ValueError:
            cache = {}
    market: dict[str, int] = cache.get("prices", {})
    fresh = "stock" in cache and time.time() - cache.get("time", 0) < max_age_h * 3600
    if not fresh:
        from concurrent.futures import ThreadPoolExecutor

        found: dict[str, tuple[int, int]] = {}
        batches = [need[k : k + 10] for k in range(0, len(need), 10)]
        done = 0

        def get(batch):
            try:
                return _arsha(region, batch)
            except Exception:  # noqa: BLE001 - retried one by one below
                return {}

        with ThreadPoolExecutor(max_workers=6) as pool:
            for part in pool.map(get, batches):
                found.update(part)
                done += 1
                report(
                    "prices",
                    f"Consultando o mercado: {min(done * 10, len(need))} de {len(need)} itens",
                )
        missing = [i for i in need if i not in found]
        with ThreadPoolExecutor(max_workers=6) as pool:
            for part in pool.map(get, [[i] for i in missing]):
                found.update(part)
        market = {i: price for i, (price, _) in found.items()}
        if len(market) < len(need) * 0.5:
            old = cache.get("prices", {})
            if not old:
                raise RuntimeError(
                    "não consegui falar com o mercado (api.arsha.io). Verifique a internet."
                )
            report(
                "prices", "O mercado não respondeu: usando os últimos preços salvos."
            )
            market = old
        else:
            cache_file.write_text(
                json.dumps(
                    {
                        "time": time.time(),
                        "prices": market,
                        "stock": {i: n for i, (_, n) in found.items()},
                    }
                ),
                encoding="utf-8",
            )

    prices: dict[str, float] = {}
    for i in {*items, *(c for comp in calculated.values() for c in comp)}:
        if i in vendor:
            prices[i] = vendor[i]
        elif i in market:
            prices[i] = market[i] * tax
        else:
            prices[i] = (
                info.get(i, {}).get("vendorPrice", 0)
                if isinstance(info.get(i), dict)
                else 0
            )
    for i, comp in calculated.items():
        prices[i] = sum(prices.get(c, 0) * q for c, q in comp.items())
    report(
        "prices",
        f"Preços prontos: {sum(1 for i in items if i in market)} itens com preço de mercado.",
    )
    return {i: prices.get(i, 0) for i in items} | {i: prices[i] for i in calculated}


def scarce_items(region: str, wanted: dict[int, float]) -> set[int]:
    """Items that can't simply be bought: no NPC sells them, and the market, as fetch_prices
    last saw it, has less for sale than the `wanted` units a day."""
    from bdo_empire.shopping import npc_prices

    try:
        cache = json.loads(
            (ds.path() / f"market_prices_{region}.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return set()  # unknown stock: judge by silver alone
    stock = cache.get("stock")
    if stock is None:
        return set()
    short = [i for i, qty in wanted.items() if stock.get(str(i), 0) < qty]
    npc = npc_prices(short) if short else {}
    return {i for i in short if not npc[str(i)]["npc"]}


MET = 0.001  # goals missed by less than this share count as met, as in the report


def distance(value: float, searched: dict) -> float | None:
    """Share of the best empire possible that this one may lack, at most, by HiGHS's proof.

    None when the calculation stopped before HiGHS had any proof.

    Counted from an empty empire: no silver and every goal missed is worth nothing.
    """
    if not isfinite(searched["limite"]):
        return None
    nothing = -searched["metas"]
    most = searched["limite"] - nothing
    return min(max(searched["limite"] - value, 0.0) / most, 1.0) if most > 0 else 0.0


def silver_distance(value: float, silver: float, searched: dict) -> float | None:
    """Share of the best silver possible that this empire may lack, when it already meets the goals.

    The goals weigh thousands of times more than silver, so `distance` alone would look perfect.
    `silver` is in millions a day, as `value`. None without a proof or with goals still to meet.
    """
    if not isfinite(searched["limite"]) or silver - value > MET * searched["metas"]:
        return None
    lack = max(searched["limite"] - value, 0.0)
    return lack / (silver + lack) if silver + lack > 0 else 0.0


def run(
    budget: int,
    shares: dict,
    prices: dict,
    controller,
    report: Report | None = None,
    time_limit: float = 900,
    lodging: dict | None = None,
    on_improve: Callable[[float], None] | None = None,
    on_news: Callable[..., None] | None = None,
    worth: dict | None = None,
    region: str | None = None,
    named: list[int] | None = None,
    favoured: dict | None = None,
    value_pack: bool = False,
    slots: dict | None = None,
    ignore_slots: bool = False,
) -> dict:
    """Optimize the empire. Returns workerman json, value per day and the goals report.

    `worth` turns on viability.py for the items asked from all nodes:
    {"fator": ..., "prata": ..., "forcados": [node, ...]}. With `region`, goals of items the
    market can't supply come before the others, and so do the `named` ones, which the player picked.
    `favoured` are the weights of profession.py, for a journey with a focus.
    The budget covers all that Workerman counts: nodes, lodging and warehouses. `slots` are the
    ones bought for each town, and with `ignore_slots` no point is kept for warehouses.
    """
    from bdo_empire import main as M
    from bdo_empire.generate_graph_data import generate_graph_data
    from bdo_empire.generate_reference_data import generate_reference_data
    from bdo_empire.generate_workerman_data import generate_workerman_data
    from bdo_empire.optimize_highspy import (
        max_item_yields,
        optimize,
        resolve_item_goals,
    )
    from bdo_empire.solver_highspy import SolverController

    report = report or (lambda *_: None)
    config = M.optimize_config.copy()
    config["budget"] = int(budget)
    solver = dict(M.solver_config)
    solver["time_limit"] = float(time_limit)
    solver["mip_improvement_timeout"] = inf
    solver["log_to_console"] = False
    config["solver"] = solver
    config["guided"] = True
    config["item_goals"] = {}
    config["item_shares"] = {int(k): float(v) for k, v in shares.items()}
    lodging = lodging or M.lodging_specifications
    p = dict(prices)
    p.setdefault(FARMING_WORKER_SILVER_PER_DAY_KEY, 0)

    report(
        "values",
        "Calculando quanto cada node rende em cada cidade (a parte mais pesada)...",
    )
    data = generate_reference_data(config, p, {}, lodging, [])
    data["base_empire"] = None
    favoured = {int(i): float(w) for i, w in (favoured or {}).items()}
    if favoured:
        profession.favour(data["plant_values"], p, favoured)
    report("graph", "Montando o mapa de nodes, cidades e caminhos...")
    data = generate_graph_data(data)

    viable = None
    full = [int(k) for k, v in shares.items() if float(v) >= 1]
    best = max_item_yields(data["solver_graph"])
    scarce = scarce_items(region, {int(i): best.get(int(i), 0.0) for i in shares}) if region else set()
    config["scarce_goals"] = data["config"]["scarce_goals"] = sorted(scarce)
    config["named_goals"] = data["config"]["named_goals"] = list(named or [])
    if worth and full:
        from bdo_empire.viability import assess

        report("graph", "Separando os nodes que não valem o CP...")
        viable = assess(
            data["solver_graph"],
            full,
            scarce,
            budget,
            worth["fator"],
            worth["prata"],
            {int(n) for n in worth.get("forcados", [])},
        )

    if on_improve:  # set after value generation: callables can't go to the worker pool
        data["config"]["on_improve"] = on_improve
    if on_news:
        data["config"]["on_news"] = on_news
        data["config"]["silver"] = {  # without what the focus adds
            (node, town): prize.get("silver", prize["value"])
            for node, towns in data["plant_values"].items()
            for town, prize in towns.items()
        }
    report("solve", "Procurando a melhor combinação de nodes...")
    t0 = time.time()
    model, variables = found = optimize(data, controller)
    plan = Plan(*found, data["solver_graph"], lodging, region, value_pack, slots, ignore_slots)
    for _ in range(6):
        if plan.total <= budget:
            break
        # only servers with few free slots get here: leave room for the warehouses
        report("solve", "Abrindo espaço nos pontos para os armazéns...")
        data["config"]["budget"] -= plan.total - budget
        data["config"]["solver"]["time_limit"] = max(60.0, float(time_limit) * 0.3)
        model, variables = found = optimize(data, SolverController())
        plan = Plan(*found, data["solver_graph"], lodging, region, value_pack, slots, ignore_slots)
    info = model.getInfo()
    searched = variables["search"]
    if info.primal_solution_status == 0 or plan.total > budget:
        raise RuntimeError(
            "o otimizador não encontrou nenhuma solução válida. Tente mais CP ou menos metas."
        )

    report("export", "Gerando o império para o Workerman...")
    chosen = [pair for pair, var in variables["x_t_r"].items() if round(model.variableValue(var)) == 1]
    # what the optimizer compared: silver, plus what the focus adds to it
    weights = {(t, r): data["solver_graph"][t].get("prizes", {}).get(r, 0.0) for t, r in chosen}
    weighed = sum(weights.values())
    if favoured:
        profession.restore(data["solver_graph"], data["plant_values"])
    wm = generate_workerman_data((model, variables), lodging, data)
    plan.apply(wm, WORKERMAN_REGION.get(region or ""), value_pack)
    searched["provado"] = searched["provado"] and data["config"]["budget"] == int(budget)

    G = data["solver_graph"]
    targets = resolve_item_goals(G, config)
    best = max_item_yields(G)
    got: dict[int, float] = {}
    silver_day = 0.0
    taken = set()
    workers = {}
    for t, r in chosen:
        workers[str(G[t]["waypoint_key"])] = {
            "prata": G[t].get("prizes", {}).get(r, 0.0),
            "peso": weights[t, r],
            "itens": {str(i): q for i, q in G[t].get("yields", {}).get(r, {}).items()},
        }
        taken.add(G[t]["waypoint_key"])
        silver_day += G[t].get("prizes", {}).get(r, 0.0)
        for item, q in G[t].get("yields", {}).get(r, {}).items():
            got[int(item)] = got.get(int(item), 0) + q
    for row in viable["cortados"] if viable else []:
        row["usado"] = row["node"] in taken
    goals = [
        {"item": k, "escasso": k in scarce, "target": v, "got": got.get(k, 0.0), "max": best.get(k, 0.0)}
        for k, v in sorted(targets.items(), key=lambda kv: -kv[1])
    ]
    return {
        "workerman": wm,
        "trabalhadores": workers,  # by worker node, for warehouses.py
        "espacos": dict(slots or {}),
        "cp_usado": plan.summary(),
        "value": silver_day,
        "objective": info.objective_function_value,
        "gap": 0.0 if searched["provado"] else distance(info.objective_function_value, searched),
        "gap_prata": silver_distance(info.objective_function_value, weighed / 1e6, searched),
        "provado": searched["provado"],
        "seconds": time.time() - t0,
        "goals": goals,
        "favorecidos": sorted(
            ({"item": i, "peso": w, "por_dia": got[i]} for i, w in favoured.items() if got.get(i)),
            key=lambda m: -m["peso"],
        ),
        "viabilidade": viable,
        "nodes": sum(
            1 for w in wm.get("userWorkers", []) if isinstance(w.get("job"), dict)
        ),
    }
