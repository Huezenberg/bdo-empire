# progress.py
"""Saved progress: the wizard's journey and the mission guide, kept outside the program.

The files live in a per-user folder, not next to the exe, so updating, moving or
uninstalling the program never touches them:

    jornada.json    choices, stage and settings of the wizard
    resultado.json  the last optimized empire (needed to reopen the Resultado stage)
    perfil.json     Meu personagem (see character.py)
    guia.json       missions checked in the guide (same format as the guide's own export)
    guia.html       the guide itself, chosen once by the player
    copias/         earlier versions, one per day and file, the newest KEEP of each
"""

import hashlib
import json
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

JOURNEY = "jornada"
RESULT = "resultado"
GUIDE = "guia"
STAGES = ["Mochila", "Ritmo", "Caravana", "Compras", "Império", "Otimizar", "Resultado"]
KEEP = 10

_lock = threading.RLock()


def folder() -> Path:
    custom = os.environ.get("BDO_EMPIRE_PROGRESSO")
    if custom:
        return Path(custom)
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "BDO Empire" / "progresso"
    return Path.home() / ".bdo-empire" / "progresso"


def _file(name: str) -> Path:
    return folder() / f"{name}.json"


def _copies(name: str) -> list[Path]:
    """Earlier versions of a file, newest first."""
    return sorted((folder() / "copias").glob(f"{name}-*.json"), reverse=True)


def _parse(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load(name: str) -> dict | None:
    """The saved data, or the newest readable copy when the file is damaged."""
    with _lock:
        path = _file(name)
        if not path.is_file():
            return None
        for candidate in (path, *_copies(name)):
            data = _parse(candidate)
            if data is not None:
                return data
    return None


def _write(path: Path, content: bytes) -> None:
    """Replace the file in one step, so a crash never leaves half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def keep_copy(name: str, always: bool = False) -> None:
    """Copy the current file to copias/: once a day, or right now with `always`."""
    with _lock:
        path = _file(name)
        if _parse(path) is None:
            return
        now = datetime.now()
        today = f"{name}-{now:%Y-%m-%d}"
        copies = _copies(name)
        if not always and any(c.name.startswith(today) for c in copies):
            return
        _write(folder() / "copias" / f"{today}-{now:%H%M%S%f}.json", path.read_bytes())
        for old in _copies(name)[KEEP:]:
            old.unlink(missing_ok=True)


def save(name: str, data: dict, archive: bool = False) -> None:
    with _lock:
        keep_copy(name, always=archive)
        _write(
            _file(name),
            json.dumps(data, ensure_ascii=False, indent=1, default=float).encode(),
        )


# ---------- mission guide ----------
def guide_file() -> Path:
    return folder() / "guia.html"


def install_guide(source: Path) -> None:
    """Keep a copy of the guide page the player chose. ValueError when it isn't one."""
    install_guide_page(source.read_bytes())


def install_guide_page(content: bytes) -> None:
    if b"questline-imperio-v1" not in content or b"</body>" not in content:
        raise ValueError("esse arquivo não é o guia de missões do império")
    _write(guide_file(), content)


def guide_state() -> tuple[dict | None, str]:
    """Missions saved so far and the revision that the next save must be based on."""
    with _lock:
        data = load(GUIDE)
        try:
            rev = hashlib.sha256(_file(GUIDE).read_bytes()).hexdigest()[:16]
        except OSError:
            rev = ""
        return data, rev


class Conflict(Exception):
    """The missions changed since the page loaded them (another tab or browser)."""


def save_guide_state(data: dict, base_rev: str, force: bool = False) -> str:
    if (
        not isinstance(data, dict)
        or data.get("v") != 1
        or not isinstance(data.get("done"), dict)
    ):
        raise ValueError("progresso do guia em formato desconhecido")
    with _lock:
        rev = guide_state()[1]
        if rev != base_rev and not force:
            raise Conflict
        save(GUIDE, data, archive=rev != base_rev)
        return guide_state()[1]


# ---------- journey, as the app's menu shows it ----------
def journey_summary() -> dict | None:
    """Where the saved journey stopped, or None when there is none."""
    saved = load(JOURNEY)
    try:
        stage = max(0, min(int(saved["stage"]), len(STAGES) - 1))
    except (KeyError, TypeError, ValueError):
        return None
    return {"etapa": stage, "nome": STAGES[stage], "salvo_em": saved.get("saved_at", "")}
