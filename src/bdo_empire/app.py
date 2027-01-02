# app.py
"""The app's window: one frame with a menu around every screen, served by workerman_server.

It is drawn by WebView2, the Chromium that comes with Windows, so nothing has to be bundled
and there are no tabs or address bar. Without WebView2 (some Windows 10 machines, or the
portable build there) the same pages open in the browser and a small window keeps the
program running.
"""

import ctypes
import faulthandler
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from bdo_empire import character, journeys, lodging, optimize_job, progress, updates, workerman_server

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

    def show(screen: str, journey: str | None):
        window.restore()
        window.show()
        if screen:
            window.evaluate_js(f"BDO.mostrar({json.dumps(screen)}, {json.dumps(journey)})")

    window.events.closing += _confirm_close
    workerman_server.show_screen = show
    workerman_server.choose_file = lambda title, kinds: _choose_file(window, title, kinds)
    updates.close_window = window.destroy
    return window


def _confirm_close() -> bool:
    """Closing also ends the optimizer: ask first while it is working."""
    journey = optimize_job.running()
    if not journey:
        return True
    yes_no_warning, default_no, yes = 0x34, 0x100, 6
    text = f"O império de {journey} ainda está sendo calculado. Fechar agora perde esse cálculo."
    answer = ctypes.windll.user32.MessageBoxW(
        None, f"{text}\n\nFechar mesmo assim?", TITLE, yes_no_warning | default_no
    )
    return answer == yes


def _choose_file(window, title: str, extensions: list[str]) -> Path | None:
    """Windows' own file dialog, over the window. Called from the server's threads."""
    from System import Func, Type
    from System.Windows import Forms

    chosen: list[str] = []
    failed: list[Exception] = []

    def ask():  # dialogs only work on the thread that owns the window
        try:
            dialog = Forms.OpenFileDialog()
            dialog.Title = title
            pattern = ";".join(f"*{e}" for e in extensions) or "*.*"
            dialog.Filter = f"Arquivos ({pattern})|{pattern}"
            downloads = Path.home() / "Downloads"
            if downloads.is_dir():
                dialog.InitialDirectory = str(downloads)
            if dialog.ShowDialog(window.native) == Forms.DialogResult.OK:
                chosen.append(str(dialog.FileName))
        except Exception as e:  # noqa: BLE001 - raised again on the caller's thread
            failed.append(e)

    window.native.Invoke(Func[Type](ask))
    if failed:
        raise OSError(f"o Windows não abriu a escolha de arquivo ({failed[0]})")
    return Path(chosen[0]) if chosen else None


def _run_window(work=None) -> None:
    import webview

    storage = storage_dir()
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(work, gui="edgechromium", private_mode=False, storage_path=str(storage))


def main() -> None:
    running = workerman_server.find_app()
    if running and workerman_server.post(running, "mostrar", {}):
        return
    journeys.migrate()
    workerman_server.start()
    url = workerman_server.app_url()
    if has_webview2():
        _create_window(url)
        _run_window()
        return
    _run_in_browser(url)


def _run_in_browser(url: str) -> None:
    """The same pages in the player's browser, while this small window stays open."""
    import tkinter as tk
    import webbrowser

    def show(screen: str, _journey: str | None):
        webbrowser.open(f"{url}#{screen}" if screen else url)

    workerman_server.show_screen = show
    root = tk.Tk()
    root.title(TITLE)
    root.configure(bg=GROUND, padx=32, pady=24)
    look = {"bg": GROUND, "fg": "#ece3cf", "font": ("Segoe UI", 12)}
    tk.Label(root, text="O BDO Empire está aberto no seu navegador.", **look).pack()
    tk.Label(root, text="Deixe esta janela aberta enquanto usa o programa.", **look).pack(pady=(4, 16))
    tk.Button(root, text="Abrir de novo no navegador", command=lambda: webbrowser.open(url)).pack()
    webbrowser.open(url)
    root.mainloop()


def _answer_dialog(path: str, seconds: float = 40) -> int:
    """Type a path in this program's open file dialog and confirm, as a player would.

    The dialog may still be filling in its own fields and drop the text, so it is typed
    again while the dialog stays open. Returns how many times it was typed.
    """
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetDlgItem.restype = user32.FindWindowExW.restype = wintypes.HWND
    user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    file_name, set_text, command, ok = 1148, 0x000C, 0x0111, 1
    deadline = time.monotonic() + seconds
    typed = 0
    while time.monotonic() < deadline:
        dialog, found = None, False
        while dialog := user32.FindWindowExW(None, dialog, "#32770", None):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(dialog, ctypes.byref(owner))
            box = user32.GetDlgItem(dialog, file_name)
            if owner.value == os.getpid() and box and user32.IsWindowVisible(dialog):
                found = True
                time.sleep(1)
                user32.SendMessageW(box, set_text, 0, path)
                user32.PostMessageW(dialog, command, ok, 0)
                typed += 1
                time.sleep(2)
                break
        if typed and not found:
            return typed
        time.sleep(0.5)
    raise TimeoutError(
        f"a janela de escolher arquivo não fechou ({typed} tentativas)"
        if typed
        else "a janela de escolher arquivo não abriu"
    )


def window_test(log: str | None = None, optimize: bool = True) -> int:
    """Open the real window, visit every screen and return 0 when all of them work."""
    if not has_webview2():
        print("WebView2 não está instalado")
        return 2
    journeys.migrate()
    if progress.load(character.PROFILE) is None:
        # what a player of 2.0.62 has saved: the update can't lose or repeat a single bed
        progress.save(
            character.PROFILE,
            {
                "cp": 300,
                "alojamentos": {"5": 5},
                "alojamentos_milhagem": {"32": 1},
                lodging.LEGACY: {"5": 1, "77": 2},
            },
        )
    workerman_server.start()
    window = _create_window(workerman_server.app_url())
    notes: list[str] = []
    file = open(log, "w", encoding="utf-8", buffering=1) if log else None  # noqa: SIM115
    if file:
        faulthandler.enable(file)  # a crash of the process says where it was

    def note(text: str) -> None:
        notes.append(text)
        if file:
            print(f"{datetime.now():%H:%M:%S} {text}", file=file)

    def wait(what: str, script: str, seconds: float = 60) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if window.evaluate_js(script):
                    note(f"ok: {what}")
                    return
            except Exception as e:  # noqa: BLE001 - the page may still be loading
                note(f"{what}: {e}")
            time.sleep(0.5)
        raise TimeoutError(what)

    def work():
        frame = "document.querySelector('#tela-workerman iframe')"
        try:
            wait("Início", "!document.querySelector('#tela-inicio').hidden")
            window.evaluate_js("document.querySelector('#procurar-versao').click()")
            # GitHub may refuse a build machine: then the page has to say why and offer the download
            wait(
                "Procurar atualização",
                "!$('#procurar-versao').disabled && (/publicada|disponível/.test($('#versao-texto').textContent)"
                " || ($('#versao-texto').textContent.length > 20 && !$('#pagina-versao').hidden))",
            )
            note(f"atualização: {window.evaluate_js('$(`#versao-texto`).textContent')}")
            workerman_server.show_screen("personagem", None)
            wait("Meu personagem", "!!document.querySelector('#alojamentos input')")
            beds = lodging.total(character.load() or {})
            wait(
                "Alojamentos de um perfil antigo",
                "[...document.querySelectorAll('[data-soma]')].map(e => e.textContent).join() === '5,4,9'",
                10,
            )
            journey = journeys.create("Teste")
            workerman_server.show_screen("jornada", journey)
            wait("Mochila", "document.querySelectorAll('#etapa .foco').length === 4", 200)
            window.evaluate_js(
                "$('#busca-mochila').value = 'gukbap';"
                "$('#busca-mochila').dispatchEvent(new Event('input', {bubbles: true}))"
            )
            # the ones of the 31/12/2026 patch, whose icons come inside the program
            wait(
                "Ícones dos Gukbaps novos",
                "(i => i.length === 9 && i.every(b => {const m = b.querySelector('img');"
                " m.loading = 'eager'; return m.naturalWidth > 0}))"
                "([...document.querySelectorAll('#etapa .item')].filter(b => b.dataset.item >= 821483"
                " && b.dataset.item <= 821494))",
            )
            window.evaluate_js("document.querySelector('#etapa .foco[data-foco=culinaria]').click()")
            window.evaluate_js(
                "[...document.querySelectorAll('#etapa .itens .item')].slice(0, 2).forEach(b => b.click())"
            )
            wait("Itens na mochila", "document.querySelectorAll('#etapa .na-mochila li').length === 2")
            window.evaluate_js("BDO.etapa('Ritmo')")
            wait("Ritmo", "!!document.querySelector('#etapa input[name=viavel]')")
            window.evaluate_js("BDO.etapa('Império')")
            wait("Império", "!!document.querySelector('#etapa #cp')")
            if optimize:
                window.evaluate_js(
                    "$('#cp').value = '60'; $('#cp').dispatchEvent(new Event('input', {bubbles: true}));"
                    "$('#tempo').value = '300'; $('#tempo').dispatchEvent(new Event('change', {bubbles: true}));"
                    "BDO.etapa('Otimizar')"
                )
                wait("Otimizar", "!!document.querySelector('#etapa #iniciar')")
                window.evaluate_js("document.querySelector('#iniciar').click()")
                wait("Armazéns", "!!document.querySelector('#etapa #caminho-modelo')", 900)
                window.evaluate_js(
                    "guardar({modo: 'modelo', gratis: true,"
                    " grupos: {oficina: '1420', culinaria: '1420', alquimia: '1420', resto: ''}})"
                )
                wait(
                    "Armazéns organizados",
                    "!!document.querySelector('#d-armazem-1420') && A.escolha.modo === 'modelo' && !A.faltam",
                )
                window.evaluate_js("BDO.etapa('Resultado')")
                wait("Resultado", "!!document.querySelector('#etapa .resultado .unicos')")
                result = (journeys.path(journey) / f"{progress.RESULT}.json").read_text("utf-8")
                used = json.loads(result).get("alojamentos")
                if used != beds:
                    raise ValueError(f"o cálculo usou os alojamentos {used}, e não {beds}")
            for screen, ready in (
                ("cercas", "#tela-cercas #tipos-cerca input"),
                ("compras", "#tela-compras #compras-busca"),
                ("culinaria", "#tela-culinaria iframe"),
                ("base", "#tela-base #base-aqui dd"),
            ):
                workerman_server.show_screen(screen, None)
                wait(screen, f"!!document.querySelector('{ready}')", 200)
            workerman_server.show_screen("workerman", None)
            wait(
                "Workerman",
                f"{frame}.contentDocument.querySelector('#app').children.length > 0",
            )
            workerman_server.show_screen("lucro", None)
            wait("Lucro líquido", "document.querySelector('#conta-venda').children.length > 0")
            if optimize:
                window.evaluate_js(
                    "criarGuia('Teste'); setTimeout(() => $('#pergunta-sim').click(), 0)"
                )
                wait(
                    "Guia criado da jornada",
                    "!!document.querySelector('#tela-guia iframe')"
                    "?.contentDocument?.querySelector('input[type=checkbox], button')",
                    240,
                )
                store = f"{frame}.contentDocument.querySelector('#app').__vue_app__.config.globalProperties.$pinia"
                cp = f"{store}._s.get('user').totalCP"
                note(f"CP no Workerman: {window.evaluate_js(cp)} de 60")
                wait("CP do Workerman dentro do pedido", f"{cp} > 0 && {cp} <= 60", 10)
                p2w = f"Object.entries({store}._s.get('user').lodgingP2W).filter(([, n]) => n)"
                wait(
                    "Alojamentos no Workerman",
                    f"JSON.stringify(Object.fromEntries({p2w})) === '{json.dumps(beds, separators=(',', ':'))}'",
                    10,
                )
            workerman_server.show_screen("guia", None)
            shown = "#barra-guia" if optimize else "#sem-guia"
            wait("Guia", f"!document.querySelector('{shown}').hidden")
            guide = progress.folder() / "guia de teste.html"
            guide.write_text(
                "<html><head></head><body><script>'questline-imperio-v1'</script></body></html>"
            )
            window.evaluate_js(f"setTimeout(() => $('{shown} .escolher-guia').click(), 0)")
            note(f"administrador: {ctypes.windll.shell32.IsUserAnAdmin()}")
            note(f"arquivo digitado: {_answer_dialog(str(guide))} vez(es)")
            wait(
                "Escolher o arquivo do guia",
                "document.querySelector('#tela-guia iframe')?.src.endsWith('/guia/')",
            )
            note("fim")
        except Exception as e:  # noqa: BLE001 - reported below
            note(f"falhou: {type(e).__name__}: {e}")
            seen = (
                "[document.querySelector('#tela-guia iframe')?.src, "
                "document.querySelector('#guia-aviso')?.textContent].join(' | ')"
            )
            note(f"na tela: {window.evaluate_js(seen)}")
        window.destroy()

    _run_window(work)
    return 0 if notes and notes[-1] == "fim" else 1


if __name__ == "__main__":
    main()
