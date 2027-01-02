"""Worth of nodes, fences, reports and guides. Run: python -m unittest discover tests"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import rustworkx as rx

from bdo_empire import (
    craft_goals,
    data_store,
    fences,
    guide_build,
    guide_page,
    journey_plan,
    profession,
    shopping,
    viability,
    wizard_data,
)


def star(costs: dict[str, tuple[int, float]]):
    """A town with one road to each node: {name: (CP, units a day of item 1)}."""
    G = rx.PyDiGraph()
    town = G.add_node({"need_exploration_point": 0})
    ids = {}
    for name, (cp, amount) in costs.items():
        node = {"waypoint_key": 100 + len(ids), "need_exploration_point": cp}
        n = G.add_node(node | {"yields": {town: {1: amount}}, "prizes": {town: 1e6}})
        G.add_edge(town, n, {"need_exploration_point": cp})
        G.add_edge(n, town, {"need_exploration_point": 0})
        ids[name] = n
    G.attrs = {"root_indices": [town], "terminals": list(ids.values())}
    return G, ids


class PlanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_far_node_is_cut_unless_the_player_wants_it(self):
        costs = {f"n{i}": (2, 90) for i in range(5)} | {"longe": (12, 8)}
        G, ids = star(costs)
        found = viability.assess(G, [1], {1}, 300)
        self.assertEqual([c["node"] for c in found["cortados"]], [105])
        self.assertEqual(G[ids["longe"]]["cut_items"], {1})
        G, ids = star(costs)
        viability.assess(G, [1], {1}, 300, keep={105})
        self.assertFalse(G[ids["longe"]].get("cut_items"))

    def test_fence_hours_and_filling(self):
        crops = json.loads(data_store.read_text("cultivos.json"))
        for c in crops["cultivos"]:
            for t in crops["cidades"]:
                self.assertIn(fences.hours(c["item"], t["temperatura"]), (20, 21, 22))
        need = {"por_dia": {"comum": 10.0}, "vale": fences.WHITE}
        for slots in (4, 7, 10):
            for seed in fences.SEEDS:
                used = sum(p["ocupa"] for p in fences._filling(1, slots, seed, need)["plantas"])
                self.assertLessEqual(used, slots)

    def test_fence_grades(self):
        # 10 white mushrooms a craft: high quality counts as 18 and special as 108
        mushroom = {"por_dia": {"comum": 100.0, "alta": 10.0, "especial": 10.0}, "vale": fences.MUSHROOM}
        self.assertEqual(fences._days(7303 + 10000, "especial", 20, mushroom), (2.0, "especial"))
        # the seed vendor's swap wins where grades aren't worth more: 1 special for 4 white
        white = {"por_dia": {"comum": 100.0}, "vale": fences.WHITE}
        self.assertEqual(fences._days(7301, "especial", 50, white), (2.0, "comum"))
        self.assertEqual(fences._days(7304, "especial", 50, white)[0], 0.0)
        # high quality isn't traded for common
        self.assertEqual(fences._days(7301, "alta", 50, white)[0], 0.0)

    def test_the_seed_is_explained(self):
        # one mushroom a craft, of either better grade: the bigger harvest wins, and says so
        mushroom = {"por_dia": {"comum": 60.0, "alta": 20.0, "especial": 20.0}, "vale": fences.MUSHROOM}
        best = fences._best_filling(5420, 10, "auto", mushroom)
        self.assertEqual(best["plantas"][0]["semente"], "alta")
        self.assertIn("sementes especiais fariam 40% menos", best["motivo"])
        self.assertIn("150 por espaço, contra 250", best["motivo"])
        # garlic swaps 1 special for 2 of high quality
        garlic = {"por_dia": {"comum": 60.0, "alta": 20.0, "especial": 20.0}, "vale": fences.SPICE}
        self.assertEqual(fences._best_filling(7302, 10, "auto", garlic)["plantas"][0]["semente"], "magica")
        self.assertNotIn("motivo", fences._best_filling(7302, 10, "alta", garlic))

    def test_nothing_an_npc_sells_goes_in_a_fence(self):
        item = next(iter(fences._crops()))
        need = {"itens": {item: 5.0}, "membros": (item,), "vale": fences.WHITE, "por_dia": {"comum": 5.0}}
        for sold in (True, False):
            npc = {str(item): {"npc": sold, "price": 90}}
            with (
                mock.patch.object(fences, "_needs", return_value=([need], set())),
                mock.patch.object(fences, "_stock", return_value={}),
                mock.patch("bdo_empire.shopping.npc_prices", return_value=npc),
                mock.patch.object(journey_plan, "name", side_effect=str),  # no network in tests
            ):
                plan = fences.plan({"cercas": {"abundancia": 1}, "receitas": {str(item): 5}})
            self.assertEqual(bool(plan["npc"]), sold)
            self.assertEqual(len(plan["cultivos"]), 0 if sold else 1)

    def test_fences_are_checked(self):
        with self.assertRaises(ValueError):
            fences.clean({"cercas": {"abundancia": 8, "dura": 9}})
        self.assertEqual(fences.clean({"cercas": {"finto": 5}})["cercas"]["finto"], 1)
        # Resistente is the same paid fence, so both share the limit of 8
        owned = fences.clean({"cercas": {"resistente": 8, "clow": 2}})["cercas"]
        self.assertEqual((owned["resistente"], owned["clow"]), (8, 2))
        with self.assertRaises(ValueError):
            fences.clean({"cercas": {"abundancia": 4, "resistente": 5}})
        fences.save({"cercas": {"abundancia": 2, "dura": 1}})
        self.assertEqual(fences.cost(), {"cercas": 3, "aluguel": 10, "trabalhadores": 3, "cp": 13})

    def test_fences_for_contribution(self):
        data = {"objetivo": "contribuicao", "cercas": {"resistente": 8, "clow": 1, "pequena": 1}}
        with (
            mock.patch.object(journey_plan, "name", side_effect=str),  # no network in tests
            mock.patch.object(fences, "_magical", return_value={}),
            mock.patch.object(fences.character, "load", return_value={"cp": 310}),
        ):
            plan = fences.plan(data)
        gain = plan["contribuicao"]
        self.assertEqual((len(plan["cercas"]), gain["sementes"], gain["pequenas"]), (9, 18, 1))
        self.assertEqual(gain["exp"], 18 * fences.LEAVES / 20 * 900)
        self.assertEqual((gain["exp_ponto"], gain["horas"]), (8_100, 20))

    def test_both_aims_share_the_fences(self):
        item = next(iter(fences._crops()))
        need = {"itens": {item: 5.0}, "membros": (item,), "vale": fences.WHITE, "por_dia": {"comum": 5.0}}
        with (
            mock.patch.object(fences, "_needs", return_value=([need], set())),
            mock.patch.object(fences, "_stock", return_value={}),
            mock.patch.object(fences, "_magical", return_value={}),
            mock.patch("bdo_empire.shopping.npc_prices", return_value={str(item): {"npc": False, "price": 0}}),
            mock.patch.object(journey_plan, "name", side_effect=str),
        ):
            plan = fences.plan({"objetivo": "ambos", "cercas": {"dura": 3}, "receitas": {str(item): 5}})
        self.assertEqual([bool(f.get("contribuicao")) for f in plan["cercas"]], [False, True, True])

    def test_a_focus_favours_the_whole_profession(self):
        for focus in ("culinaria", "alquimia"):
            weight = profession.weights(focus)
            self.assertGreater(len(weight), 20)
            self.assertEqual(max(weight.values()), 1.0)
        mixed = profession.weights("misto")
        self.assertEqual(set(mixed), set(profession.weights("culinaria")) | set(profession.weights("alquimia")))
        self.assertEqual(profession.weights("prata"), {})
        self.assertEqual(profession.weights(None), {})
        # a focus asks for no item: only the backpack does
        plan = journey_plan.clean({"foco": "alquimia"})
        self.assertEqual((plan["foco"], journey_plan.goal_shares(plan)), ("alquimia", {}))

    def test_what_an_npc_sells_needs_no_node(self):
        strawberry, paprika, pumpkin, mushroom, herb = 7304, 7312, 7306, 5407, 5401
        self.assertTrue(all(shopping.seller_of(i) and i in shopping.sold() for _, some in shopping.SELLERS.items() for i in some))
        # any vegetable does for a dish that asks for pumpkin, but not for a crate of it
        self.assertEqual(shopping.from_npc(pumpkin, "Cooking"), paprika)
        self.assertIsNone(shopping.from_npc(pumpkin, "Grinding"))
        for focus in ("culinaria", "alquimia"):
            for item in (strawberry, paprika, pumpkin, mushroom, herb):
                self.assertNotIn(item, profession.weights(focus))
        self.assertIn(strawberry, profession.bought("culinaria"))
        # warehouses still know that strawberries are for cooking
        self.assertTrue(profession.belongs("culinaria", strawberry))
        mats, npc = journey_plan.needs_of(9601)
        self.assertNotIn(paprika, mats)
        self.assertIn(paprika, npc)
        self.assertEqual(journey_plan.needs_of(strawberry), ([strawberry], []))  # asked by name

    def test_a_crate_takes_only_its_own_materials(self):
        names = journey_plan._workerman()["loc"]["en"]["recipe"]
        key = next(k for k, v in names.items() if v == "Balenos Timber Crate")
        parts = journey_plan.crate_parts(key)
        self.assertEqual({m["item"]: m["quantos"] for m in parts["nodes"]}, {4601: 40.0, 4602: 40.0})
        self.assertEqual([m["item"] for m in parts["comprar"]], [journey_plan.BLACK_STONE_POWDER])
        self.assertEqual([p["como"] for p in parts["passos"]], ["Corte"] * 4)
        self.assertEqual(parts["oficina"], "Oficina de Madeira")
        # a journey saved with the materials of a Black Stone gets the right ones
        plan = journey_plan.clean({"crates": {key: 0.5}, "crate_materials": {key: [4601, 5401, 5960]}})
        self.assertEqual(set(journey_plan.goal_shares(plan)), {"4601", "4602"})

    def test_favoured_nodes_get_their_silver_back(self):
        values = {105: {5: {"value": 100.0, "yields": {"7": 10.0, "8": 1.0}}}}
        profession.favour(values, {"7": 3, "8": 50}, {7: 1.0})
        self.assertEqual(values[105][5]["value"], 100.0 + profession.EXTRA * 30)
        G = rx.PyDiGraph()
        t = G.add_node({"waypoint_key": 105})
        town = G.add_node({"waypoint_key": 1, "region_key": 5})
        G[t]["prizes"] = {town: int(values[105][5]["value"])}
        G.attrs = {"terminals": [t]}
        profession.restore(G, values)
        self.assertEqual((G[t]["prizes"][town], values[105][5]["value"]), (100, 100.0))
        self.assertNotIn("silver", values[105][5])

    def test_a_new_installation_needs_no_site(self):
        with mock.patch.object(data_store, "is_file", return_value=False):
            with mock.patch.object(data_store, "request_content", side_effect=AssertionError):
                recipes = craft_goals.load_recipes()["recipes"]
                self.assertEqual(wizard_data.load_catalog()["9601"]["name"] != "", True)
                self.assertTrue(shopping.npc_prices([7304])["7304"]["npc"])
        self.assertTrue(all(isinstance(k, int) for k in recipes))

    def test_the_new_gukbaps(self):
        recipes, drops = craft_goals.load_recipes()["recipes"], craft_goals.node_items()
        special = {821492: 10, 821493: 10, 821494: 10}  # Porto Norte, Yukjo and Unjong
        made = craft_goals.expand_targets(special, recipes, drops, seller=shopping.from_npc)
        # a bowl takes one cooked rice, and that takes five of common rice
        self.assertEqual(made["items"], {"820120": 200.0, "820117": 150.0, "820123": 100.0})
        self.assertEqual((made["npc"]["821498"], made["npc"]["821499"]), (60.0, 60.0))
        # soy sauce, 30 and 50 for the buckwheat jelly, 20 a batch; the 20 pastes come with it
        self.assertEqual(made["npc"]["9079"], 80 / 20 * 20 / 10 * 100)
        self.assertEqual(made["buy"], {"7905": 50.0})
        game = wizard_data.load_everything()
        for i in (*range(821483, 821486), *range(821489, 821495)):
            self.assertIn(i, game["categories"]["culinaria"])
            self.assertIn("conhecimento", journey_plan.materials([i], [])[str(i)]["saber"])

    def test_the_new_gukbaps_have_icons_without_the_internet(self):
        with mock.patch.object(wizard_data, "fetch_bytes", side_effect=OSError):
            for item in (*range(821483, 821486), *range(821489, 821495), 821498, 821499):
                icon = wizard_data.icon_path(item, {})
                self.assertIsNotNone(icon, item)
                self.assertEqual(icon.read_bytes()[:4], b"RIFF")

    def test_the_gukbaps_shopping_list(self):
        recipes = craft_goals.load_recipes()["recipes"]
        with mock.patch("bdo_empire.empire_run._arsha", return_value={"7905": (46600, 0)}):
            found = shopping.build_shopping({821494: 1}, recipes)
        lines = {line["item"]: line for line in found["buy"]}
        self.assertEqual((lines[821498]["unit"], lines[821499]["unit"]), (2_500_000, 1_000_000))
        self.assertIn("Ah Ryeong", lines[821498]["quem"])

    def test_what_the_site_lists_later_wins(self):
        listed = {"recipes": {821489: ["site"]}, "names": {}}
        merged = craft_goals._with_extras(listed)["recipes"]
        self.assertEqual(merged[821489], ["site"])
        self.assertIn(821490, merged)

    def test_an_update_brings_the_new_items(self):
        bundled, kept = self.dir / "app/bdo_empire/data", self.dir / "bdo-empire-data"
        bundled.mkdir(parents=True)
        kept.mkdir()
        for name in ("codex.json.gz", "plantzone_drops.json"):
            (bundled / name).write_text("new")
            (kept / name).write_text("old")
        with (
            mock.patch.object(data_store.sys, "executable", str(self.dir / "app.exe")),
            mock.patch.object(data_store.sys, "_MEIPASS", str(self.dir / "app"), create=True),
        ):
            data_store._portable_data_path.__wrapped__()
        self.assertEqual((kept / "codex.json.gz").read_text(), "new")
        # downloaded by the program itself, maybe newer than the bundled one
        self.assertEqual((kept / "plantzone_drops.json").read_text(), "old")

    def test_a_blocked_page_is_not_an_answer(self):
        page = "<script>function get_jhash(b)</script>"
        with (
            mock.patch.object(data_store, "request_content", return_value=page),
            mock.patch.object(data_store, "write_json"),
        ):
            self.assertTrue(shopping.npc_prices([99999999])["99999999"]["unknown"])

    def test_plan_survives_bad_files(self):
        for bad in ({}, {"viavel": {"fator": 99}}, {"etapa": "Nada"}):
            plan = journey_plan.clean(bad)
            self.assertIn(plan["viavel"]["fator"], viability.FACTORS)
            self.assertEqual(plan["etapa"], "Mochila")

        with self.assertRaises(ValueError):
            journey_plan.clean({"backpack": {"x": 1}})

    def test_guide_data_cannot_add_code(self):
        self.assertNotIn("</script><b>", guide_build.render({"x": "</script><b>"}))
        self.assertTrue(callable(guide_page.render))


if __name__ == "__main__":
    unittest.main()
