# launcher.py
"""Entry point of the portable Windows build (one .exe for every tool).

    BDO Empire.exe                         -> the app's window, with everything in it
    BDO Empire.exe otimizar-jornada ...    -> the optimizer, run hidden by the app (optimize_job.py)
    BDO Empire.exe otimizador              -> the original Empire Optimizer window
    bdo-empire.exe craft_goals metas.json goals.json [--refresh]
    bdo-empire.exe trade_crates rank --level 91 --region sa [--out ranking.json]
    bdo-empire.exe selftest                -> checks the build and exits
    bdo-empire.exe teste-janela [log]      -> opens the real window, checks every screen and exits
"""

import multiprocessing
import os
import sys


def selftest() -> None:
    import tkinter  # noqa: F401

    import customtkinter  # noqa: F401
    import highspy

    import bdo_empire.data_store as ds
    from bdo_empire import craft_goals, main, trade_crates  # noqa: F401

    data = ds.path()
    assert data.is_dir(), f"data folder missing: {data}"
    assert ds.is_file("plantzone_drops.json"), "bundled plantzone_drops.json missing"
    for name in ("nodes_pt", "npcs_pt", "skills_pt", "cultivos", "calculated_prices", "receitas_extras"):
        assert ds.is_file(f"{name}.json"), f"bundled {name}.json missing"
    from bdo_empire import app, character, journey_plan, optimize_job, report_page  # noqa: F401
    from bdo_empire.deco import assets_dir
    from bdo_empire.workerman_server import web_dir

    for page in (
        "index.html",
        "app.css",
        "app.js",
        "jornada.js",
        "armazens.js",
        "utilidades.js",
        "inicio.js",
        "culinaria/index.html",
        "culinaria/receitas.js",
    ):
        assert (web_dir() / page).is_file(), f"page missing: {page}"
    assert (assets_dir() / "guia.html").is_file(), "guide template missing"
    from bdo_empire.wizard_data import SHIPPED_ICONS

    assert (SHIPPED_ICONS / "821489.webp").is_file(), "shipped icons missing"
    from PIL import features

    assert features.check("webp"), "no WebP support for the icons"
    if app.has_webview2():
        import clr  # noqa: F401
        import webview  # noqa: F401
    from bdo_empire.search import processor

    assert processor.LIBRARY.is_file(), "the search is missing"
    processor.ctypes.CDLL(str(processor.LIBRARY))
    model = highspy.Highs()
    model.setOptionValue("output_flag", False)
    x = model.addVariable(lb=0, ub=1)
    model.maximize(x)
    print(f"selftest ok: data at {data}")


def run() -> None:
    # Required for the multiprocessing pool (node value generation) in a frozen Windows exe.
    multiprocessing.freeze_support()

    # windowed build: no console, so print() would fail on None streams
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "craft_goals":
        from bdo_empire.craft_goals import main

        main(sys.argv[2:])
    elif command == "trade_crates":
        from bdo_empire.trade_crates import main

        main(sys.argv[2:])
    elif command == "otimizador":
        from bdo_empire.main import main

        main()
    elif command == "selftest":
        selftest()
    elif command in ("-h", "--help", "help"):
        print(__doc__)
    elif command == "teste-janela":
        from bdo_empire.app import window_test

        sys.exit(window_test(sys.argv[2] if len(sys.argv) > 2 else None))
    elif command == "otimizar-jornada":
        import json
        from pathlib import Path

        from bdo_empire.optimize_job import run as optimize

        # everything is saved; a search still winding down must not hold or break the exit
        os._exit(optimize(Path(sys.argv[2]), json.loads(sys.argv[3])))
    else:
        from bdo_empire.app import main

        main()


if __name__ == "__main__":
    run()
