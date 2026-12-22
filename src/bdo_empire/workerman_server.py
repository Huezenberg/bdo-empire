# workerman_server.py
"""Serves the bundled Workerman site on 127.0.0.1 and opens an empire in it.

The site (a static build of workermanjs plus its data folder) ships inside the app,
so nothing has to be installed. Workerman keeps its settings in the browser's local
storage, which is tied to the address, so the port is fixed when possible.

The same server shows the mission guide at /guia/ and saves its progress to a file.
"""

import http.server
import json
import sys
import threading
import time
import webbrowser
from functools import partial
from pathlib import Path

from bdo_empire import guide_page, progress

PORTS = range(47833, 47843)
PREFIX = "/workerman/"
GUIDE = "/guia/"
MAX_PROGRESS = 5_000_000  # bytes; a finished guide is about 100 KB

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

    def _reply(self, status: int, body: bytes, kind: str):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _own_address(self) -> str:
        return f"127.0.0.1:{self.server.server_address[1]}"

    def _send_guide(self):
        # other sites must not read it through a domain that points to this machine
        if self.headers.get("Host") != self._own_address():
            self.send_error(403)
            return
        try:
            body = guide_page.render()
        except (OSError, ValueError):
            self.send_error(404)
            return
        self._reply(200, body, "text/html")

    def do_POST(self):
        path, _, query = self.path.partition("?")
        if path != GUIDE + "progresso":
            self.send_error(404)
            return
        own = self._own_address()
        if (
            self.headers.get("Host") != own
            or self.headers.get("Origin") != f"http://{own}"
            or self.headers.get("Content-Type") != "application/json"
        ):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 < size <= MAX_PROGRESS:
            self.close_connection = True
            self.send_error(413)
            return
        try:
            rev = progress.save_guide_state(
                json.loads(self.rfile.read(size)),
                self.headers.get("X-Rev", ""),
                force=query == "forcar=1",
            )
        except progress.Conflict:
            self._reply(409, b"{}", "application/json")
        except ValueError:
            self._reply(400, b"{}", "application/json")
        except OSError:
            self._reply(500, b"{}", "application/json")
        else:
            self._reply(200, json.dumps({"rev": rev}).encode(), "application/json")

    def do_GET(self):
        raw = self.path.split("?", 1)[0]
        if raw == GUIDE:
            self._send_guide()
            return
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


def open_guide(imports_dir: Path) -> str:
    """Open the mission guide in the default browser."""
    url = start(imports_dir).removesuffix(PREFIX) + GUIDE
    webbrowser.open(url)
    return url
