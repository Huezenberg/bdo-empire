# workerman_server.py
"""The local server behind the app: its own pages, the bundled Workerman and the guide.

The site (a static build of workermanjs plus its data folder) ships inside the app,
so nothing has to be installed. Workerman keeps its settings in the browser's local
storage, which is tied to the address, so the port is fixed when possible.

    /app/        the app's window: menu, Meu personagem and the frames below
    /api/        what those pages read and save (see _API)
    /workerman/  Workerman, with /workerman/imports/<journey>/ for the empire of each one
    /guia/       the mission guide, whose progress goes to a file

Only pages served from this address may read or change anything: every request to /api/
and /guia/ is checked for it, because any site open in a browser can reach 127.0.0.1.
"""

import base64
import http.server
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections.abc import Callable
from functools import cache, partial
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode

from bdo_empire import character, guide_page, journeys, progress

PORTS = range(47833, 47843)
PREFIX = "/workerman/"
GUIDE = "/guia/"
APP = "/app/"
API = "/api/"
EMPIRE_FILE = journeys.EMPIRE_FILE
MAX_PROGRESS = 5_000_000  # bytes; a finished guide is about 100 KB, its page 500 KB
MAX_JOURNEY = 50_000_000  # bytes, of an exported journey
SCREENS = ("inicio", "personagem", "lucro", "jornada", "workerman", "guia")
# set for the journey's process: the address of the app whose window should show things
APP_ENV = "BDO_EMPIRE_APP"
MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")

_server: http.server.ThreadingHTTPServer | None = None
_journey: subprocess.Popen | None = None
_journey_name: str | None = None
_journey_lock = threading.Lock()
journey_here = False  # the journey's window runs in this same process
# how to show a screen in the app's window; None when this process has no window
show_screen: Callable[[str, str | None], None] | None = None
# asks for a file in the window's own dialog, as (title, extensions) -> path or None
choose_file: Callable[[str, list[str]], Path | None] | None = None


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
    return {
        "app": "BDO Empire",
        "janela": show_screen is not None,
        "jornadas": journeys.all_journeys(),
        "jornada_aberta": journey_open(),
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
    journey = data.get("jornada")
    show_screen(screen or "", journeys.path(journey).name if journey else None)
    return {}


def journey_open() -> str | None:
    """The name of the journey whose window is open."""
    if journey_here:
        return journeys.current()
    return _journey_name if _journey is not None and _journey.poll() is None else None


def open_journey(data: dict) -> dict:
    """Open a journey's window in its own process, one at a time."""
    global _journey, _journey_name
    with _journey_lock:
        name = journeys.path(data.get("nome")).name
        busy = journey_open()
        if busy == name:
            return {"ja_aberta": True}
        if busy:
            raise ValueError(f"feche antes a janela da jornada {busy}")
        frozen = getattr(sys, "frozen", False)
        command = [sys.executable] if frozen else [sys.executable, "-m", "bdo_empire.launcher"]
        env = {
            **os.environ,
            APP_ENV: _root(),
            journeys.ENV: name,
            "PYINSTALLER_RESET_ENVIRONMENT": "1",
        }
        _journey = subprocess.Popen([*command, "jornada"], env=env)
        _journey_name = name
    return {"ja_aberta": False}


def _closed(name) -> str:
    """The name, refused while the journey's window is open and writing to its folder."""
    if name == journey_open():
        raise ValueError("feche a janela desta jornada antes")
    return name


def _rename(data: dict) -> dict:
    with _journey_lock:
        return {"nome": journeys.rename(_closed(data.get("nome")), data.get("novo"))}


def _remove(data: dict) -> dict:
    with _journey_lock:
        journeys.remove(_closed(data.get("nome")))
    return {}


def _choose_file(data: dict) -> dict:
    """The file the player picks, for the pages: WebView2's own picker does not open when
    the program runs as administrator, and this one does."""
    if choose_file is None:
        raise ValueError("esta janela não escolhe arquivos")
    extensions = [str(e) for e in data.get("aceita") or []]
    if any(not re.fullmatch(r"\.[a-z0-9]{1,8}", e) for e in extensions):
        raise ValueError("tipo de arquivo desconhecido")
    chosen = choose_file(str(data.get("titulo") or "Escolha o arquivo"), extensions)
    if chosen is None:
        return {}
    if chosen.stat().st_size > MAX_JOURNEY:
        raise ValueError("esse arquivo é grande demais")
    content = base64.b64encode(chosen.read_bytes()).decode()
    return {"nome": chosen.name, "conteudo": content}


_API: dict[tuple[str, str], Callable] = {
    ("GET", "estado"): _state,
    ("GET", "personagem"): lambda _d: {
        **_profile(character.load()),
        "opcoes": character.options(),
    },
    ("POST", "personagem"): lambda d: _profile(character.save(d)),
    ("POST", "jornada"): open_journey,
    ("POST", "jornada-criar"): lambda d: {"nome": journeys.create(d.get("nome"))},
    ("POST", "jornada-renomear"): _rename,
    ("POST", "jornada-excluir"): _remove,
    ("POST", "escolher-arquivo"): _choose_file,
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
        if path.startswith(PREFIX + "imports/"):
            name, _, file = unquote(path[len(PREFIX + "imports/") :]).partition("/")
            try:
                return str(journeys.path(name) / (EMPIRE_FILE if file == EMPIRE_FILE else "-"))
            except ValueError:
                return str(journeys.root() / "-")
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

    def _body(self, limit: int = MAX_PROGRESS) -> bytes | None:
        """The posted bytes, or None after answering that the size is not acceptable."""
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 < size <= limit:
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

    def _receive(self, kind: str, limit: int, save: Callable[[bytes], dict | None]):
        """Hand a posted file to `save` and answer with what it returns."""
        if not self._from_here(kind):
            self.send_error(403)
            return
        body = self._body(limit)
        if body is None:
            return
        try:
            self._json(200, save(body) or {})
        except ValueError as e:
            self._json(400, {"erro": str(e)})
        except OSError as e:
            self._json(500, {"erro": str(e)})

    def _import_journey(self, body: bytes) -> dict:
        name = unquote(self.headers.get("X-Nome", "")).removesuffix(".zip")
        return {"nome": journeys.import_zip(body, name)}

    def _export_journey(self, query: str):
        if not self._from_here():
            self.send_error(403)
            return
        try:
            name = parse_qs(query).get("nome", [""])[0]
            body = journeys.export(name)
        except (OSError, ValueError):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Content-Disposition", f"attachment; filename*=UTF-8''{quote(name + '.zip')}"
        )
        self.end_headers()
        self.wfile.write(body)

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
            self._receive("text/html", MAX_PROGRESS, progress.install_guide_page)
        elif path == API + "jornada-importar":
            self._receive("application/zip", MAX_JOURNEY, self._import_journey)
        elif path.startswith(API):
            self._call_api(path[len(API) :])
        else:
            self.send_error(404)

    def do_GET(self):
        raw, _, query = self.path.partition("?")
        if raw == GUIDE:
            self._send_guide()
            return
        if raw == API + "jornada-exportar":
            self._export_journey(query)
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


def start() -> str:
    """Start (once) and return Workerman's address; app_url() has the app's."""
    global _server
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


def _show_in_app(screen: str, journey: str | None = None) -> bool:
    root = os.environ.get(APP_ENV)
    return bool(root) and post(root, "mostrar", {"tela": screen, "jornada": journey})


def open_empire(journey: str) -> str:
    """Show a journey's empire in the app's Workerman, or in the browser when there is none."""
    if _show_in_app("workerman", journey):
        return "na janela do BDO Empire"
    file = f"imports/{quote(journey)}/{EMPIRE_FILE}"
    base = start()
    webbrowser.open(f"{base}?{urlencode({'import': file, 't': int(time.time())})}")
    return f"no navegador: {base}"


def open_guide() -> str:
    """Show the mission guide in the app's window, or in the browser when there is none."""
    if _show_in_app("guia"):
        return "na janela do BDO Empire"
    webbrowser.open(start().removesuffix(PREFIX) + GUIDE)
    return "no navegador"
