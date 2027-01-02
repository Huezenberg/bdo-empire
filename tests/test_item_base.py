"""The base of items: getting, comparing, choosing and undoing. Run: python -m unittest discover tests"""

import copy
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib import error

from bdo_empire import craft_goals, item_base, journey_plan, progress, shopping, updates, wizard_data

spec = importlib.util.spec_from_file_location(
    "coletar_base", Path(__file__).resolve().parent.parent / "scripts/coletar_base.py"
)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)

NEW = "990001"
ICON = "/items/new_icon/03_etc/07_productmaterial/00990001.webp"
CHEF = "9601"  # Balenos Meal
GONE = "9609"


_WHOLE = item_base._shipped()


def small() -> tuple[dict, str]:
    """What the program brings, without the equipment and outfits that no test looks at."""
    base, when = _WHOLE
    used = base["receitas"].keys() | {str(i) for o in base["receitas"].values() for r in o for i, _, _ in r["in"]}
    return base | {"itens": {i: e for i, e in base["itens"].items() if i in used}}, when


_SMALL = small()


class BaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.icons = self.home / "dados"
        self.answers = {}
        self.asked = []
        for patch in (
            mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": str(self.home / "progresso")}),
            mock.patch.object(updates, "_open", self.answer),
            mock.patch.object(wizard_data, "fetch_bytes", self.no_site),
            mock.patch.object(item_base, "_shipped", lambda: _SMALL),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        item_base._forget()
        self.addCleanup(item_base._forget)
        shipped, _ = item_base._shipped()
        self.base = {"formato": 1, "gerada": "2027-02-01T00:00:00+00:00", **{p: dict(shipped[p]) for p in item_base.PARTS}}
        self.base["itens"][NEW] = {"name": "Gukbap de Teste", "icon": ICON, "grade": 3}
        self.base["receitas"][NEW] = [{"id": "recipe-1", "kind": "Cooking", "out": 1.0, "in": [[7005, 5.0, False], [9001, 2.0, False]]}]
        self.base["nomes"][NEW] = "Test Gukbap"
        self.base["itens"][CHEF] = self.base["itens"][CHEF] | {"name": "Refeição Renomeada"}

    def no_site(self, url, timeout=0):
        raise error.URLError("sem internet")

    def answer(self, url, _timeout):
        self.asked.append(url)
        found = self.answers.get(url) or error.HTTPError(url, 404, "Not Found", None, None)
        if isinstance(found, Exception):
            raise found
        return io.BytesIO(found)

    def publish(self, content=None, **manifest):
        content = item_base.pack(self.base) if content is None else content
        digest = hashlib.sha256(content).hexdigest()
        name = f"base-{digest[:12]}.json.gz"
        told = {"arquivo": name, "sha256": digest, "conferida": "2027-02-02T09:17:00+00:00"} | manifest
        self.answers = {item_base.MANIFEST: json.dumps(told).encode(), item_base.ADDRESS + name: content}

    def names(self, kind, **more) -> list[str]:
        return [i["nome"] for i in item_base.listing({"tipo": kind, **more})["itens"]]

    def later(self, **time):
        patch = mock.patch.object(item_base, "_now", lambda: datetime.now(UTC) + timedelta(**time))
        patch.start()
        self.addCleanup(patch.stop)

    # ---------- what comes with the program ----------
    def test_everything_shipped_is_usable(self):
        for part, entries in _WHOLE[0].items():
            self.assertEqual([i for i, e in entries.items() if not item_base.good(part, i, e)], [], part)

    def test_the_calculator_gets_the_same_recipes(self):
        text = item_base.calculator().decode()
        shown = json.loads(text[text.index("{") : text.rindex("}") + 1])
        file = item_base._calculator_file().read_text(encoding="utf-8")
        shipped = json.loads(file[file.index("{") : file.rindex("}") + 1])
        self.assertEqual(shown["itens"], shipped["itens"])
        self.assertEqual({r["id"]: r for r in shown["receitas"]}, {r["id"]: r for r in shipped["receitas"]})

    # ---------- automatic ----------
    def test_automatic_takes_what_is_new_everywhere(self):
        self.assertEqual(journey_plan.search("gukbap de teste"), [])
        self.publish()
        state = item_base.search({"quieto": True})
        self.assertEqual(state["contagem"]["novo"]["todos"] + state["contagem"]["mudou"]["todos"], 0)
        self.assertEqual(state["ultima"]["itens"], 2)
        self.assertEqual([c["item"] for c in journey_plan.search("gukbap de teste")], [int(NEW)])
        self.assertEqual(journey_plan.name(CHEF), "Refeição Renomeada")
        self.assertIn(int(NEW), craft_goals.load_recipes()["recipes"])
        self.assertTrue(journey_plan.materials_of(int(NEW)))

    def test_quiet_search_asks_once_a_day(self):
        self.publish()
        item_base.search({"quieto": True})
        self.asked.clear()
        item_base.search({"quieto": True})
        self.assertEqual(self.asked, [])
        self.later(hours=21)
        item_base.search({"quieto": True})
        self.assertEqual(self.asked, [item_base.MANIFEST])  # the base did not change: not downloaded again

    def test_off_never_asks_by_itself(self):
        item_base.set_mode({"modo": "desligado"})
        self.publish()
        item_base.search({"quieto": True})
        self.assertEqual(self.asked, [])
        self.assertEqual(item_base.search({})["contagem"]["novo"]["todos"], 1)

    def test_survives_a_restart(self):
        self.publish()
        item_base.search({})
        item_base._forget()
        self.assertEqual(journey_plan.name(NEW), "Gukbap de Teste")

    # ---------- choosing ----------
    def test_only_what_was_chosen_comes_in(self):
        item_base.set_mode({"modo": "perguntar"})
        self.publish()
        self.assertEqual(item_base.search({})["ultima"]["itens"], 0)
        self.assertEqual(self.names("novo"), ["Gukbap de Teste"])
        changed = item_base.listing({"tipo": "mudou"})["itens"][0]
        self.assertEqual([m["o_que"] for m in changed["mudou"]], ["Nome"])
        item_base.update({"itens": [int(NEW)]})
        self.assertEqual(self.names("novo"), [])
        self.assertNotEqual(journey_plan.name(CHEF), "Refeição Renomeada")

    def test_what_is_kept_stays_in_every_mode(self):
        item_base.set_mode({"modo": "perguntar"})
        self.publish()
        item_base.search({})
        item_base.keep({"itens": [int(CHEF)], "manter": True})
        item_base.set_mode({"modo": "automatico"})
        item_base.search({})
        item_base.update({"tudo": True})
        self.assertEqual(journey_plan.name(NEW), "Gukbap de Teste")
        self.assertNotEqual(journey_plan.name(CHEF), "Refeição Renomeada")
        self.assertEqual(self.names("mantidos"), ["Refeição Renomeada"])
        item_base.keep({"itens": [int(CHEF)], "manter": False})
        item_base.search({})
        self.assertEqual(journey_plan.name(CHEF), "Refeição Renomeada")

    def test_nothing_is_removed_by_itself(self):
        name = self.base["itens"][GONE]["name"]
        for part in item_base.PARTS:
            self.base[part].pop(GONE, None)
        self.publish()
        self.assertEqual(item_base.search({})["contagem"]["so_aqui"]["todos"], 1)
        self.assertEqual(journey_plan.name(GONE), name)
        item_base.remove({"itens": [int(GONE)]})
        self.assertNotIn(name, [c["nome"] for c in journey_plan.search(name)])
        item_base.undo()
        self.assertEqual(journey_plan.name(GONE), name)
        self.assertEqual(self.names("so_aqui"), [name])

    def test_undo_is_not_undone_by_the_next_search(self):
        before = journey_plan.name(CHEF)
        self.publish()
        item_base.search({})
        state = item_base.undo()
        self.assertFalse(state["desfazer"])
        self.assertEqual(state["contagem"]["mantidos"], 2)
        item_base.search({})
        self.assertEqual(journey_plan.name(CHEF), before)
        with self.assertRaises(ValueError):
            item_base.undo()

    def test_a_list_has_pages_and_a_search(self):
        for i in range(150):
            self.base["itens"][str(991000 + i)] = {"name": f"Coisa {i:03}", "icon": "", "grade": 0}
        item_base.set_mode({"modo": "perguntar"})
        self.publish()
        item_base.search({})
        seen = [n for start in (0, 60, 120) for n in self.names("novo", desde=start)]
        self.assertEqual(len(set(seen)), 151)
        self.assertEqual(self.names("novo", texto="coisa 14"), [f"Coisa {i}" for i in range(140, 150)])
        self.assertEqual(self.names("novo", usados=True), ["Gukbap de Teste"])

    # ---------- icons ----------
    def test_icons_come_when_the_site_has_them(self):
        calls = []

        def site(url, timeout=0):
            calls.append(url)
            return pictures.get(url, b"<html>")

        pictures = {}
        self.publish()
        item_base.search({})
        with mock.patch.object(wizard_data.ds, "path", lambda: self.icons), mock.patch.object(wizard_data, "fetch_bytes", site):
            self.icons.mkdir()
            catalog = {NEW: {"icon": ICON}}
            self.assertIsNone(wizard_data.icon_path(NEW, catalog))
            self.assertIsNone(wizard_data.icon_path(NEW, catalog))
            self.assertEqual(len(calls), 1)  # not at every screen
            pictures[wizard_data.CODEX + ICON] = b"RIFFfigura"
            with mock.patch.object(wizard_data.time, "monotonic", lambda: 1e12):
                self.assertTrue(wizard_data.icon_path(NEW, catalog).is_file())
            wizard_data.forget_icon(NEW)
            self.assertFalse((self.icons / "icons" / f"{NEW}.webp").exists())

    # ---------- what goes wrong ----------
    def refused(self, text):
        before = item_base.in_use()
        with self.assertRaisesRegex(ValueError, text):
            item_base.search({})
        self.assertEqual(item_base.in_use(), before)
        self.assertEqual(item_base.status()["procurado"], "")  # tries again the next time

    def test_no_internet_and_no_publication(self):
        self.refused("ainda não foi publicada")
        self.answers[item_base.MANIFEST] = error.URLError(TimeoutError())
        self.refused("demorou demais")

    def test_refuses_what_is_not_the_base(self):
        self.answers[item_base.MANIFEST] = b"<html>entre com a sua senha</html>"
        self.refused("pede login")
        self.publish(arquivo="../../latest/outro.exe")
        self.refused("não veio do GitHub")
        self.publish(sha256="0" * 64)
        self.refused("diferente da publicada")
        self.publish(content=b"isto nao e gzip")
        self.refused("não abre")
        self.publish(content=item_base.pack(self.base)[:5000])
        self.refused("não abre")
        with mock.patch.object(item_base, "MAX_OPEN", 1000):
            self.publish()
            self.refused("não abre")

    def test_refuses_a_base_with_broken_entries(self):
        right = self.base
        for part, entry in (
            ("itens", {"name": "x", "grade": 1}),
            ("itens", {"name": "x", "grade": 1, "icon": "@outro.site/a.webp"}),
            ("itens", {"name": "x", "grade": 1, "icon": "/items/../../a.webp"}),
            ("receitas", []),
            ("receitas", [{"id": "r", "kind": "Cooking", "out": 0, "in": [[1, 1, False]]}]),
            ("receitas", [{"id": "r", "kind": "Cooking", "out": 1, "in": [[1, None, False]]}]),
            ("npc", {"npc": True, "price": "caro"}),
            ("pesos", {"nome": "x", "peso": float("nan"), "grade": 0}),
            ("ciclos", [{"id": 1, "nome": "x"}]),
        ):
            self.base = copy.copy(right) | {part: right[part] | {NEW: entry}}
            self.publish()
            self.refused("itens incompletos")
        self.base = right | {"formato": 2}
        self.publish()
        self.refused("atualize o programa")

    def test_damaged_files_here_do_not_stop_the_program(self):
        self.publish()
        item_base.search({})
        for name in ("mudancas", "publicada"):
            (progress.folder() / "base" / f"{name}.json.gz").write_bytes(b"\x1f\x8bestragado")
        item_base._forget()
        self.assertEqual(journey_plan.name(NEW), f"Item {NEW}")
        item_base.status()
        item_base.search({})
        self.assertEqual(journey_plan.name(NEW), "Gukbap de Teste")

    def test_a_newer_program_wins_over_an_older_base(self):
        self.publish()
        item_base.search({})
        shipped, _ = item_base._shipped()
        newer = shipped | {"itens": shipped["itens"] | {CHEF: shipped["itens"][CHEF] | {"name": "Nome do programa novo"}}}
        with mock.patch.object(item_base, "_shipped", lambda: (newer, "2027-03-01T00:00:00+00:00")):
            item_base._forget()
            self.assertEqual(journey_plan.name(CHEF), "Nome do programa novo")
            self.assertEqual(journey_plan.name(NEW), "Gukbap de Teste")
            self.assertEqual(item_base.search({})["contagem"]["mudou"]["todos"], 0)

    def test_asks_that_make_no_sense(self):
        for call, data in (
            (item_base.update, {}),
            (item_base.update, {"itens": []}),
            (item_base.keep, {"itens": "9601"}),
            (item_base.listing, {"tipo": "outra"}),
            (item_base.listing, {"desde": "x"}),
            (item_base.set_mode, {"modo": "x"}),
        ):
            with self.assertRaises(ValueError):
                call(data)
        self.publish()
        item_base.search({})
        item_base.remove({"itens": [int(CHEF)]})  # it is in both: not removed
        self.assertEqual(journey_plan.name(CHEF), "Refeição Renomeada")


def slot(item, qty="1"):
    return f'<div class="iconset_wrapper_medium"><a data-id="item--{item}"></a><div class="quantity_small nowrap">{qty}</div></div>'


class CollectorTest(unittest.TestCase):
    """scripts/coletar_base.py, with the pages of the site written here."""

    def setUp(self):
        shipped, when = _SMALL
        self.last = {"formato": 1, "gerada": when, **shipped}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def site(self, url):
        def row(names, key, level="Mestre. 1"):
            return [1, "", f"<b>{names}</b>", "Cooking", {"display": level, "sort_value": 51}, "0", slot(7005, "5") + slot(990002, "2"), "", slot(key, "1~4")]

        if "a=items" in url:
            icon = f'<img src="{ICON}">'
            rows = [[int(NEW), icon, '<b class="item_grade_3">x</b><b>Gukbap de Teste</b>'], [990002, icon, "<b>Caldo d&#39;Ossos</b>"]]
            return json.dumps({"aaData": rows})
        if "type=culinary" in url:
            return json.dumps({"aaData": [row("Gukbap de Teste", NEW)]})
        if "query.php" in url:
            return json.dumps({"aaData": []})
        if "tip.php" in url:
            weight = "25.60" if "item--16001" in url else "76.80"
            return f'<div class="item_grade_2" id="item_name"><b>Nome</b></div>Peso: {weight} LT'
        return "Sold by NPC Buy price: 2,500,000"

    def collected(self) -> dict:
        with mock.patch.object(collector, "read", self.site):
            return collector.collect(self.last)

    def test_reads_a_new_dish(self):
        base = self.collected()
        self.assertEqual(base["itens"]["990002"], {"name": "Caldo d'Ossos", "icon": ICON, "grade": 0})
        self.assertEqual(base["receitas"][NEW][0]["in"], [[7005, 5.0, False], [990002, 2.0, False]])
        self.assertEqual(base["npc"]["990002"], {"npc": True, "price": 2500000.0})
        self.assertEqual(base["pesos"]["990002"], {"nome": "Nome", "peso": 0.3, "grade": 2})
        self.assertEqual(base["ciclos"][NEW][0]["produtos"], [{"id": int(NEW), "min": 1, "max": 4}])
        for part in item_base.PARTS:
            self.assertEqual([i for i, e in base[part].items() if not item_base.good(part, i, e)], [], part)

    def test_half_a_list_is_not_published(self):
        found = collector.problems(self.collected(), self.last)
        self.assertTrue(any(p.startswith("itens: sumiram") for p in found), found)

    def test_a_site_that_changed_is_not_published(self):
        whole = {p: dict(self.last[p]) for p in item_base.PARTS}
        self.assertEqual(collector.problems(whole, self.last), [])
        other = whole | {"itens": {i: e | {"icon": ""} for i, e in whole["itens"].items()}}
        self.assertTrue(collector.problems(other, self.last))
        self.assertEqual(collector.problems(other, self.last, force=True), [])
        odd = collector.without_odd_ones(whole | {"itens": whole["itens"] | {CHEF: {}, NEW: {}}}, self.last)
        self.assertEqual(odd, whole)
        broken = whole | {"itens": whole["itens"] | {NEW: {"name": None, "icon": "", "grade": 0}}}
        self.assertTrue(collector.problems(broken, self.last, force=True))
        none = whole | {"receitas": {i: r for i, r in whole["receitas"].items() if i != CHEF}}
        self.assertTrue(collector.problems(none, self.last))

    def test_what_it_publishes_is_what_the_program_accepts(self):
        now = datetime.now(UTC)
        base = {p: dict(self.last[p]) for p in item_base.PARTS}
        base["itens"][NEW] = {"name": "Novo", "icon": ICON, "grade": 1}
        self.assertTrue(collector.publish(self.folder, base, self.last, now))
        again = collector.previous(self.folder)
        self.assertEqual(again["itens"][NEW]["name"], "Novo")
        self.assertFalse(collector.publish(self.folder, base, again, now + timedelta(days=1)))
        told = json.loads((self.folder / "base.json").read_text())
        self.assertEqual(told["gerada"], now.isoformat())
        answers = {item_base.MANIFEST: self.folder / "base.json", item_base.ADDRESS + told["arquivo"]: self.folder / told["arquivo"]}
        with (
            mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": str(self.folder / "p")}),
            mock.patch.object(updates, "_open", lambda url, _t: io.BytesIO(answers[url].read_bytes())),
        ):
            item_base._forget()
            self.addCleanup(item_base._forget)
            item_base.search({})
            self.assertEqual(journey_plan.name(NEW), "Novo")


class ShoppingTest(unittest.TestCase):
    def test_prices_follow_the_base(self):
        self.assertIn(821498, shopping.sold())


if __name__ == "__main__":
    unittest.main()
