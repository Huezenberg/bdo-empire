"""Build walk.ptx, the NVIDIA half of the search, from walk.cu.

    pip download --no-deps nvidia-cuda-nvrtc-cu11==11.8.89 and unpack it, then
    python scripts/build_search.py path/to/libnvrtc.so.11.2

The PTX goes in the repository: it is text, no GPU is needed to make it, and the driver of
each machine turns it into code for its own card. Rebuild it when walk.h or walk.cu change.
"""

import ctypes
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "src/bdo_empire/search"
OPTIONS = [b"-arch=compute_60", b"-std=c++14"]


def source_id() -> str:
    """Also checked by the tests, so that the PTX can't fall behind its source."""
    text = "".join((HERE / f).read_text(encoding="utf-8") for f in ("walk.h", "walk.cu"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def main(library: str) -> None:
    rtc = ctypes.CDLL(library)
    prog = ctypes.c_void_p()
    header = (HERE / "walk.h").read_bytes()
    rtc.nvrtcCreateProgram(
        ctypes.byref(prog), (HERE / "walk.cu").read_bytes(), b"walk.cu", 1,
        (ctypes.c_char_p * 1)(header), (ctypes.c_char_p * 1)(b"walk.h"),
    )  # fmt: skip
    bad = rtc.nvrtcCompileProgram(prog, len(OPTIONS), (ctypes.c_char_p * len(OPTIONS))(*OPTIONS))
    size = ctypes.c_size_t()
    rtc.nvrtcGetProgramLogSize(prog, ctypes.byref(size))
    log = ctypes.create_string_buffer(size.value)
    rtc.nvrtcGetProgramLog(prog, log)
    print(log.value.decode())
    if bad:
        sys.exit(1)
    rtc.nvrtcGetPTXSize(prog, ctypes.byref(size))
    ptx = ctypes.create_string_buffer(size.value)
    rtc.nvrtcGetPTX(prog, ptx)
    text = f"// source {source_id()}\n" + ptx.value.decode()
    (HERE / "walk.ptx").write_text(text, encoding="utf-8", newline="\n")
    print("walk.ptx", len(text), "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
