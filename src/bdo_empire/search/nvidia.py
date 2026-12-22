"""The search on an NVIDIA card, through the driver alone: no CUDA, PyTorch or compiler installed.

The driver (nvcuda.dll) compiles walk.ptx for the card. Other makers have no nvcuda.dll.
"""

import ctypes
import sys
from pathlib import Path

import numpy as np

from bdo_empire.search.pack import NAMES, Best, Problem

BLOCK = 64
PER_BLOCK = 2  # walkers, one for each warp of 32 threads
PER_CORE = 32  # walkers for each multiprocessor: more of them aren't faster, only slower each
BLOCKING_SYNC = 4  # wait without spending a processor core


class NoCard(Exception):
    pass


class _Data(ctypes.Structure):
    _fields_ = [("head", ctypes.c_uint64)] + [(k, ctypes.c_uint64) for k in NAMES]


def _driver():
    try:
        name = "nvcuda.dll" if sys.platform == "win32" else "libcuda.so.1"
        return (ctypes.WinDLL if sys.platform == "win32" else ctypes.CDLL)(name)
    except OSError:
        raise NoCard("este computador não tem placa NVIDIA com driver instalado") from None


def card() -> dict:
    """{"nome", "memoria" in GB} of the first card. Raises NoCard."""
    cuda = _driver()
    device, many = ctypes.c_int(), ctypes.c_int()
    if cuda.cuInit(0) or cuda.cuDeviceGetCount(ctypes.byref(many)) or not many.value:
        raise NoCard("o driver da NVIDIA não encontrou nenhuma placa")
    cuda.cuDeviceGet(ctypes.byref(device), 0)
    name, memory = ctypes.create_string_buffer(120), ctypes.c_size_t()
    cuda.cuDeviceGetName(name, 120, device)
    cuda.cuDeviceTotalMem_v2(ctypes.byref(memory), device)
    return {"nome": name.value.decode(errors="replace"), "memoria": round(memory.value / 2**30)}


def maker() -> str:
    """Name of the first video card of another maker, as Windows knows it, or ''."""
    if sys.platform != "win32":
        return ""

    class Display(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_uint32),
            ("DeviceName", ctypes.c_wchar * 32),
            ("DeviceString", ctypes.c_wchar * 128),
            ("StateFlags", ctypes.c_uint32),
            ("DeviceID", ctypes.c_wchar * 128),
            ("DeviceKey", ctypes.c_wchar * 128),
        ]

    found = Display(cb=ctypes.sizeof(Display))
    ok = ctypes.WinDLL("user32").EnumDisplayDevicesW(None, 0, ctypes.byref(found), 0)
    return found.DeviceString if ok else ""


def describe() -> dict:
    """For the screen: {"nome", "memoria"} when the NVIDIA engine can run, else {"erro"}."""
    try:
        return card()
    except NoCard as e:
        other = maker()
        if other and "nvidia" not in other.lower():
            return {"erro": f"A função GPU é só para placas NVIDIA. A sua é {other}."}
        return {"erro": f"A função GPU é só para placas NVIDIA: {e}."}


class Engine:
    """Walkers on the card. Use it from one thread at a time, and close it."""

    def __init__(self, problem: Problem, seed: int, walkers: int | None = None):
        self.name = card()["nome"]
        self.cuda = _driver()
        self._memory, self._context = [], ctypes.c_void_p()
        device, cores = ctypes.c_int(), ctypes.c_int()
        self._do("cuDeviceGet", ctypes.byref(device), 0)
        self._do("cuDeviceGetAttribute", ctypes.byref(cores), 16, device)
        self._do("cuCtxCreate_v2", ctypes.byref(self._context), BLOCKING_SYNC, device)
        try:
            self.walkers = walkers or cores.value * PER_CORE
            self._load((Path(__file__).parent / "walk.ptx").read_bytes())
            sizes = np.zeros(3, np.int32)
            out = self._put(sizes)
            self._launch("sizes", 1, out)
            self._get(sizes, out)
            state, work, best = map(int, sizes)
            if best != ctypes.sizeof(Best):
                raise NoCard("o motor da NVIDIA não combina com este programa")
            head = np.frombuffer(bytes(problem.head), np.uint8)
            self._data = _Data(self._put(head).value, *(self._put(problem.tables[k]).value for k in NAMES))
            self._states = self._room(state * self.walkers)
            self._work = self._room(work * self.walkers)
            self._best = self._room(best * self.walkers)
            self._hot, self._cold, self._parent = (self._room(8 * self.walkers) for _ in range(3))
            seeds = np.random.default_rng(seed).integers(1, 2**32, self.walkers, np.uint32)
            self._launch("start", self.walkers, self._data, self._states, self._best, self._put(seeds), self.walkers)
        except BaseException:
            self.close()
            raise

    def _do(self, name: str, *args) -> None:
        code = getattr(self.cuda, name)(*args)
        if code:
            text = ctypes.c_char_p()
            self.cuda.cuGetErrorName(code, ctypes.byref(text))
            raise NoCard(f"a placa NVIDIA recusou o cálculo ({(text.value or b'?').decode()}, {name})")

    def _here(self) -> None:
        """The driver keeps the current context by thread, and the hunt may run in another one."""
        self._do("cuCtxSetCurrent", self._context)

    def _load(self, ptx: bytes) -> None:
        module = ctypes.c_void_p()
        self._do("cuModuleLoadData", ctypes.byref(module), ctypes.c_char_p(ptx))
        self._kernels = {}
        for name in ("sizes", "start", "follow", "run"):
            self._kernels[name] = f = ctypes.c_void_p()
            self._do("cuModuleGetFunction", ctypes.byref(f), module, name.encode())

    def _room(self, size: int) -> ctypes.c_uint64:
        at = ctypes.c_uint64()
        self._do("cuMemAlloc_v2", ctypes.byref(at), ctypes.c_size_t(size))
        return at

    def _put(self, array: np.ndarray, at: ctypes.c_uint64 | None = None) -> ctypes.c_uint64:
        array = np.ascontiguousarray(array)
        at = at or self._room(max(array.nbytes, 4))
        self._do("cuMemcpyHtoD_v2", at, ctypes.c_void_p(array.ctypes.data), ctypes.c_size_t(array.nbytes))
        return at

    def _get(self, array, at: ctypes.c_uint64) -> None:
        where, size = array.ctypes.data, array.nbytes
        self._do("cuMemcpyDtoH_v2", ctypes.c_void_p(where), at, ctypes.c_size_t(size))

    def _launch(self, name: str, walkers: int, *args) -> None:
        boxes = [ctypes.c_int(a) if isinstance(a, int) else a for a in args]
        pointers = (ctypes.c_void_p * len(boxes))(*(ctypes.addressof(b) for b in boxes))
        blocks = -(-walkers // PER_BLOCK)
        self._do("cuLaunchKernel", self._kernels[name], blocks, 1, 1, BLOCK, 1, 1, 0, None, pointers, None)
        self._do("cuCtxSynchronize")

    def follow(self, parents: np.ndarray) -> None:
        self._here()
        self._put(parents.astype(np.int32), self._parent)
        self._launch("follow", self.walkers, self._states, self._best, self._parent, self.walkers)

    def run(self, steps: int, hot: np.ndarray, cold: np.ndarray) -> None:
        self._here()
        self._put(hot.astype(np.float64), self._hot)
        self._put(cold.astype(np.float64), self._cold)
        self._launch(
            "run", self.walkers, self._data, self._states, self._work, self._best,
            self._hot, self._cold, steps, self.walkers,
        )  # fmt: skip

    def bests(self) -> np.ndarray:
        self._here()
        out = np.zeros(self.walkers, np.dtype(Best))
        self._get(out, self._best)
        return out

    def close(self) -> None:
        if self._context:
            self.cuda.cuCtxDestroy_v2(self._context)
            self._context = None
