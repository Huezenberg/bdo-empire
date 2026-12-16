# launcher.py
"""Entry point of the portable Windows build (one .exe for every tool).

    bdo-empire.exe                         -> Empire Optimizer window
    bdo-empire.exe craft_goals metas.json goals.json [--refresh]
    bdo-empire.exe trade_crates rank --level 91 --region sa [--out ranking.json]
    bdo-empire.exe wizard                  -> Assistente de Metas window
    bdo-empire.exe selftest                -> checks the build and exits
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
    model = highspy.Highs()
    model.setOptionValue("output_flag", False)
    x = model.addVariable(lb=0, ub=1)
    model.maximize(x)
    print(f"selftest ok: data at {data}")


def run() -> None:
    # Required for the multiprocessing pool (node value generation) in a frozen Windows exe.
    multiprocessing.freeze_support()
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "craft_goals":
        from bdo_empire.craft_goals import main

        main(sys.argv[2:])
    elif command == "trade_crates":
        from bdo_empire.trade_crates import main

        main(sys.argv[2:])
    elif command == "wizard":
        from bdo_empire.wizard import main

        main()
    elif command == "selftest":
        selftest()
    elif command in ("-h", "--help", "help"):
        print(__doc__)
    else:
        from bdo_empire.main import main

        main()


if __name__ == "__main__":
    run()
