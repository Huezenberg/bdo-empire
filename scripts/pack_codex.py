"""Ship a published base with the program, so that a new installation already has its items.

    python scripts/pack_codex.py base-XXXXXXXXXXXX.json.gz

Rewrites data/codex.json.gz and web/culinaria/receitas.js. The file comes from the release
"base-de-itens" on GitHub (see scripts/coletar_base.py).
"""

import gzip
import json
import sys
from pathlib import Path

from bdo_empire import item_base

SOURCE = Path(__file__).resolve().parent.parent / "src/bdo_empire"


def main(path: str) -> None:
    base = item_base.check_contents(item_base._read(Path(path)))
    codex = {
        "gerada": base["gerada"],
        "catalog": base["itens"],
        "recipes": {"recipes": base["receitas"], "names": base["nomes"]},
        "npc": base["npc"],
    }
    text = json.dumps(codex, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (SOURCE / "data/codex.json.gz").write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    (SOURCE / "web/culinaria/receitas.js").write_bytes(item_base.calculator_file(base, base["gerada"]))


if __name__ == "__main__":
    main(sys.argv[1])
