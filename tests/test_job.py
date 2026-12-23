"""What the page is told while the search runs. Run: python -m unittest discover tests"""

import unittest
from unittest import mock

from bdo_empire import optimize_job


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.clock = 1000.0
        patch = mock.patch.object(optimize_job.time, "time", lambda: self.clock)
        patch.start()
        self.addCleanup(patch.stop)
        self.search = optimize_job.Search()

    def test_counts_and_proof(self):
        s = self.search
        s.hear(comeco=True, metas=0.0, possiveis=312.7, mapa=[370, 31])
        s.hear(testadas=500)
        s.hear(ponto=(900.0, 900.0, 800.0))
        self.assertNotIn("falta", s.state())  # nothing proved yet
        self.clock += 5
        s.hear(limite=1000.0)
        s.hear(trecho=1)
        s.hear(trecho=1)
        now = s.state()
        self.assertEqual((now["testadas"], now["trechos"], now["tempo"]), (500, 2, 5.0))
        self.assertAlmostEqual(now["falta"], 0.1)
        self.assertEqual(now["imperios"], [[0.0, 900.0, 900.0, 800.0, True]])

    def test_an_empire_short_of_a_goal_is_marked(self):
        self.search.hear(comeco=True, metas=100000.0)
        self.search.hear(ponto=(-49100.0, 900.0, 900.0))
        self.search.hear(ponto=(850.0, 850.0, 850.0))
        self.assertEqual([p[-1] for p in self.search.state()["imperios"]], [False, True])

    def test_lines_stay_short_and_keep_their_ends(self):
        for n in range(5000):
            self.clock += 2
            self.search.hear(limite=9000.0 - n)
        line = self.search.state()["tetos"]
        self.assertLessEqual(len(line), self.search.MOST)
        self.assertEqual((line[0][1], line[-1][1]), (9000.0, 4001.0))

    def test_a_new_search_starts_over(self):
        self.search.hear(testadas=10, trecho=3)
        self.search.hear(comeco=True, metas=0.0)
        self.assertEqual(self.search.state()["testadas"], 0)
        self.assertEqual(self.search.state()["trechos"], 0)


if __name__ == "__main__":
    unittest.main()
