# updates.py
"""Is there a newer version on GitHub, and getting it.

The published version is the newest release of the repository. Its installer is downloaded
to the temporary folder and only opened when its SHA-256 is the one GitHub lists for it.
Nothing about the player is sent.
"""

import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from urllib import request

REPO = "Huezenberg/bdo-empire"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
FILES = f"https://github.com/{REPO}/releases/download/"
PAGE = f"https://github.com/{REPO}/releases/latest"
INSTALLER = "bdo-empire-instalador.exe"
MAX_SIZE = 300_000_000  # bytes; the installer has about 40 MB
FRESH = 600  # seconds an answer is good for: GitHub allows few questions an hour

# closes the app's window, so the installer can replace its files; None without a window
close_window: Callable[[], None] | None = None

_lock = threading.Lock()
_found: tuple[float, dict] | None = None
_job: dict = {"estado": None}


def current() -> str | None:
    """This program's version, written by the build. None when it runs from the source."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    try:
        text = (base / "bdo_empire" / "assets" / "versao.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text if _numbers(text) else None


def installed() -> bool:
    """Whether the installer put this program here; the portable folder has no uninstaller."""
    return sys.platform == "win32" and (Path(sys.executable).parent / "unins000.exe").is_file()


def _numbers(text: str) -> tuple[int, ...] | None:
    found = re.search(r"(?<![\d.])(\d+)\.(\d+)\.(\d+)(?![\d.])", text or "")
    return tuple(int(n) for n in found.groups()) if found else None


def _open(url: str, timeout: float):
    import ssl

    import certifi

    context = ssl.create_default_context()  # Windows' own list: antivirus programs add theirs to it
    context.load_verify_locations(cafile=certifi.where())
    asked = request.Request(url, headers={"User-Agent": "bdo-empire"})
    return request.urlopen(asked, timeout=timeout, context=context)


def _release() -> dict:
    """The published version: number, and its installer's address, size and SHA-256."""
    global _found
    if _found and time.time() - _found[0] < FRESH:
        return _found[1]
    try:
        with _open(LATEST, 15) as answer:
            data = json.load(answer)
        numbers = _numbers(data.get("name") or "") or _numbers(data.get("tag_name") or "")
        asset = next((a for a in data.get("assets") or [] if a.get("name") == INSTALLER), None)
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError("não consegui falar com o GitHub, tente de novo daqui a pouco") from e
    if not numbers or not asset:
        raise ValueError("a versão publicada no GitHub está incompleta, tente de novo mais tarde")
    kind, _, digest = (asset.get("digest") or "").partition(":")
    address = asset.get("browser_download_url") or ""
    if kind != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", digest) or not address.startswith(FILES):
        raise ValueError("a versão publicada no GitHub não pôde ser conferida")
    release = {
        "versao": ".".join(map(str, numbers)),
        "url": address,
        "sha256": digest,
        "bytes": int(asset.get("size") or 0),
    }
    _found = (time.time(), release)
    return release


def check(_data=None) -> dict:
    """What the page shows: this version, the published one and whether it is newer."""
    mine, release = current(), _release()
    return {
        "atual": mine,
        "publicada": release["versao"],
        "nova": mine is not None and _numbers(release["versao"]) > _numbers(mine),
        "instalado": installed(),
        "mb": round(release["bytes"] / 1e6),
        "pagina": PAGE,
    }


def state(_data=None) -> dict:
    return {**_job, "atual": current()}


def _target(release: dict) -> Path:
    return Path(tempfile.gettempdir()) / "BDO Empire" / f"instalador-{release['versao']}.exe"


def _sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _download(release: dict) -> None:
    target = _target(release)
    part = target.with_suffix(".baixando")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        done, digest = 0, hashlib.sha256()
        with _open(release["url"], 60) as answer, open(part, "wb") as f:
            while block := answer.read(1 << 18):
                done += len(block)
                if done > MAX_SIZE:
                    raise ValueError("o arquivo é grande demais")
                digest.update(block)
                f.write(block)
                _job["feito"] = done
        if digest.hexdigest() != release["sha256"]:
            raise ValueError("o arquivo chegou diferente do publicado, tente de novo")
        os.replace(part, target)
        _job.update(estado="pronto")
    except (OSError, ValueError) as e:
        part.unlink(missing_ok=True)
        text = str(e) if type(e) is ValueError else "o download parou no meio, tente de novo"
        _job.update(estado="falhou", erro=text)


def download(_data=None) -> dict:
    """Start getting the installer of the published version, once."""
    if not check()["nova"]:
        raise ValueError("você já tem a versão mais nova")
    if not installed():
        raise ValueError("esta é a versão portátil, baixe o .zip novo pela página do GitHub")
    release = _release()
    with _lock:
        if _job["estado"] == "baixando":
            return state()
        _job.clear()
        _job.update(estado="baixando", feito=0, total=release["bytes"], versao=release["versao"])
        _job["release"] = release
    threading.Thread(target=_download, args=(release,), daemon=True).start()
    return state()


def install(_data=None) -> dict:
    """Open the downloaded installer and close this program, which it is about to replace."""
    from bdo_empire import optimize_job

    if optimize_job.running():
        raise ValueError("espere o cálculo do império terminar antes de atualizar")
    release = _job.get("release")
    if _job["estado"] != "pronto" or not release:
        raise ValueError("baixe a atualização primeiro")
    target = _target(release)
    if not target.is_file() or _sha256(target) != release["sha256"]:
        _job.update(estado="falhou", erro="o arquivo baixado mudou, baixe de novo")
        raise ValueError("o arquivo baixado mudou, baixe de novo")
    try:
        os.startfile(target)  # Windows asks for permission; saying no raises OSError
    except OSError as e:
        raise ValueError("o Windows não abriu o instalador") from e
    if close_window:
        threading.Timer(1, close_window).start()
    return {}
