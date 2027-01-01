# data_store.py

import importlib.resources
import json
import sys
from functools import cache
from pathlib import Path
from urllib import request
from urllib.error import URLError

from loguru import logger
from urllib3.exceptions import HTTPError

PORTABLE_DATA_DIR = "bdo-empire-data"
# only the program brings these, and a new version may bring them changed
SHIPPED = (
    "codex.json.gz", "receitas_extras.json", "cultivos.json", "nodes_pt.json", "npcs_pt.json",
    "skills_pt.json",
)  # fmt: skip


@cache
def _portable_data_path() -> Path:
    """Data folder next to the frozen executable, seeded from the bundled copy on first run.

    Keeps the portable build self-contained: everything it downloads or caches lives in
    one folder beside the .exe, so deleting the .exe and that folder removes it all.
    """
    import filecmp
    import shutil

    target = Path(sys.executable).resolve().parent / PORTABLE_DATA_DIR
    bundled = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "bdo_empire" / "data"
    if not target.is_dir():
        if bundled.is_dir():
            shutil.copytree(bundled, target)
        else:
            target.mkdir(parents=True)
    elif bundled.is_dir():
        # a newer version may bundle files the existing folder lacks, or has from an older one
        for src in bundled.rglob("*"):
            dst = target / src.relative_to(bundled)
            if src.is_file() and (
                not dst.exists() or (src.name in SHIPPED and not filecmp.cmp(src, dst, shallow=False))
            ):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    return target


def path() -> Path:
    if getattr(sys, "frozen", False):
        return _portable_data_path()
    with importlib.resources.as_file(importlib.resources.files().joinpath("data")) as path:
        return path


def is_file(filename: str) -> bool:
    return path().joinpath(filename).is_file()


def read_text(filename: str) -> str:
    return path().joinpath(filename).read_text(encoding="utf-8")


def read_strings_csv(filename: str) -> dict:
    import csv

    filepath = path().joinpath(filename)
    with open(filepath, "r", encoding="UTF-8") as f:
        records = {int(entry["Param0"]): entry["String"] for entry in csv.DictReader(f)}
    return records


def read_json(filename: str) -> dict:
    content = read_text(filename)

    def convert_keys_to_int(obj_pairs):
        new_dict = {}
        for k, v in obj_pairs:
            try:
                new_dict[int(k)] = v
            except ValueError:
                new_dict[k] = v  # Keep as string if not convertible to int
        return new_dict

    return json.loads(content, object_pairs_hook=convert_keys_to_int)


@cache
def codex(part: str) -> dict:
    """What came with the program from bdocodex: "catalog", "recipes" or "npc" (keys are text)."""
    import gzip

    with gzip.open(path().joinpath("codex.json.gz"), "rt", encoding="utf-8") as f:
        return json.load(f)[part]


def write_json(filename: str, data: dict | str) -> None:
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            raise ValueError("Data is a string but not valid JSON")
    with path().joinpath(filename).open("w", encoding="utf-8") as data_file:
        json.dump(data, data_file, indent=4)


def request_content(url: str) -> str | None:
    import ssl

    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    try:
        with request.urlopen(url, context=context) as response:
            return response.read().decode("utf-8")
    except (HTTPError, URLError) as e:
        logger.warning(f"Network error fetching URL {url}: {e}")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Unexpected error fetching content from URL {url}: {e}")
    return None


WORKERMAN_REPO = "Huezenberg/workermanjs"
WORKERMAN_BRANCH = "main"


def download_json(filename: str) -> bool:
    logger.info(f"  fetching content for {filename}")

    base_url = f"https://raw.githubusercontent.com/{WORKERMAN_REPO}/refs/heads/{WORKERMAN_BRANCH}/data"
    if filename in ["plantzone_drops.json", "skills.json"]:
        url = f"{base_url}/manual/{filename}"
    else:
        url = f"{base_url}/{filename}"

    new_content = request_content(url)
    if new_content is None:
        logger.warning(f"    skipping update for {filename} due to fetch failure.")
        return False

    try:
        json.loads(new_content)
    except json.JSONDecodeError:
        logger.warning(f"    fetched content for {filename} is not valid JSON. Write aborted. Continuing...")
        return False

    if is_file(filename):
        existing_content = read_text(filename)
        if existing_content == new_content:
            logger.info(f"    skipping update for {filename} due to no change.")
            return True

    # 5. Log the update and save
    logger.info(f"    updating local file: {filename}")
    write_json(filename, new_content)

    return True


def download_sha() -> str:
    url = f"https://api.github.com/repos/{WORKERMAN_REPO}/branches/{WORKERMAN_BRANCH}"
    content = request_content(url)
    if content is None:
        logger.warning("  Failed to fetch commit hash... continuing.")
        return ""
    json_data = json.loads(content)
    return json_data["commit"]["sha"]


def initialized(last_sha: str, filenames: list[str]) -> bool:
    filename = "git_commit.txt"
    current_sha = read_text(filename) if is_file(filename) else None
    return last_sha == current_sha and all(is_file(f) for f in filenames)
