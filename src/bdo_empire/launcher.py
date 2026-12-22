# launcher.py
"""Entry point of the portable Windows build (one .exe for every tool).

    BDO Empire.exe                         -> the app's window (Meu personagem, Workerman, guide)
    BDO Empire.exe jornada                 -> guided journey (goals -> optimizer -> Workerman)
    BDO Empire.exe otimizador              -> the original Empire Optimizer window
    bdo-empire.exe craft_goals metas.json goals.json [--refresh]
    bdo-empire.exe trade_crates rank --level 91 --region sa [--out ranking.json]
    bdo-empire.exe selftest                -> checks the build and exits
    bdo-empire.exe teste-janela [log]      -> opens the real window, checks every screen and exits
"""

import multiprocessing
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
    from bdo_empire import app, character  # noqa: F401
    from bdo_empire.workerman_server import web_dir

    for page in ("index.html", "app.css", "app.js"):
        assert (web_dir() / page).is_file(), f"page missing: {page}"
    if app.has_webview2():
        import clr  # noqa: F401
        import webview  # noqa: F401
    model = highspy.Highs()
    model.setOptionValue("output_flag", False)
    x = model.addVariable(lb=0, ub=1)
    model.maximize(x)
    print(f"selftest ok: data at {data}")


def run() -> None:
    # Required for the multiprocessing pool (node value generation) in a frozen Windows exe.
    multiprocessing.freeze_support()
    import os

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
        from bdo_empire.wizard import selftest as wizard_selftest

        sys.exit(wizard_selftest())
    elif command in ("-h", "--help", "help"):
        print(__doc__)
    elif command == "teste-janela":
        from bdo_empire.app import window_test

        sys.exit(window_test(sys.argv[2] if len(sys.argv) > 2 else None))
    elif command == "jornada":
        from bdo_empire.wizard import main

        main()
    else:
        from bdo_empire.app import main

        main()


if __name__ == "__main__":
    run()
