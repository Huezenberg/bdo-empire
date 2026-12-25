# journeys.py
"""Each journey in its own folder, so that everything about it travels together.

    progresso/jornadas/<name>/
        jornada.json, resultado.json     choices and result (see journey_plan.py)
        goals.json                       the goals, as the original optimizer reads them
        optimized_empire.json            the empire, for Workerman
        relatorio.html                   what was left out and why
        guia_dados.json, guia.json       its mission guide and the missions done
        armazens.json                    which warehouse keeps what (see warehouses.py)
    metas.json, lista_de_compras.csv, *.log
        copias/                          earlier versions; not exported

The folder's name is the journey's name.
"""

import io
import json
import re
import shutil
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from bdo_empire import progress

DEFAULT = "Minha jornada"
EMPIRE_FILE = "optimized_empire.json"
JOURNEY_FILE = f"{progress.JOURNEY}.json"
# what an imported file may bring; anything else in it is refused. No pages: one made by
# someone else would run with the program's own rights. They are drawn again from the data.
FILES = {
    JOURNEY_FILE,
    f"{progress.RESULT}.json",
    "metas.json",
    "goals.json",
    EMPIRE_FILE,
    "guia_dados.json",
    "guia.json",
    "armazens.json",
    "lista_de_compras.csv",
    "otimizacao.log",
}
MAX_NAME = 60
MAX_FILE = 30_000_000  # bytes, unpacked
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


def root() -> Path:
    return progress.folder() / "jornadas"


def clean_name(name) -> str:
    """The name as a folder can have it on Windows. ValueError when nothing is left."""
    if not isinstance(name, str):
        raise ValueError("escolha um nome para a jornada")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")[:MAX_NAME].strip(" .")
    if not name:
        raise ValueError("escolha um nome para a jornada")
    if _RESERVED.fullmatch(name):
        raise ValueError("o Windows não aceita esse nome, escolha outro")
    return name


def path(name) -> Path:
    """The folder of an existing journey."""
    if isinstance(name, str) and name and clean_name(name) == name and (root() / name).is_dir():
        return root() / name
    raise ValueError("essa jornada não existe mais")


def _taken(name: str) -> bool:
    """Windows folders ignore upper and lower case, so names must differ in more than that."""
    return root().is_dir() and any(
        p.name.casefold() == name.casefold() for p in root().iterdir()
    )


def _free_name(name: str) -> str:
    if not _taken(name):
        return name
    n = 2
    while _taken(f"{name[: MAX_NAME - 5]} {n}"):
        n += 1
    return f"{name[: MAX_NAME - 5]} {n}"


# ---------- list and changes ----------
def _info(folder: Path) -> dict:
    empire = folder / EMPIRE_FILE
    file = folder / JOURNEY_FILE
    made = empire.stat().st_mtime if empire.is_file() else None
    return {
        "nome": folder.name,
        "parou": progress.journey_summary(folder),
        "imperio": made and time.strftime("%d/%m/%Y %H:%M", time.localtime(made)),
        "mudou": (file if file.is_file() else folder).stat().st_mtime,
    }


def all_journeys() -> list[dict]:
    """Every journey, the last one used first."""
    if not root().is_dir():
        return []
    found = [_info(p) for p in root().iterdir() if p.is_dir() and not p.name.startswith(".")]
    return sorted(found, key=lambda j: j["mudou"], reverse=True)


def create(name) -> str:
    name = clean_name(name)
    if _taken(name):
        raise ValueError("já existe uma jornada com esse nome")
    (root() / name).mkdir(parents=True)
    return name


def rename(name, new) -> str:
    folder, new = path(name), clean_name(new)
    if new == folder.name:
        return new
    if new.casefold() != folder.name.casefold() and _taken(new):
        raise ValueError("já existe uma jornada com esse nome")
    folder.rename(root() / new)
    return new


def remove(name) -> None:
    """Move the journey to jornadas-excluidas, where it can still be recovered by hand."""
    folder = path(name)
    trash = progress.folder() / "jornadas-excluidas"
    trash.mkdir(parents=True, exist_ok=True)
    folder.rename(trash / f"{folder.name} {datetime.now():%Y-%m-%d %H%M%S%f}")


# ---------- export and import ----------
def export(name) -> bytes:
    """A zip with every file of the journey, except the earlier versions."""
    folder = path(name)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for file in sorted(folder.iterdir()):
            if file.is_file() and file.suffix != ".tmp":
                z.write(file, f"{folder.name}/{file.name}")
    return out.getvalue()


def import_zip(content: bytes, name: str) -> str:
    """Create a journey from an exported file. ValueError when it isn't one."""
    files = {}
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            for entry in z.infolist():
                file = entry.filename.rsplit("/", 1)[-1]
                if file not in FILES:
                    continue
                if entry.file_size > MAX_FILE:
                    raise ValueError("esse arquivo é grande demais para ser uma jornada")
                files[file] = z.read(entry)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as e:
        raise ValueError("esse arquivo não é uma jornada exportada") from e
    try:
        valid = isinstance(json.loads(files[JOURNEY_FILE]), dict)
    except (KeyError, ValueError):
        valid = False
    if not valid:
        raise ValueError("esse arquivo não é uma jornada exportada")
    name = _free_name(clean_name(name))
    _fill(name, lambda folder: [(folder / f).write_bytes(data) for f, data in files.items()])
    return name


def _fill(name: str, write) -> None:
    """Make the folder aside and rename it, so half a journey never shows up."""
    aside = root() / f".{name}"
    shutil.rmtree(aside, ignore_errors=True)
    aside.mkdir(parents=True)
    write(aside)
    aside.rename(root() / name)


# ---------- from versions with a single journey ----------
def migrate() -> None:
    """Copy the only journey earlier versions had into its own folder, once.

    The originals stay where they are, so an earlier version still finds them.
    """
    if root().exists():
        return
    frozen = getattr(sys, "frozen", False)
    plans = (Path(sys.executable).resolve().parent if frozen else Path.cwd()) / "planos"
    found = [folder / f for folder in (plans, progress.folder()) for f in sorted(FILES)]
    found = [p for p in found if p.is_file()]
    if any(p.name in (JOURNEY_FILE, "metas.json", EMPIRE_FILE) for p in found):
        _fill(DEFAULT, lambda folder: [shutil.copy2(p, folder / p.name) for p in found])
    else:
        root().mkdir(parents=True, exist_ok=True)
