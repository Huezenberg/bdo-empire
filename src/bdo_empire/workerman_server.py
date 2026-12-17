# workerman_server.py
"""Serves the bundled Workerman site on 127.0.0.1 and opens an empire in it.

The site (a static build of workermanjs plus its data folder) ships inside the app,
so nothing has to be installed. Workerman keeps its settings in the browser's local
storage, which is tied to the address, so the port is fixed when possible.
"""

import http.server
import sys
import threading
import time
import webbrowser
from functools import partial
from pathlib import Path

PORTS = range(47833, 47843)
PREFIX = "/workerman/"

_server: http.server.ThreadingHTTPServer | None = None
_imports: Path | None = None


def site_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for candidate in (
        base / "bdo_empire" / "workerman",
        Path(__file__).resolve().parent / "workerman",
    ):
        if (candidate / "index.html").is_file():
            return candidate
    raise FileNotFoundError("o Workerman embutido não foi encontrado nesta instalação")


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def translate_path(self, path):
        path = path.split("?", 1)[0].split("#", 1)[0]
        if path.startswith(PREFIX + "imports/") and _imports is not None:
            name = Path(path[len(PREFIX + "imports/") :]).name
            return str(_imports / name)
        if path.startswith(PREFIX):
            path = "/" + path[len(PREFIX) :]
        return super().translate_path(path)

    def do_GET(self):
        raw = self.path.split("?", 1)[0]
        if raw in ("/", "/workerman"):
            self.send_response(302)
            self.send_header("Location", PREFIX)
            self.end_headers()
            return
        if not raw.startswith(PREFIX):
            self.send_error(404)
            return
        target = Path(self.translate_path(self.path))
        if not target.exists() and "." not in Path(raw).name:
            # client-side routes (/workerman/settings...) all load the app
            self.path = PREFIX + "index.html"
        super().do_GET()


_Handler.extensions_map = {
    **http.server.SimpleHTTPRequestHandler.extensions_map,
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".wasm": "application/wasm",
    ".json": "application/json",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


def start(imports_dir: Path) -> str:
    """Start (once) and return the base URL."""
    global _server, _imports
    _imports = Path(imports_dir)
    if _server is not None:
        return f"http://127.0.0.1:{_server.server_address[1]}{PREFIX}"
    handler = partial(_Handler, directory=str(site_dir()))
    last_error: OSError | None = None
    for port in PORTS:
        try:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
            break
        except OSError as e:
            last_error = e
    else:
        raise OSError(f"nenhuma porta livre para o Workerman ({last_error})")
    _server.daemon_threads = True
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_server.server_address[1]}{PREFIX}"


def open_empire(empire_file: Path | None) -> str:
    """Open Workerman in the default browser, importing empire_file when given."""
    base = start(empire_file.parent if empire_file else Path.cwd())
    url = base
    if empire_file and empire_file.is_file():
        url += f"?import=imports/{empire_file.name}&t={int(time.time())}"
    webbrowser.open(url)
    return base
