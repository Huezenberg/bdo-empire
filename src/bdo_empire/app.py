# app.py
"""The app's window: one frame with a menu around every screen, served by workerman_server.

It is drawn by WebView2, the Chromium that comes with Windows, so nothing has to be bundled
and there are no tabs or address bar. Without WebView2 (some Windows 10 machines, or the
portable build there) the same pages open in the browser and the journey's window keeps
the program running.
"""

import json
import os
import sys
import time
from pathlib import Path

from bdo_empire import data_store as ds
from bdo_empire import workerman_server

TITLE = "BDO Empire"
GROUND = "#0c0b09"  # deco.INK: no white flash while the first page loads
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def has_webview2() -> bool:
    """Whether the WebView2 runtime is installed, as Microsoft documents the check."""
    if sys.platform != "win32":
        return False
    import winreg

    for root, key in (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{WEBVIEW2}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{WEBVIEW2}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\{WEBVIEW2}"),
    ):
        try:
            with winreg.OpenKey(root, key) as handle:
                version = winreg.QueryValueEx(handle, "pv")[0]
        except OSError:
            continue
        if version and version != "0.0.0.0":  # noqa: S104 - a version, not an address
            return True
    return False


def storage_dir() -> Path:
    """Where the window keeps what a browser would, such as Workerman's settings."""
    custom = os.environ.get("BDO_EMPIRE_PROGRESSO")
    if custom:
        return Path(custom) / "janela"
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".cache") / "BDO Empire" / "janela"


def _create_window(url: str):
    import ctypes

    import webview

    # own taskbar identity, so Windows shows our icon and groups our windows
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Huezenberg.BDOEmpire")
    webview.settings["ALLOW_DOWNLOADS"] = True  # the exports of Workerman and of the guide
    window = webview.create_window(
        TITLE,
        url,
        width=1320,
        height=880,
        min_size=(980, 640),
        background_color=GROUND,
        text_select=True,
    )

    def show(screen: str, load_empire: bool):
        window.restore()
        window.show()
        if screen:
            window.evaluate_js(f"BDO.mostrar({json.dumps(screen)}, {json.dumps(load_empire)})")

    workerman_server.show_screen = show
    return window


def _run_window(work=None) -> None:
    import webview

    storage = storage_dir()
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(work, gui="edgechromium", private_mode=False, storage_path=str(storage))


def main() -> None:
    running = workerman_server.find_app()
    if running and workerman_server.post(running, "mostrar", {}):
        return
    workerman_server.start(ds.plans_dir())
    url = workerman_server.app_url()
    if has_webview2():
        _create_window(url)
        _run_window()
        return
    import webbrowser

    from bdo_empire.wizard import main as journey

    workerman_server.journey_here = True
    webbrowser.open(url)
    journey()


def window_test(log: str | None = None) -> int:
    """Open the real window, visit every screen and return 0 when all of them work."""
    if not has_webview2():
        print("WebView2 não está instalado")
        return 2
    workerman_server.start(ds.plans_dir())
    window = _create_window(workerman_server.app_url())
    notes: list[str] = []

    def wait(what: str, script: str, seconds: float = 60) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if window.evaluate_js(script):
                    notes.append(f"ok: {what}")
                    return
            except Exception as e:  # noqa: BLE001 - the page may still be loading
                notes.append(f"{what}: {e}")
            time.sleep(0.5)
        raise TimeoutError(what)

    def work():
        frame = "document.querySelector('#tela-workerman iframe')"
        try:
            wait("Meu personagem", "!!document.querySelector('#campos input')")
            workerman_server.show_screen("jornada", False)
            wait("Jornada", "!document.querySelector('#tela-jornada').hidden")
            workerman_server.show_screen("workerman", False)
            wait(
                "Workerman",
                f"{frame}.contentDocument.querySelector('#app').children.length > 0",
            )
            workerman_server.show_screen("guia", False)
            wait("Guia", "!document.querySelector('#tela-guia').hidden")
            notes.append("fim")
        except Exception as e:  # noqa: BLE001 - reported below
            notes.append(f"falhou: {type(e).__name__}: {e}")
        window.destroy()

    _run_window(work)
    if log:
        Path(log).write_text("\n".join(notes), encoding="utf-8")
    return 0 if notes and notes[-1] == "fim" else 1


if __name__ == "__main__":
    main()
