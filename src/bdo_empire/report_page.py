# report_page.py
"""The final report of a journey: what it produces, and what was left out and why.

describe() puts names on a saved result, for the app's Resultado screen and for the page;
render() is that page, on its own in one file so it can be sent to someone.
"""

import json
import time
from functools import cache
from html import escape
from pathlib import Path
from string import Template

from bdo_empire import data_store as ds

REPORT = "relatorio.html"


@cache
def _nodes() -> tuple[dict, dict]:
    return json.loads(ds.read_text("nodes_pt.json")), json.loads(ds.read_text("exploration.json"))


def node_name(key) -> str:
    """ "Escavação, Túmulo do Pensamento Adormecido": what is done there, and the place."""
    names, places = _nodes()
    own = names.get(str(key), f"Node {key}")
    links = places.get(str(key), {}).get("link_list") or []
    return f"{own}, {names.get(str(links[0]), '')}".rstrip(", ") if links else own


def br(n: float, places: int = 0) -> str:
    return f"{n:,.{places}f}".translate(str.maketrans(",.", ".,"))


def _reason(why: dict, factor: float, silver: float) -> str:
    if why["escasso"]:
        # 2.04 must not read as "2,0 times, and the limit is 2,0"
        digits = 1 if round(why["vezes"], 1) > factor else 2
        return (
            f"Cada unidade custa {br(why['vezes'], digits)} vezes o CP típico desse item. "
            f"O limite escolhido é {br(factor, 1)}."
        )
    if not why["prata_cp_outros"]:
        return "Não rende prata suficiente para o CP que gasta."
    share = why["prata_cp"] / why["prata_cp_outros"] * 100
    return (
        f"O mercado vende esse item, e o node rende só {br(share)}% da prata que o mesmo CP "
        f"rende em outro lugar. O mínimo é {br(silver * 100)}%."
    )


def describe(result: dict) -> dict:
    """A saved result without the empire itself, with names and reasons."""
    from bdo_empire import lodging, profession
    from bdo_empire.journey_plan import name

    focus = result.get("foco")
    uses = {k: profession.uses(k) for k in profession.OF_FOCUS.get(focus or "", [])}
    out = {
        "prata": result["value"],
        "nodes": result["nodes"],
        "folga": result["gap"],
        "folga_prata": result.get("gap_prata"),
        "provado": result.get("provado", False),
        "cp": result.get("cp"),
        "cp_usado": result.get("cp_usado"),
        "busca": result.get("busca"),
        "armazens": result.get("armazens"),
        "alojamentos": lodging.clean(result.get("alojamentos")),
        "feito": result.get("feito"),
        "metas": [
            {
                "item": g["item"],
                "nome": name(g["item"]),
                "escasso": g.get("escasso", False),
                "pedido": g["target"],
                "produz": g["got"],
                "ok": g["got"] >= g["target"] * 0.999,
            }
            for g in sorted(result["goals"], key=lambda g: not g.get("escasso"))
        ],
        "foco": focus if uses else None,
        "favorecidos": [
            {
                "nome": name(m["item"]),
                "por_dia": m["por_dia"],
                "receitas": sum(count.get(m["item"], 0) for count in uses.values()),
            }
            for m in result.get("favorecidos") or []
        ],
        "viavel": None,
    }
    worth = result.get("viabilidade")
    if worth:
        out["viavel"] = {
            "itens": [{**i, "nome": name(i["item"])} for i in worth["itens"]],
            "cortados": [
                {
                    "node": c["node"],
                    "nome": node_name(c["node"]),
                    "forcado": c["forcado"],
                    "usado": c["usado"],
                    "cp": c["motivos"][0]["cp"],
                    "itens": [
                        {"nome": name(w["item"]), "por_dia": w["por_dia"]} for w in c["motivos"]
                    ],
                    "motivo": _reason(c["motivos"][0], worth["fator"], worth["prata"]),
                }
                for c in worth["cortados"]
            ],
        }
    return out


# ---------- the page ----------
def _table(heads: list[str], rows: list[list[str]], numbers: set[int]) -> str:
    def cell(tag, i, text):
        return f"<{tag}{' class=n' if i in numbers else ''}>{text}</{tag}>"

    head = "".join(cell("th", i, h) for i, h in enumerate(heads))
    body = "".join(
        "<tr>" + "".join(cell("td", i, c) for i, c in enumerate(r)) + "</tr>" for r in rows
    )
    return f"<div class=t><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


FOCUS_NAMES = {"culinaria": "Culinária", "alquimia": "Alquimia", "misto": "Culinária e Alquimia"}


def _focus(r: dict) -> str:
    if not r["foco"]:
        return ""
    rows = [
        [escape(m["nome"]), br(m["por_dia"]), br(m["receitas"])] for m in r["favorecidos"]
    ]
    return f"<h2>Materiais de {FOCUS_NAMES[r['foco']]}</h2>" + _table(
        ["Material", "Produz por dia", "Receitas que usam"], rows, {1, 2}
    )


def _goals(r: dict) -> str:
    if not r["metas"]:
        rest = "favorecer o foco e render prata" if r["foco"] else "render prata"
        return f"<p>Esta jornada não tem metas: todo o CP foi usado para {rest}.</p>"
    rows = [
        [
            escape(g["nome"]) + (" (falta no mercado, tem prioridade)" if g["escasso"] else ""),
            br(g["pedido"]),
            br(g["produz"]),
            "<b class=ok>Atingida</b>" if g["ok"] else "<b class=no>Faltou CP</b>",
        ]
        for g in r["metas"]
    ]
    return _table(["Material", "Pedido por dia", "Produz por dia", "Meta"], rows, {1, 2})


def _cuts(r: dict) -> str:
    worth = r["viavel"]
    if worth is None:
        return "<p>O corte de nodes caros estava desligado, ou nenhum item pedia todos os nodes.</p>"
    if not worth["cortados"]:
        return "<p>Todos os nodes dos itens pedidos valem o CP que custam.</p>"
    rows = [
        [
            f"<strong>{escape(c['nome'])}</strong>",
            escape(", ".join(f"{i['nome']} ({br(i['por_dia'])} por dia)" for i in c["itens"])),
            br(c["cp"]),
            c["motivo"]
            + (" <b>Mantido porque você pediu.</b>" if c["forcado"] else "")
            + (" <b>Entrou mesmo assim, só pela prata.</b>" if c["usado"] and not c["forcado"] else ""),
        ]
        for c in worth["cortados"]
    ]
    return _table(["Node", "O que dá", "CP a mais", "Por que ficou de fora"], rows, {2})


def _items(r: dict) -> str:
    if not r["viavel"]:
        return ""
    rows = [
        [
            escape(i["nome"]),
            "Falta no mercado" if i["escasso"] else "O mercado vende",
            f"{i['mantidos']} de {i['nodes']}",
            br(i["dia_mantidos"]),
            br(i["dia_todos"]),
        ]
        for i in r["viavel"]["itens"]
    ]
    alone = [escape(i["nome"]) for i in r["viavel"]["itens"] if not i["mantidos"]]
    buy = (
        f"<p><strong>Nenhum node vale a pena para: {', '.join(alone)}.</strong> "
        "Compre no mercado ou plante nas cercas.</p>"
        if alone
        else ""
    )
    return (
        "<h2>Itens pedidos de todos os nodes</h2>"
        + _table(
            ["Item", "Mercado", "Nodes que valem", "Por dia com eles", "Por dia com todos"],
            rows,
            {2, 3, 4},
        )
        + buy
    )


def _stores(r: dict) -> str:
    kept = r["armazens"]
    if not kept:
        return ""
    many = kept["unicos"]
    split = ", ".join(f"{g['nome']}: {g['itens']}" for g in many["grupos"])
    text = (
        f"<h2>Itens e armazéns</h2><p><strong>Com este plano, você vai obter {many['total']} itens "
        f"únicos dos nodes</strong>, dos {many['existem']} que existem. {split}.</p>"
    )
    if kept["modo"] == "ignorar":
        return text + "<p>Você escolheu ignorar os armazéns: o espaço fica por sua conta.</p>"

    def item(i):
        day = f" ({br(i['dia'], 0 if i['dia'] >= 10 else 1)} por dia)" if i["dia"] else ""
        place = f", deveria ir para {escape(i['deveria'])}" if i["deveria"] else ""
        return escape(i["nome"]) + day + place

    rows = [
        [
            f"<strong>{escape(a['nome'])}</strong>",
            f"{a['usados']} de {a['espacos']}",
            br(a["cp"]),
            br(a["comprar"]),
            "; ".join(map(item, a["itens"])),
        ]
        for a in kept["armazens"]
    ]
    return text + _table(
        ["Armazém", "Espaços", "CP", "Comprar com pérolas", "O que chega"], rows, {1, 2, 3}
    )


_PAGE = Template("""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relatório: $title</title>
<style>
@font-face{font-family:"Marcellus SC";src:url(/app/fonts/MarcellusSC-Regular.ttf)}
@font-face{font-family:Jost;src:url(/app/fonts/Jost-Regular.ttf)}
@font-face{font-family:Jost;src:url(/app/fonts/Jost-Bold.ttf);font-weight:600}
:root{color-scheme:dark}
body{margin:0;background:#0c0b09;color:#ece3cf;font:16px/1.5 Jost,"Century Gothic",sans-serif}
main{max-width:980px;margin:0 auto;padding:40px 28px 64px}
h1,h2{font-family:"Marcellus SC",Georgia,serif;font-weight:400;color:#dcc07e;text-wrap:balance;margin:0}
h1{font-size:34px;line-height:1.2}h2{font-size:21px;margin:44px 0 12px}
p{max-width:70ch;margin:8px 0}header p{color:#a2967e}
dl{display:flex;flex-wrap:wrap;gap:12px 44px;margin:28px 0 0;padding:18px 0;border:solid #6e5a30;border-width:1px 0}
dt{color:#a2967e;font-size:15px}dd{margin:0;font-size:22px;color:#dcc07e;font-variant-numeric:tabular-nums}
.t{overflow-x:auto}table{width:100%;border-collapse:collapse}
th{text-align:left;font-weight:400;font-size:14px;color:#a2967e;padding:0 18px 8px 0;vertical-align:bottom}
td{padding:10px 18px 10px 0;border-top:1px solid #3a3226;vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td:last-child,th:last-child{padding-right:0}strong,b{font-weight:600}.ok{color:#8fb39a}.no{color:#e08a74}
@media print{:root{color-scheme:light}body{background:#fff;color:#111}h1,h2,dd{color:#5c4514}td{border-color:#ccc}
th,dt,header p{color:#555}.ok{color:#24613a}.no{color:#96331d}tr{break-inside:avoid}}
</style></head><body><main>
<header><h1>$title</h1><p>Relatório do império$made</p></header>
<dl>$facts</dl>
<h2>Metas</h2>$goals
$items
$stores
<h2>Nodes que ficaram de fora</h2>$cuts
</main></body></html>
""")


def _points(r: dict) -> tuple[str, str]:
    used = r["cp_usado"]
    if not used:  # from a version that did not count the warehouses
        return "CP para os nodes", br(r["cp"])
    parts = (("nodes", "nodes"), ("alojamentos", "alojamentos"), ("armazens", "armazéns"))
    split = ", ".join(f"{used[k]} em {text}" for k, text in parts)
    return "CP usado", f"{br(used['total'])} de {br(r['cp'])} ({split})"


def render(name: str, result: dict) -> str:
    r = describe(result)
    facts = [("Rende por dia", f"{br(r['prata'])} de prata"), ("Trabalhadores", str(r["nodes"]))]
    if r["cp"]:
        facts.append(_points(r))
    beds = sum(r["alojamentos"].values())
    text = f"{beds} {'vaga' if beds == 1 else 'vagas'}" if beds else "Nenhum"
    facts.append(("Alojamentos comprados", text))
    if r["viavel"]:
        facts.append(("Nodes cortados", str(sum(not c["forcado"] for c in r["viavel"]["cortados"]))))
    made = f", calculado em {time.strftime('%d/%m/%Y', time.localtime(r['feito']))}" if r["feito"] else ""
    return _PAGE.substitute(
        title=escape(name),
        made=made,
        facts="".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in facts),
        goals=_goals(r) + _focus(r),
        items=_items(r),
        stores=_stores(r),
        cuts=_cuts(r),
    )


def page(folder: Path) -> str:
    """The report of a journey, drawn from its saved result. ValueError when there is none."""
    from bdo_empire import warehouses

    result = warehouses.final(folder)
    if result is None:
        raise ValueError("esta jornada ainda não tem resultado")
    return render(folder.name, result)


def write(folder: Path) -> None:
    (folder / REPORT).write_text(page(folder), encoding="utf-8")
