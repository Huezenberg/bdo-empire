# workerman_server.py
"""The local server behind the app: its own pages, the bundled Workerman and the guide.

The site (a static build of workermanjs plus its data folder) ships inside the app,
so nothing has to be installed. Workerman keeps its settings in the browser's local
storage, which is tied to the address, so the port is fixed when possible.

    /app/        the app's window: menu, Meu personagem and the frames below
    /api/        what those pages read and save (see _API)
    /workerman/  Workerman, with /workerman/imports/ for the empires in the plans folder
    /guia/       the mission guide, whose progress goes to a file

Only pages served from this address may read or change anything: every request to /api/
and /guia/ is checked for it, because any site open in a browser can reach 127.0.0.1.
"""

import http.server
import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections.abc import Callable
from functools import cache, partial
from pathlib import Path

from bdo_empire import character, guide_page, progress

PORTS = range(47833, 47843)
PREFIX = "/workerman/"
GUIDE = "/guia/"
APP = "/app/"
API = "/api/"
EMPIRE_FILE = "optimized_empire.json"
MAX_PROGRESS = 5_000_000  # bytes; a finished guide is about 100 KB, its page 500 KB
SCREENS = ("personagem", "jornada", "workerman", "guia")
# set for the journey's process: the address of the app whose window should show things
APP_ENV = "BDO_EMPIRE_APP"
MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")

_server: http.server.ThreadingHTTPServer | None = None
_imports: Path | None = None
_journey: subprocess.Popen | None = None
_journey_lock = threading.Lock()
journey_here = False  # the journey's window runs in this same process
# how to show a screen in the app's window; None when this process has no window
show_screen: Callable[[str, bool], None] | None = None


def site_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for candidate in (
        base / "bdo_empire" / "workerman",
        Path(__file__).resolve().parent / "workerman",
    ):
        if (candidate / "index.html").is_file():
            return candidate
    raise FileNotFoundError("o Workerman embutido não foi encontrado nesta instalação")


def web_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "bdo_empire" / "web"


# ---------- /api/ ----------
def _state(_data) -> dict:
    empire = _imports / EMPIRE_FILE if _imports else None
    made = empire.stat().st_mtime if empire and empire.is_file() else None
    return {
        "app": "BDO Empire",
        "janela": show_screen is not None,
        "jornada": progress.journey_summary(),
        "jornada_aberta": journey_open(),
        "imperio": made and time.strftime("%d/%m/%Y %H:%M", time.localtime(made)),
        "guia": progress.guide_file().is_file(),
    }


def _profile(profile: dict | None) -> dict:
    data = profile or character.empty()
    return {
        "salvo": profile is not None,
        "personagem": data,
        "recebe": character.market_kept(data),
        "limite_peso": character.weight_limit(data),
    }


def _show(data: dict) -> dict:
    screen = data.get("tela")
    if show_screen is None or (screen is not None and screen not in SCREENS):
        raise ValueError("tela desconhecida")
    show_screen(screen or "", data.get("importar") is True)
    return {}


def journey_open() -> bool:
    return journey_here or (_journey is not None and _journey.poll() is None)


def open_journey(_data=None) -> dict:
    """Start the journey's window in its own process, once."""
    global _journey
    with _journey_lock:
        if journey_open():
            return {"ja_aberta": True}
        frozen = getattr(sys, "frozen", False)
        command = [sys.executable] if frozen else [sys.executable, "-m", "bdo_empire.launcher"]
        env = {
            **os.environ,
            APP_ENV: _root(),
            "PYINSTALLER_RESET_ENVIRONMENT": "1",
        }
        _journey = subprocess.Popen([*command, "jornada"], env=env)
    return {"ja_aberta": False}


_API: dict[tuple[str, str], Callable] = {
    ("GET", "estado"): _state,
    ("GET", "personagem"): lambda _d: {
        **_profile(character.load()),
        "opcoes": character.options(),
    },
    ("POST", "personagem"): lambda d: _profile(character.save(d)),
    ("POST", "jornada"): open_journey,
    ("POST", "mostrar"): _show,
}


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
        if path.startswith(APP):
            name = path[len(APP) :] or "index.html"
            if name.startswith("fonts/"):
                return str(web_dir().parent / "assets" / "fonts" / Path(name).name)
            return str(web_dir() / Path(name).name)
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

    def _from_here(self, posting: str | None = None) -> bool:
        """Whether the request comes from a page of this server.

        The Host check stops other sites that reach this machine through a domain name;
        a POST must also carry our Origin and the content type `posting`.
        """
        own = self._own_address()
        if self.headers.get("Host") != own:
            return False
        return posting is None or (
            self.headers.get("Origin") == f"http://{own}"
            and self.headers.get("Content-Type") == posting
        )

    def _body(self) -> bytes | None:
        """The posted bytes, or None after answering that the size is not acceptable."""
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 < size <= MAX_PROGRESS:
            self.close_connection = True
            self.send_error(413)
            return None
        return self.rfile.read(size)

    def _json(self, status: int, data: dict):
        self._reply(
            status, json.dumps(data, ensure_ascii=False).encode(), "application/json"
        )

    def _send_guide(self):
        if not self._from_here():
            self.send_error(403)
            return
        try:
            body = guide_page.render()
        except (OSError, ValueError):
            self.send_error(404)
            return
        self._reply(200, body, "text/html")

    def _save_guide_progress(self, force: bool):
        if not self._from_here("application/json"):
            self.send_error(403)
            return
        body = self._body()
        if body is None:
            return
        try:
            rev = progress.save_guide_state(
                json.loads(body), self.headers.get("X-Rev", ""), force=force
            )
        except progress.Conflict:
            self._json(409, {})
        except ValueError:
            self._json(400, {})
        except OSError:
            self._json(500, {})
        else:
            self._json(200, {"rev": rev})

    def _install_guide(self):
        if not self._from_here("text/html"):
            self.send_error(403)
            return
        body = self._body()
        if body is None:
            return
        try:
            progress.install_guide_page(body)
        except ValueError as e:
            self._json(400, {"erro": str(e)})
        except OSError as e:
            self._json(500, {"erro": str(e)})
        else:
            self._json(200, {})

    def _call_api(self, name: str):
        action = _API.get((self.command, name))
        if action is None:
            self.send_error(404)
            return
        posting = self.command == "POST"
        if not self._from_here("application/json" if posting else None):
            self.send_error(403)
            return
        body = self._body() if posting else b"{}"
        if body is None:
            return
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("formato desconhecido")
            self._json(200, action(data))
        except character.Invalid as e:
            self._json(400, {"erros": e.errors})
        except ValueError as e:
            self._json(400, {"erro": str(e)})
        except OSError as e:
            self._json(500, {"erro": str(e)})

    def _send_portrait(self, name: str):
        """Blight in a given mood, or the app's logo, drawn on request."""
        image = _portrait(name)
        if image is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(image)))
        self.end_headers()
        self.wfile.write(image)

    def do_POST(self):
        path, _, query = self.path.partition("?")
        if path == GUIDE + "progresso":
            self._save_guide_progress(query == "forcar=1")
        elif path == API + "guia":
            self._install_guide()
        elif path.startswith(API):
            self._call_api(path[len(API) :])
        else:
            self.send_error(404)

    def do_GET(self):
        raw = self.path.split("?", 1)[0]
        if raw == GUIDE:
            self._send_guide()
            return
        if raw.startswith(API):
            self._call_api(raw[len(API) :])
            return
        if raw.startswith(APP + "arte/"):
            self._send_portrait(raw[len(APP + "arte/") :])
            return
        if raw in ("/", "/workerman"):
            self.send_response(302)
            self.send_header("Location", APP if raw == "/" else PREFIX)
            self.end_headers()
            return
        if raw.startswith(APP):
            super().do_GET()
            return
        if not raw.startswith(PREFIX):
            self.send_error(404)
            return
        target = Path(self.translate_path(self.path))
        if not target.exists() and "." not in Path(raw).name:
            # client-side routes (/workerman/settings...) all load the app
            self.path = PREFIX + "index.html"
        super().do_GET()


@cache
def _portrait(name: str) -> bytes | None:
    if name == "logo.png":
        from bdo_empire.logo import render as render_logo

        image = render_logo(96)
    elif name.removesuffix(".png") in MOODS:
        from bdo_empire.deco import medallion

        image = medallion(name.removesuffix(".png"), 264, 304)
    else:
        return None
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


_Handler.extensions_map = {
    **http.server.SimpleHTTPRequestHandler.extensions_map,
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".wasm": "application/wasm",
    ".json": "application/json",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ttf": "font/ttf",
}


def _root() -> str:
    return f"http://127.0.0.1:{_server.server_address[1]}" if _server else ""


def start(imports_dir: Path) -> str:
    """Start (once) and return Workerman's address; app_url() has the app's."""
    global _server, _imports
    _imports = Path(imports_dir)
    if _server is not None:
        return _root() + PREFIX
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
    return _root() + PREFIX


def app_url() -> str:
    return _root() + APP


def post(root: str, action: str, data: dict) -> bool:
    """Call another BDO Empire process on this computer. False when it didn't obey."""
    request = urllib.request.Request(
        f"{root}{API}{action}",
        json.dumps(data).encode(),
        {"Content-Type": "application/json", "Origin": root},
    )
    try:
        with _direct.open(request, timeout=5) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def find_app() -> str | None:
    """The address of a BDO Empire window that is already open."""
    for port in PORTS:
        root = f"http://127.0.0.1:{port}"
        try:
            with _direct.open(f"{root}{API}estado", timeout=1) as response:
                state = json.load(response)
        except (OSError, ValueError):
            continue
        if isinstance(state, dict) and state.get("app") == "BDO Empire" and state.get("janela"):
            return root
    return None


# never through the system's proxy: these calls stay on this computer
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _show_in_app(screen: str, load_empire: bool = False) -> bool:
    root = os.environ.get(APP_ENV)
    return bool(root) and post(root, "mostrar", {"tela": screen, "importar": load_empire})


def open_empire(empire_file: Path | None) -> str:
    """Show Workerman in the app's window, or in the browser when there is none."""
    have = empire_file is not None and empire_file.is_file()
    if _show_in_app("workerman", have):
        return "na janela do BDO Empire"
    base = start(empire_file.parent if empire_file else Path.cwd())
    webbrowser.open(base + (import_query(empire_file.name) if have else ""))
    return f"no navegador: {base}"


def import_query(name: str) -> str:
    return f"?import=imports/{name}&t={int(time.time())}"


def open_guide(imports_dir: Path) -> str:
    """Show the mission guide in the app's window, or in the browser when there is none."""
    if _show_in_app("guia"):
        return "na janela do BDO Empire"
    url = start(imports_dir).removesuffix(PREFIX) + GUIDE
    webbrowser.open(url)
    return "no navegador"
