# optimize_job.py
"""The optimizer in a hidden process of its own, one journey at a time.

It keeps every core busy for minutes and its solver wants a main thread, so it can't live
in the window's process. The two talk through files in the journey's folder:

    otimizando.json   written by the job: step, text, solutions found, how it ended
    parar             written by the app: stop and keep the best empire so far

The job ends by itself when the app that started it is gone.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from bdo_empire import journeys, progress

COMMAND = "otimizar-jornada"
STATUS, STOP = "otimizando.json", "parar"
RUNNING, DONE, FAILED = "rodando", "pronto", "falhou"

_lock = threading.Lock()
_job: subprocess.Popen | None = None
_name: str | None = None


# ---------- in the app ----------
def running() -> str | None:
    """The journey being optimized."""
    return _name if _job is not None and _job.poll() is None else None


def start(folder: Path) -> None:
    global _job, _name
    from bdo_empire.journey_plan import job

    with _lock:
        busy = running()
        if busy:
            raise ValueError(f"a jornada {busy} já está sendo calculada")
        work = {**job(folder), "app": os.getpid()}
        (folder / STOP).unlink(missing_ok=True)
        _write(folder, {"estado": RUNNING, "passo": "prices", "inicio": time.time()})
        frozen = getattr(sys, "frozen", False)
        command = [sys.executable] if frozen else [sys.executable, "-m", "bdo_empire.launcher"]
        _job = subprocess.Popen(
            [*command, COMMAND, str(folder), json.dumps(work)],
            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _name = folder.name


def stop(folder: Path) -> None:
    if running() == folder.name:
        (folder / STOP).touch()


def status(folder: Path) -> dict:
    try:
        state = json.loads((folder / STATUS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {"estado": None}
    if state["estado"] == RUNNING:
        if running() != folder.name:
            # it may have ended between the two looks
            with contextlib.suppress(OSError, ValueError):
                state = json.loads((folder / STATUS).read_text(encoding="utf-8"))
            if state["estado"] == RUNNING:
                return {"estado": FAILED, "erro": "o cálculo foi interrompido antes de terminar"}
        state["segundos"] = time.time() - state["inicio"]
        if "achou" in state:
            state["desde"] = time.time() - state["achou"]
    return state


# ---------- in the job ----------
def _write(folder: Path, state: dict) -> None:
    tmp = folder / (STATUS + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    for _ in range(20):  # Windows refuses to replace a file while the app reads it
        try:
            os.replace(tmp, folder / STATUS)
            return
        except PermissionError:
            time.sleep(0.05)


def _watch(folder: Path, app: int, controller) -> None:
    import psutil

    try:
        parent = psutil.Process(app)
    except psutil.NoSuchProcess:
        os._exit(1)
    while True:
        if (folder / STOP).exists():
            controller.stop()
        if not parent.is_running():
            for child in psutil.Process().children(recursive=True):
                with contextlib.suppress(psutil.Error):
                    child.kill()
            os._exit(1)
        time.sleep(1)


def run(folder: Path, work: dict) -> int:
    import bdo_empire.main  # noqa: F401 - sets its signal handler, only possible in this thread
    from bdo_empire import empire_run, lodging, report_page
    from bdo_empire.solver_highspy import SolverController

    state = json.loads((folder / STATUS).read_text(encoding="utf-8"))
    state.update(achados=0, limite=work["limite"])
    controller = SolverController()
    threading.Thread(target=_watch, args=(folder, work["app"], controller), daemon=True).start()
    lock = threading.Lock()

    def tell(**news):
        with lock:
            state.update(news)
            _write(folder, state)

    def report(step, text):
        tell(passo=step, texto=text, passo_inicio=time.time())

    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            prices = empire_run.fetch_prices(work["servidor"], work["recebe"], report)
            result = empire_run.run(
                work["cp"],
                work["metas"],
                prices,
                controller,
                report,
                time_limit=work["limite"],
                lodging=lodging.specifications(work["alojamentos"]),
                on_improve=lambda _value: tell(achados=state["achados"] + 1, achou=time.time()),
                worth=work["viavel"],
                region=work["servidor"],
                named=work["escolhidos"],
                favoured=work["favorecidos"],
                value_pack=work["pacote"],
            )
        kept = ("foco", "cp", "servidor", "alojamentos")
        result |= {k: work[k] for k in kept} | {"feito": time.time()}
        progress.save(progress.RESULT, result, home=folder)
        (folder / journeys.EMPIRE_FILE).write_text(
            json.dumps(result["workerman"], indent=2), encoding="utf-8"
        )
        report_page.write(folder)
        tell(estado=DONE)
        return 0
    except Exception as e:  # noqa: BLE001 - told to the player, with the details in the log
        import traceback

        log.write(traceback.format_exc())
        tell(estado=FAILED, erro=str(e))
        return 1
    finally:
        with contextlib.suppress(OSError):
            (folder / "otimizacao.log").write_text(log.getvalue(), encoding="utf-8")
        (folder / STOP).unlink(missing_ok=True)
