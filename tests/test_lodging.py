"""Beds the player bought: profile, optimizer, Workerman and guide. Run: python -m unittest discover tests"""

import json
import os
import tempfile
import unittest
from unittest import mock

from loguru import logger

from bdo_empire import character, journey_plan, journeys, lodging, progress
from bdo_empire.generate_graph_data import setup_roots
from bdo_empire.generate_reference_data import (
    get_region_lodging_bounds_costs,
    region_key_from_townname,
)
from bdo_empire.generate_workerman_data import generate_workerman_json


class LodgingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        logger.disable("bdo_empire")
        self.addCleanup(logger.enable, "bdo_empire")

    def test_region_keys_match_the_game(self):
        for key, (town, _) in lodging.TOWNS.items():
            self.assertEqual(region_key_from_townname(town), key)
        shown = [c["id"] for g in lodging.options() for c in g["cidades"]]
        self.assertEqual(set(shown), {str(k) for k, (_, most) in lodging.TOWNS.items() if most})
        self.assertEqual(len(shown), len(set(shown)))
        edania = next(g for g in lodging.options() if g["regiao"] == "Edania")
        self.assertEqual({c["id"] for c in edania["cidades"]}, {"1553", "1733"})

    def test_profile_keeps_only_beds_that_exist(self):
        saved = character.save({"alojamentos": {"5": 3, "32": 0, "77": None, "999": 4}})
        self.assertEqual(saved["alojamentos"], {"5": 3})
        self.assertEqual(character.load()["alojamentos"], {"5": 3})
        with self.assertRaises(character.Invalid) as e:
            character.save({"alojamentos": {"5": 21, "32": 1.5, "202": 20}})
        self.assertEqual(set(e.exception.errors), {"alojamentos.5", "alojamentos.32"})

    def test_pearls_and_mileage_add_up(self):
        character.save({"alojamentos": {"5": 3}, "alojamentos_milhagem": {"5": 1, "32": 1}})
        self.assertEqual(lodging.total(character.load()), {"5": 4, "32": 1})
        with self.assertRaises(character.Invalid) as e:
            character.save({"alojamentos": {"5": 15}, "alojamentos_milhagem": {"5": 6}})
        self.assertEqual(set(e.exception.errors), {"alojamentos_milhagem.5"})

    def test_legacy_beds_of_an_older_profile_become_mileage(self):
        old = {
            "cp": 300,
            "alojamentos": {"5": 3},
            "alojamentos_milhagem": {"5": 1, "32": 1},
            "alojamentos_legacy": {"5": 2, "77": 1},
        }
        progress.save(character.PROFILE, old)
        now = character.load()
        self.assertNotIn("alojamentos_legacy", now)
        self.assertEqual(now["alojamentos_milhagem"], {"5": 3, "32": 1, "77": 1})
        # the same beds as before, so an empire already made still fits
        self.assertEqual(lodging.total(now), {"5": 6, "32": 1, "77": 1})
        # saving and opening again doesn't count them twice
        character.save(now)
        self.assertEqual(character.load(), now)

    def test_a_broken_legacy_field_never_loses_the_profile(self):
        for bad in ("x", ["5"], {"5": "x"}, {"5": 99}):
            progress.save(
                character.PROFILE, {"cp": 300, "alojamentos": {"5": 15}, "alojamentos_legacy": bad}
            )
            now = character.load()
            self.assertEqual((now["cp"], now["alojamentos"]), (300, {"5": 15}))

    def test_an_older_profile_has_none(self):
        self.assertEqual(character.clean({"cp": 300})["alojamentos"], {})

    def test_job_carries_the_beds(self):
        character.save({"cp": 300, "alojamentos": {"5": 1}, "alojamentos_milhagem": {"5": 2}})
        folder = journeys.path(journeys.create("Teste"))
        work = json.loads(json.dumps(journey_plan.job(folder)))
        spec = lodging.specifications(work["alojamentos"])
        self.assertEqual(spec["Velia"]["bonus"], 3)
        self.assertEqual(sum(s["bonus"] for s in spec.values()), 3)

    def test_a_bought_bed_never_costs_more_or_holds_less(self):
        class Graph(dict):
            def __init__(self, node):
                super().__init__({0: node})
                self.attrs = {"root_indices": [0]}

        def costs(town, bonus):
            spec = lodging.specifications({str(region_key_from_townname(town)): bonus})[town]
            bounds = get_region_lodging_bounds_costs(town, spec)["bounds_costs"]
            G = Graph({"region_key": 1, "waypoint_key": 1})
            setup_roots(G, {"lodging_data": {1: {"bounds_costs": bounds, "max_ub": bounds[-1][0]}}})
            return G[0]["capacity_cost"]

        for town, most in lodging.TOWNS.values():
            if not most:
                continue
            before = costs(town, 0)
            for bonus in (1, most, most + 3, lodging.LIMIT):
                now = costs(town, bonus)
                # the same houses, with room for `bonus` more workers
                self.assertEqual(now[: bonus + 2], [0] * (bonus + 2), town)
                self.assertEqual(now[bonus + 1 :], before[1:], town)

    def test_workerman_gets_the_same_beds(self):
        from bdo_empire import data_store as ds
        from bdo_empire.generate_reference_data import get_affiliated_town_regions

        places = {int(k): v for k, v in ds.read_json("exploration.json").items()}
        data = {
            "affiliated_town_region": get_affiliated_town_regions(),
            "exploration": places,
            "force_active_node_ids": [],
        }
        made = generate_workerman_json([], data, lodging.specifications({"5": 7, "1553": 2}))
        self.assertEqual({k: n for k, n in made["lodgingP2W"].items() if n}, {5: 7, 1553: 2})


if __name__ == "__main__":
    unittest.main()
