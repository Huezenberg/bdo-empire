# workerman_server.py
"""The local server behind the app: its own pages, the bundled Workerman and the guide.

The site (a static build of workermanjs plus its data folder) ships inside the app,
so nothing has to be installed. Workerman keeps its settings in the browser's local
storage, which is tied to the address, so the port is fixed when possible.

    /app/        the app's window: menu, every screen of its own and the frames below
    /api/        what those pages read and save (see _API)
    /icone/      item icons, downloaded once
    /workerman/  Workerman, with /workerman/imports/<journey>/ for the empire of each one
    /guia/       the player's own mission guide, and /guia/<journey>/ the one made from it
    /relatorio/  the report of each journey
    /culinaria/  the cooking cycles calculator, filled in from Meu personagem

Only pages served from this address may read or change anything: every request that shows
or saves something of the player is checked for it, because any site open in a browser can
reach 127.0.0.1.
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
import urllib.request
from collections.abc import Callable
from functools import cache, partial
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

from bdo_empire import (
    character,
    fences,
    guide_build,
    guide_page,
    item_base,
    journey_plan,
    journeys,
    optimize_job,
    progress,
    report_page,
    shopping,
    updates,
    warehouses,
)

PORTS = range(47833, 47843)
PREFIX = "/workerman/"
GUIDE = "/guia/"
APP = "/app/"
API = "/api/"
ICONS = "/icone/"
REPORT = "/relatorio/"
COOKING = "/culinaria/"
EMPIRE_FILE = journeys.EMPIRE_FILE
MAX_PROGRESS = 5_000_000  # bytes; a finished guide is about 100 KB, its page 500 KB
MAX_JOURNEY = 50_000_000  # bytes, of an exported journey
SCREENS = (
    "inicio", "personagem", "jornada", "cercas", "workerman", "guia", "lucro", "compras", "culinaria", "base",
)  # fmt: skip
MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")

_server: http.server.ThreadingHTTPServer | None = None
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
        "janela": choose_file is not None,
        "jornadas": [
            {**j, "guia": (journeys.root() / j["nome"] / f"{guide_build.DATA}.json").is_file()}
            for j in journeys.all_journeys()
        ],
        "calculando": optimize_job.running(),
        "guia": progress.guide_file().is_file(),
    }


def _profile(profile: dict | None) -> dict:
    data = profile or character.empty()
    return {
        "salvo": profile is not None,
        "personagem": data,
        "recebe": character.market_kept(data),
        "limite_peso": character.weight_limit(data),
        "faltam": character.missing(data),
    }


def _show(data: dict) -> dict:
    screen = data.get("tela")
    if show_screen is None or (screen is not None and screen not in SCREENS):
        raise ValueError("tela desconhecida")
    journey = data.get("jornada")
    show_screen(screen or "", journeys.path(journey).name if journey else None)
    return {}


def _closed(name) -> str:
    """The name, refused while the optimizer writes to the journey's folder."""
    if name == optimize_job.running():
        raise ValueError("espere o cálculo desta jornada terminar")
    return name


def _rename(data: dict) -> dict:
    return {"nome": journeys.rename(_closed(data.get("nome")), data.get("novo"))}


def _remove(data: dict) -> dict:
    journeys.remove(_closed(data.get("nome")))
    return {}


def _folder(data: dict) -> Path:
    return journeys.path(data.get("nome"))


def _crates(data: dict) -> dict:
    level = journey_plan.trade_level(journey_plan.clean(data.get("plano") or {}))
    region = (character.load() or character.empty())["servidor"]
    return {"nivel": level, "caixas": journey_plan.crates(level, region)}


def _optimize(data: dict) -> dict:
    folder = _folder(data)
    journey_plan.save(folder, data.get("plano") or {})
    optimize_job.start(folder)
    return optimize_job.status(folder)


def _optimizing(data: dict) -> dict:
    folder = _folder(data)
    state = optimize_job.status(folder)
    if state["estado"] == optimize_job.DONE:
        result = warehouses.final(folder)
        state["resultado"] = journey_plan.present(result) if result else None
    return state


def _finished(data: dict) -> Path:
    return journeys.path(_closed(data.get("nome")))


def _save_warehouses(data: dict) -> dict:
    """The screen after the change, and the result as it stands with it."""
    folder = _finished(data)
    shown = warehouses.save(folder, data.get("escolha") or {})
    return {**shown, "resultado": journey_plan.present(warehouses.final(folder))}


def _open_folder(data: dict) -> dict:
    folder = _folder(data)
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        subprocess.Popen(["xdg-open", str(folder)])
    return {}


def _make_guide(data: dict) -> dict:
    home = _folder(data)
    guide = guide_build.build(data.get("dados") or {})
    if not guide["totals"]["profit"]:  # Workerman had no market prices
        guide["totals"]["profit"] = (warehouses.final(home) or {}).get("value", 0) / 1e6
    progress.save(guide_build.DATA, guide, home=home)
    return {}


def _fences(_data) -> dict:
    owned = fences.load()
    return {
        **owned,
        "opcoes": fences.options(),
        "custo": fences.cost(),
        "itens": [journey_plan.card(i) for i in owned["receitas"]],
    }


def _save_fences(data: dict) -> dict:
    fences.save(data)
    return {"custo": fences.cost()}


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
    ("POST", "jornada-abrir"): lambda d: journey_plan.opened(_folder(d)),
    ("POST", "jornada-salvar"): lambda d: {
        "plano": journey_plan.save(_folder(d), d.get("plano") or {})
    },
    ("POST", "jornada-criar"): lambda d: {"nome": journeys.create(d.get("nome"))},
    ("POST", "jornada-renomear"): _rename,
    ("POST", "jornada-excluir"): _remove,
    ("POST", "jornada-pasta"): _open_folder,
    ("POST", "materiais"): lambda d: journey_plan.materials(
        d.get("itens") or [], d.get("comprar") or []
    ),
    ("POST", "busca"): lambda d: {
        "itens": journey_plan.search(str(d.get("texto") or ""), str(d.get("categoria") or ""))
    },
    ("POST", "caixas"): _crates,
    ("GET", "caixas-progresso"): lambda _d: dict(journey_plan.crates_progress),
    ("POST", "otimizar"): _optimize,
    ("POST", "otimizar-estado"): _optimizing,
    ("POST", "otimizar-parar"): lambda d: optimize_job.stop(_folder(d)) or {},
    ("POST", "armazens"): lambda d: warehouses.view(_folder(d)),
    ("POST", "armazens-salvar"): _save_warehouses,
    ("POST", "armazens-completo"): lambda d: warehouses.complete(
        _finished(d), d.get("cidade"), d.get("sim") is True
    ),
    ("POST", "armazens-ajustar"): lambda d: warehouses.adjust(
        _finished(d), d.get("confirmar") is True
    ),
    ("POST", "armazens-modelo"): lambda d: {
        "modelos": warehouses.save_template(d.get("nome"), d.get("modelo"))
    },
    ("POST", "guia-criar"): _make_guide,
    ("GET", "cercas"): _fences,
    ("POST", "cercas"): _save_fences,
    ("POST", "cercas-plano"): fences.plan,
    ("GET", "compras"): lambda _d: shopping.saved(),
    ("POST", "compras"): shopping.calculate,
    ("POST", "escolher-arquivo"): _choose_file,
    ("GET", "base"): item_base.status,
    ("POST", "base-procurar"): item_base.search,
    ("POST", "base-itens"): item_base.listing,
    ("POST", "base-atualizar"): item_base.update,
    ("POST", "base-manter"): item_base.keep,
    ("POST", "base-remover"): item_base.remove,
    ("POST", "base-desfazer"): item_base.undo,
    ("POST", "base-modo"): item_base.set_mode,
    ("GET", "atualizacao"): updates.state,
    ("POST", "atualizacao-procurar"): updates.check,
    ("POST", "atualizacao-baixar"): updates.download,
    ("POST", "atualizacao-instalar"): updates.install,
    ("POST", "mostrar"): _show,
}


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def send_response(self, code, message=None):
        self._code = code
        super().send_response(code, message)

    def end_headers(self):
        # an icon that is missing today may exist tomorrow: only what was found is kept
        kept = self._code == 200 and (self.path.startswith(ICONS) or "/icons/" in self.path)
        self.send_header("Cache-Control", "max-age=604800" if kept else "no-cache")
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
        if path.startswith(COOKING):
            return str(web_dir() / "culinaria" / Path(path).name)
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

    def _send_page(self, draw: Callable[[], bytes]):
        """A page made on request, only for this address. `draw` raises when there is none."""
        if not self._from_here():
            self.send_error(403)
            return
        try:
            body = draw()
        except (OSError, ValueError):
            self.send_error(404)
            return
        self._reply(200, body, "text/html")

    def _save_guide_progress(self, journey: str, force: bool):
        if not self._from_here("application/json"):
            self.send_error(403)
            return
        body = self._body()
        if body is None:
            return
        try:
            rev = progress.save_guide_state(
                json.loads(body),
                self.headers.get("X-Rev", ""),
                force=force,
                home=journeys.path(journey) if journey else None,
            )
        except progress.Conflict:
            self._json(409, {})
        except ValueError:
            self._json(400, {})
        except OSError:
            self._json(500, {})
        else:
            self._json(200, {"rev": rev})

    def _send_icon(self, name: str):
        item = name.removesuffix(".webp")
        icon = _icon(int(item)) if item.isascii() and item.isdigit() else None
        if icon is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/webp")
        self.send_header("Content-Length", str(len(icon)))
        self.end_headers()
        self.wfile.write(icon)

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
        if path.startswith(GUIDE) and path.endswith("progresso"):
            journey = unquote(path[len(GUIDE) : -len("progresso")]).strip("/")
            self._save_guide_progress(journey, query == "forcar=1")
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
        if raw.startswith(GUIDE) and raw.endswith("/"):
            journey = unquote(raw[len(GUIDE) :]).strip("/")
            self._send_page(lambda: guide_page.render(journeys.path(journey) if journey else None))
            return
        if raw.startswith(REPORT):
            name = unquote(raw[len(REPORT) :]).strip("/")
            self._send_page(lambda: report_page.page(journeys.path(name)).encode())
            return
        if raw == COOKING:
            self._send_page(_cooking)
            return
        if raw == COOKING + "receitas.js":
            self._reply(200, item_base.calculator(), "text/javascript")
            return
        if raw.startswith(ICONS) or raw.startswith(COOKING + "icons/"):
            self._send_icon(raw.rpartition("/")[2])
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
        if raw.startswith((APP, COOKING)):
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


def _icon(item: int) -> bytes | None:
    from bdo_empire.wizard_data import icon_path

    try:
        file = icon_path(item, journey_plan.game()["catalog"])
        return file.read_bytes() if file else None
    except OSError:
        return None


def _cooking() -> bytes:
    """The calculator, with weight, fairy and cooking time already filled in."""
    profile = character.load() or character.empty()
    known = {
        "pesoMax": profile["peso_total"],
        "fixo": profile["peso_usado"],
        "fada": 100 + round(character.FAIRY_STEP * 100) * profile["passos_leves"],
        "seg": profile["tempo_culinaria"],
    }
    known = {k: str(v) for k, v in known.items() if v}
    page = (web_dir() / "culinaria" / "index.html").read_text(encoding="utf-8")
    return page.replace("__PERSONAGEM__", json.dumps(known)).encode()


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
