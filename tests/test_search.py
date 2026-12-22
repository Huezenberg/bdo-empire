"""The empire search. Run: python -m unittest discover tests"""

import importlib.util
import unittest
from pathlib import Path

import numpy as np

from bdo_empire import empire_run, empire_search
from bdo_empire.search import nvidia, processor
from bdo_empire.search.hunt import hunt
from bdo_empire.search.pack import MAXR, Best, Problem

ROOT = Path(__file__).resolve().parent.parent


class SearchTest(unittest.TestCase):
    def test_ptx_is_of_this_source(self):
        spec = importlib.util.spec_from_file_location("build_search", ROOT / "scripts/build_search.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        ptx = (ROOT / "src/bdo_empire/search/sweep.ptx").read_text(encoding="utf-8")
        self.assertEqual(ptx.split("\n")[0], f"// source {build.source_id()}")

    def test_without_nvidia_it_says_so(self):
        try:
            self.assertTrue(nvidia.card()["nome"])
        except nvidia.NoCard as e:
            self.assertIn("NVIDIA", str(e))

    @unittest.skipUnless(processor.LIBRARY.is_file(), "walk.c not compiled")
    def test_empires_are_legal_and_worth_what_they_say(self):
        problem = Problem.load(ROOT / "tests/data/mapa300.npz")
        engine = processor.Engine(problem, 7, 2, 8)
        self.addCleanup(engine.close)
        top = hunt(engine, 3)
        for walker in (*engine.bests(), top):
            if walker["score"] < -1e299:
                continue
            best = Best.from_buffer_copy(walker.tobytes())
            self.assertAlmostEqual(problem.check(best), walker["score"], delta=1e-6)
        self.assertLessEqual(top["cp"], 300)
        self.assertGreater(top["score"], -1.9e6)  # HiGHS alone took minutes to get here

        best = Best.from_buffer_copy(top.tobytes())
        with self.assertRaises(ValueError):
            for t in range(problem.head.n):  # an empire without roads
                best.use[t] = 0
            problem.check(best)

    @unittest.skipUnless(processor.LIBRARY.is_file(), "walk.c not compiled")
    def test_ancado_never_lodges_without_a_way_out(self):
        problem = Problem.load(ROOT / "tests/data/mapa300.npz")
        ancado = problem.head.ancado
        prize = problem.tables["prize"]
        for k in np.flatnonzero(problem.tables["pairat"] >= 0):
            if k % MAXR == ancado:  # every worker wants to live there
                prize[problem.tables["pairat"][k]] = 1e6
        engine = processor.Engine(problem, 7, 2, 4)
        self.addCleanup(engine.close)
        best = Best.from_buffer_copy(hunt(engine, 2).tobytes())
        self.assertGreater(best.score, 0)
        self.assertAlmostEqual(problem.check(best), best.score, delta=1e-3)


class QualityTest(unittest.TestCase):
    def test_a_card_that_fails_is_not_credited(self):
        class Broken:
            name, walkers = "placa", 4

            def run(self, *_):
                raise nvidia.NoCard("quebrou")

            def close(self):
                pass

        self.assertFalse(empire_search._hunt(Broken(), None, None, None, empire_search.Top(), 1, lambda: False))

    def test_never_claims_more_than_the_proof(self):
        searched = {"metas": 100.0, "limite": 50.0}
        self.assertAlmostEqual(empire_run.distance(20.0, searched), 0.2)
        self.assertEqual(empire_run.distance(50.0, searched), 0.0)
        self.assertIsNone(empire_run.distance(20.0, searched | {"limite": float("inf")}))

    def test_silver_is_judged_alone_once_the_goals_are_met(self):
        searched = {"metas": 1e7, "limite": 800.0}
        self.assertAlmostEqual(empire_run.silver_distance(760.0, 760.0, searched), 0.05)
        self.assertIsNone(empire_run.silver_distance(-2e6, 760.0, searched))


if __name__ == "__main__":
    unittest.main()
