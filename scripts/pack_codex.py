"""Pack the item names, recipes and NPC prices that the program has already read from bdocodex
into data/codex.json.gz, so that a new installation doesn't depend on the site.

    python scripts/pack_codex.py        # after using the program from this folder
"""

import gzip
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "src/bdo_empire/data"
PARTS = {"catalog": "catalog_pt.json", "recipes": "codex_recipes.json", "npc": "npc_prices.json"}


def main() -> None:
    parts = {k: json.loads((DATA / f).read_text(encoding="utf-8")) for k, f in PARTS.items()}
    text = json.dumps(parts, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (DATA / "codex.json.gz").write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print({k: len(v) for k, v in parts.items()}, (DATA / "codex.json.gz").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
