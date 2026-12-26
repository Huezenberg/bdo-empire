"""Which warehouse keeps what, after the empire is made. Run: python -m unittest discover tests"""

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from bdo_empire import journey_plan, progress, storage, warehouses

YUKJO, VELIA, HEIDEL = 1420, 5, 32


def result(many=60, spare=0) -> dict:
    """An empire of real nodes that all work for Velia, with exactly the points it needs."""
    places, brings = warehouses._places(), warehouses._brings()
    links = warehouses._links()
    cost = {k: v["need_exploration_point"] for k, v in places.items()}
    nodes = [n for n in sorted(brings) if brings[n] and n in places and links[n]]
    town, near, workers = warehouses.receivers()[VELIA], set(), []
    for node in nodes:
        try:
            near.update(storage.path(node, town, links, cost))
        except KeyError:  # nothing leads there
            continue
        workers.append(node)
        if len(workers) == many:
            break
    out = {
        "workerman": {
            "activateAncado": False,
            "lodgingP2W": {str(VELIA): many},
            "plannedNodes": sorted(near),
            "storageVP": True,
            "userWorkers": [
                {"tnk": town, "job": {"kind": "plantzone", "pzk": n, "storage": town}}
                for n in workers
            ],
        },
        "trabalhadores": {
            str(n): {"prata": 1e6 + n, "peso": 1e6 + n, "itens": dict.fromkeys(brings[n], 10.0)}
            for n in workers
        },
        "servidor": "sa",
        "value": sum(1e6 + n for n in workers),
        "nodes": len(workers),
        "goals": [],
        "gap": 0.0,
        "feito": 1.0,
        "cp": 10_000,
    }
    plan = warehouses.Plan(warehouses.Empire(out), warehouses.clean({"modo": "ignorar"}))
    out["cp"] = plan.total + spare
    return out


def choice(**more) -> dict:
    return warehouses.clean({"modo": "manual", **more})


def all_in(town) -> dict:
    return dict.fromkeys(warehouses.GROUPS, str(town))


class WarehousesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = result()
        cls.empire = warehouses.Empire(cls.result)

    def plan(self, **more):
        return warehouses.Plan(self.empire, choice(**more))

    def test_every_delivery_fits(self):
        for more in ({}, {"gratis": True}, {"perolas": 20}, {"ocupados": {str(YUKJO): 10}}):
            plan = self.plan(grupos=all_in(YUKJO), **more)
            kept = {t: set() for t in plan.to}
            for w, town in zip(plan.workers, plan.to, strict=True):
                kept[town] |= w["items"]
            for town, kinds in kept.items():
                room = 32 + plan.bought.get(town, 0) + plan.state.rented(town, len(kinds))
                self.assertLessEqual(len(kinds) + 1 + plan.taken.get(town, 0), room, town)
            if "gratis" in more:
                self.assertEqual(plan.storage_cp, 0)
            self.assertLessEqual(sum(plan.bought.values()), more.get("perolas", 0))

    def test_pearls_bring_everything_together(self):
        plan = self.plan(grupos=all_in(YUKJO), perolas=192)
        self.assertEqual((set(plan.to), plan.storage_cp), ({YUKJO}, 0))
        kinds = len(plan.state.held[YUKJO])
        self.assertEqual(plan.bought, {YUKJO: kinds + 1 - 32})

    def test_never_more_than_192(self):
        plan = self.plan(grupos=all_in(YUKJO), perolas=2000, ocupados={str(YUKJO): 180})
        kinds = len(plan.state.held[YUKJO])
        self.assertLessEqual(kinds + 1 + 180 if kinds else 0, 192)

    def test_the_second_town_takes_the_rest(self):
        plan = self.plan(grupos=all_in(YUKJO), gratis=True, reserva=str(HEIDEL))
        some = Counter(plan.to)
        self.assertTrue(some[YUKJO] and some[HEIDEL])

    def test_worker_before_item_before_group(self):
        worker = self.empire.workers[0]
        item, node = next(iter(worker["items"])), str(worker["node"])
        pinned = self.plan(grupos=all_in(VELIA), itens={item: str(HEIDEL)}, perolas=500)
        self.assertEqual(pinned.to[0], HEIDEL)
        own = self.plan(
            grupos=all_in(VELIA), itens={item: str(HEIDEL)}, nodes={node: str(YUKJO)}, perolas=500
        )
        self.assertEqual(own.to[0], YUKJO)

    def test_ancado_only_while_its_road_is_paid(self):
        ancado = warehouses.ancado()
        listed = {c["id"] for r in warehouses.towns() for c in r["cidades"]}
        self.assertIn(str(ancado), listed)  # Meu personagem always asks about it
        self.assertNotIn(ancado, self.plan(grupos=all_in(ancado), perolas=100).to)
        road = {**self.result, "workerman": {**self.result["workerman"], "activateAncado": True}}
        empire = warehouses.Empire(road)
        plan = warehouses.Plan(empire, choice(grupos=all_in(ancado)), {str(ancado): 192})
        self.assertIn(ancado, plan.to)
        self.assertEqual(plan.slot_cp[ancado], 0)
        # nobody lives there, so nothing goes there on its own
        self.assertNotIn(ancado, warehouses.Plan(empire, choice(grupos=all_in(""))).to)

    def test_group_order(self):
        both = next(i for i in warehouses.WORKSHOP if len(warehouses.groups_of(i)) > 1)
        first, second = warehouses.groups_of(both)[:2]
        towns = {first: str(YUKJO), second: str(HEIDEL)}
        for order, town in (([first, second], YUKJO), ([second, first], HEIDEL)):
            got = warehouses._wanted_town(str(both), choice(grupos=towns, ordem=order))
            self.assertEqual(got, str(town))

    def test_trim_frees_only_what_is_missing(self):
        plan = self.plan(grupos=all_in(YUKJO))
        self.assertGreater(plan.over, 0)
        gone = warehouses.trim(plan)
        after = warehouses.Plan(self.empire, plan.choice, gone=gone)
        self.assertEqual(after.over, 0)
        self.assertLessEqual(len(gone), 3)
        self.assertTrue(after.nodes < plan.nodes)

    def test_trim_keeps_the_goals(self):
        plan = self.plan(grupos=all_in(YUKJO))
        lost = next(w for w in plan.workers if w["node"] in warehouses.trim(plan))
        item = max(lost["items"], key=lambda i: -sum(i in w["items"] for w in plan.workers))
        got = sum(w["day"].get(item, 0) for w in plan.workers)
        goal = {"item": int(item), "target": got, "got": got}
        empire = warehouses.Empire({**self.result, "goals": [goal]})
        gone = warehouses.trim(warehouses.Plan(empire, plan.choice))
        self.assertFalse([w for w in empire.workers if w["node"] in gone and item in w["items"]])

    def test_bad_choices_are_dropped(self):
        got = warehouses.clean(
            {"modo": "x", "grupos": {"resto": "999999"}, "itens": {"a": "5"}, "perolas": "9",
             "ocupados": {"5": 500, "32": -1}, "ajuste": {"fora": 3}}
        )  # fmt: skip
        self.assertEqual(
            (got["modo"], got["grupos"]["resto"], got["itens"], got["perolas"], got["ajuste"]),
            (None, "", {}, 0, None),
        )
        self.assertEqual(got["ocupados"], {"5": 192})
        self.assertEqual(warehouses.clean(None)["grupos"]["oficina"], warehouses.SEOUL)


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(journey_plan, "name", lambda i: f"Item {i}"))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "J"
        self.folder.mkdir()
        self.result = result()
        progress.save(progress.RESULT, self.result, home=self.folder)

    def final(self):
        return warehouses.final(self.folder)

    def delivers(self, result):
        return [w["job"] for w in result["workerman"]["userWorkers"]]

    def test_workerman_forgets_the_empire_it_had_open(self):
        for mode in (None, "manual", "ignorar"):
            warehouses.save(self.folder, warehouses.clean({"modo": mode}))
            for field in ("storageP2W", "storagePersonal"):
                self.assertEqual(len(self.final()["workerman"][field]), len(warehouses._houses()))

    def test_untouched_until_there_is_a_choice(self):
        self.assertEqual(self.delivers(self.final()), self.delivers(self.result))
        self.assertEqual(self.final()["armazens"]["unicos"]["existem"], 241)

    def test_over_the_limit_keeps_the_empire(self):
        shown = warehouses.save(self.folder, choice(grupos=all_in(YUKJO)))
        self.assertTrue(shown["faltam"] and shown["saidas"]["perolas"]["cidades"])
        self.assertEqual(self.delivers(self.final()), self.delivers(self.result))
        self.assertEqual(self.final()["armazens"]["pendente"], shown["faltam"])

    def test_the_pearls_it_asks_for_are_enough(self):
        shown = warehouses.save(self.folder, choice(grupos=all_in(YUKJO)))
        pearls = shown["saidas"]["perolas"]["limite"]
        shown = warehouses.save(self.folder, choice(grupos=all_in(YUKJO), perolas=pearls))
        self.assertEqual(shown["faltam"], 0)
        self.assertLessEqual(self.final()["workerman"]["storageP2W"][str(YUKJO)], pearls)

    def test_a_complete_warehouse_costs_nothing(self):
        with mock.patch.object(progress, "folder", lambda: self.folder):
            warehouses.save(self.folder, choice(grupos=all_in(YUKJO)))
            before = warehouses.view(self.folder)["cp"]["armazens"]
            shown = warehouses.complete(self.folder, YUKJO, True)
            self.assertEqual(shown["completos"], [str(YUKJO)])
            self.assertLess(shown["cp"]["armazens"], before)
            slots = self.final()["workerman"]["storageP2W"][str(YUKJO)]
            self.assertEqual(slots + storage.free_slots("sa", True), storage.MOST)
            shown = warehouses.complete(self.folder, YUKJO, False)
            self.assertEqual((shown["completos"], shown["cp"]["armazens"]), ([], before))
            with self.assertRaises(ValueError):
                warehouses.complete(self.folder, "nada", True)

    def test_adjust_and_undo(self):
        chosen = choice(grupos=all_in(YUKJO))
        warehouses.save(self.folder, chosen)
        before = warehouses.adjust(self.folder, confirm=False)["previa"]
        self.assertGreater(warehouses.view(self.folder)["faltam"], 0)
        after = warehouses.adjust(self.folder, confirm=True)
        self.assertEqual((after["faltam"], after["ajuste"]), (0, before))
        final = self.final()
        self.assertLessEqual(final["cp_usado"]["total"], self.result["cp"])
        self.assertAlmostEqual(final["value"], self.result["value"] - before["prata"], delta=1)
        self.assertEqual(final["nodes"], self.result["nodes"] - len(before["nodes"]))
        warehouses.save(self.folder, chosen)
        self.assertGreater(warehouses.view(self.folder)["faltam"], 0)

    def test_a_new_calculation_forgets_the_adjustment(self):
        warehouses.save(self.folder, choice(grupos=all_in(YUKJO)))
        warehouses.adjust(self.folder, confirm=True)
        progress.save(progress.RESULT, {**self.result, "feito": 2.0}, home=self.folder)
        self.assertIsNone(warehouses.view(self.folder)["ajuste"])

    def test_ignore_spends_nothing(self):
        warehouses.save(self.folder, warehouses.clean({"modo": "ignorar"}))
        final = self.final()
        self.assertEqual(final["cp_usado"]["armazens"], 0)
        kinds = {i for w in warehouses.Empire(final).workers for i in w["items"]}
        slots = {t: n for t, n in final["workerman"]["storageP2W"].items() if n}
        self.assertEqual(slots, {str(VELIA): len(kinds) + 1 - 32})

    def test_templates(self):
        with mock.patch.object(progress, "folder", lambda: self.folder):
            warehouses.save_template("  Tudo  em Yukjo ", {"grupos": all_in(YUKJO), "nodes": {"1": "5"}})
            self.assertEqual(list(warehouses.templates()), ["Tudo em Yukjo"])
            self.assertNotIn("nodes", warehouses.templates()["Tudo em Yukjo"])
            self.assertEqual(warehouses.save_template("Tudo em Yukjo", None), {})


if __name__ == "__main__":
    unittest.main()
