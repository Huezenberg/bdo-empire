"""Warehouses and roads as Workerman counts them. Run: python -m unittest discover tests"""

import unittest

from bdo_empire import data_store as ds
from bdo_empire import storage


def items(*names) -> frozenset[str]:
    return frozenset(map(str, names))


# two towns whose houses give either beds or slots
HOUSES = {
    t: {
        "0": [{"storage": 0, "cost": 0}, {"storage": 4, "cost": 2}],
        "2": [{"storage": 0, "cost": 1}, {"storage": 4, "cost": 3}],
    }
    for t in (5, 32)
}


class StorageTest(unittest.TestCase):
    def test_free_slots(self):
        self.assertEqual(storage.free_slots("sa", False), 16)
        self.assertEqual(storage.free_slots("sa", True), 32)
        self.assertEqual(storage.free_slots("ru", False), 8)
        self.assertEqual(storage.free_slots(None, False), 8)

    def test_own_town_while_it_fits(self):
        workers = [(5, 1, items(1, 2)), (32, 2, items(3))]
        self.assertEqual(storage.spread(workers, HOUSES, {}, 8, [5, 32]), ([5, 32], 0))

    def test_the_rest_goes_where_it_is_free(self):
        # 8 slots, one always kept empty: 7 kinds fit for free
        workers = [(5, n, items(10 * n, 10 * n + 1, 10 * n + 2)) for n in range(1, 5)]
        to, cp = storage.spread(workers, HOUSES, {5: 3}, 8, [5, 32])
        self.assertEqual((sorted(to), cp), ([5, 5, 32, 32], 0))
        # with nowhere else to send, houses are rented and counted
        self.assertGreater(storage.spread(workers[:3], HOUSES, {5: 3}, 8, [5])[1], 0)

    def test_the_same_kind_takes_one_slot(self):
        workers = [(5, n, items(1, 2, 3, 4, 5, 6, 7)) for n in range(1, 4)]
        self.assertEqual(storage.spread(workers, HOUSES, {5: 2}, 8, [5, 32])[0], [5, 5, 5])

    def test_beds_count_once(self):
        workers = [(5, n, items(1)) for n in range(1, 4)]
        self.assertEqual(storage.spread(workers, HOUSES, {}, 8, [5, 32])[1], 1)
        self.assertEqual(storage.spread(workers, HOUSES, {5: 2}, 8, [5, 32])[1], 0)

    def test_roads_drop_nodes_nobody_walks(self):
        links = {1: [2, 3], 2: [1, 4], 3: [1, 4], 4: [2, 3, 5], 5: [4]}
        cost = {1: 1, 2: 1, 3: 2, 4: 1, 5: 0}
        self.assertEqual(storage.roads([(1, 5)], {1, 2, 3, 4, 5}, links, cost), {1, 2, 4, 5})

    def test_towns_exist_in_the_game(self):
        places = ds.read_json("exploration.json")
        self.assertEqual([t for t in storage.TOWNS if t not in places and str(t) not in places], [])


if __name__ == "__main__":
    unittest.main()
