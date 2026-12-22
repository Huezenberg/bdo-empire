"""The search on the processor, with the compiled walk.c and one thread for each core asked."""

import ctypes
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from bdo_empire.search.pack import NAMES, Best, Head, Problem

LIBRARY = Path(__file__).parent / ("walk.dll" if sys.platform == "win32" else "walk.so")
PER_CORE = 4


class _Data(ctypes.Structure):
    _fields_ = [("head", ctypes.POINTER(Head))] + [(k, ctypes.c_void_p) for k in NAMES]


class Engine:
    name = "processador"

    def __init__(self, problem: Problem, seed: int, cores: int, walkers: int | None = None):
        self.lib = lib = ctypes.CDLL(str(LIBRARY))
        p = ctypes.c_void_p
        lib.start.argtypes = [p, p, p, ctypes.c_uint]
        lib.follow.argtypes = [p, p, p]
        lib.run.argtypes = [p, p, p, p, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_int]
        sizes = (ctypes.c_int * 3)()
        lib.sizes(sizes)
        if sizes[2] != ctypes.sizeof(Best):
            raise RuntimeError("walk.c and pack.py disagree")
        self.walkers = many = walkers or cores * PER_CORE
        self._problem = problem  # keeps the tables alive
        self._data = _Data(ctypes.pointer(problem.head), *(problem.tables[k].ctypes.data for k in NAMES))
        self._room = [np.zeros((many, sizes[k] // 8 + 1), np.uint64) for k in (0, 1)]
        self._best = np.zeros(many, np.dtype(Best))
        self._pool = ThreadPoolExecutor(cores)
        self._turn = 0
        seeds = np.random.default_rng(seed).integers(1, 2**32, many, np.uint32)
        for k in range(many):
            lib.start(ctypes.byref(self._data), self._at(0, k), self._at(2, k), int(seeds[k]))

    def _at(self, what: int, k: int) -> int:
        array = self._best if what == 2 else self._room[what]
        return array.ctypes.data + k * array.strides[0]

    def follow(self, parents: np.ndarray) -> None:
        for k, parent in enumerate(parents):
            self.lib.follow(self._at(0, k), self._at(2, k), self._at(0, int(parent)))

    def run(self, steps: int, hot: np.ndarray, cold: np.ndarray) -> None:
        self._turn += 1  # each walker alternates the wide moves of sweep.h and the small ones of steps.h

        def one(k):
            self.lib.run(
                ctypes.byref(self._data), self._at(0, k), self._at(1, k), self._at(2, k),
                steps, float(hot[k]), float(cold[k]), (k + self._turn) % 2,
            )  # fmt: skip

        list(self._pool.map(one, range(self.walkers)))

    def bests(self) -> np.ndarray:
        return self._best.copy()

    def close(self) -> None:
        self._pool.shutdown()
