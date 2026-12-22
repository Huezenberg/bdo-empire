# guide_page.py
"""Serves the mission guide so that its progress is saved to a file, not only in the browser.

The guide is a single HTML page that keeps its progress in localStorage. The page is left
as it is: a script added before its own puts the saved missions in localStorage, and sends
every later change to the program. Changes made while the program is closed stay in the
browser, marked as pending, and are sent as soon as it is open again.
"""

import json
from pathlib import Path

from bdo_empire import guide_build, progress

KEY = "questline-imperio-v1"  # where the page keeps the missions done, in the browser

_HEAD = """<script>
(() => {
const KEY = 'questline-imperio-v1', PEND = KEY + '-pendente';
const put = Storage.prototype.setItem;
let rev = __REV__, disk = __STATE__;
const local = localStorage.getItem(KEY), pending = localStorage.getItem(PEND) !== null;
const fresh = !disk && !local;
if (disk && !(pending && local)) put.call(localStorage, KEY, JSON.stringify(disk));
let next = null, busy = false, blocked = false;
function note(text) {
  let el = document.getElementById('bdo-aviso');
  if (!text) { if (el) el.remove(); return }
  if (!document.body) return addEventListener('DOMContentLoaded', () => note(text));
  if (!el) {
    el = document.createElement('div'); el.id = 'bdo-aviso'; el.setAttribute('role', 'status');
    el.style.cssText = 'position:sticky;top:0;z-index:99;padding:10px 20px;background:#2a1d0b;color:#f0c674;border-bottom:1px solid #e0a33a;font-size:15px;text-align:center';
    document.body.prepend(el);
  }
  el.textContent = text;
}
async function flush(force) {
  if (busy || blocked) return;
  busy = true;
  while (next !== null) {
    const body = next; next = null;
    try {
      const r = await fetch('progresso' + (force ? '?forcar=1' : ''), {method: 'POST', body,
        headers: {'Content-Type': 'application/json', 'X-Rev': rev}, keepalive: body.length < 60000});
      if (r.status === 409) {
        blocked = true; localStorage.removeItem(PEND);
        note('O guia foi alterado em outra aba, e a sua última marcação aqui não foi salva. Recarregue esta página para continuar.');
        break;
      }
      if (!r.ok) throw new Error(r.status);
      rev = (await r.json()).rev; force = false;
      if (next === null) localStorage.removeItem(PEND);
      note('');
    } catch (e) {
      if (next === null) next = body;
      note('Não consegui gravar no BDO Empire. Deixe o programa aberto: suas marcações estão guardadas neste navegador e serão gravadas quando ele responder.');
      break;
    }
  }
  busy = false;
}
Storage.prototype.setItem = function (k, v) {
  put.call(this, k, v);
  if (this === localStorage && k === KEY && !blocked) { put.call(this, PEND, '1'); next = String(v); flush() }
};
setInterval(() => { if (next !== null) flush() }, 5000);
if (local && (pending || !disk)) { put.call(localStorage, PEND, '1'); next = local; flush(true) }
if (fresh && !KEY.includes(':')) note('Já marcou missões no arquivo antigo do guia? Abra-o, clique em Exportar e depois use Importar aqui. Isso só é preciso uma vez.');
})();
</script>"""

# beside the app's menu the page is narrow: its header wraps instead of crushing the summary
_STYLE = """<style>.band-row{flex-wrap:wrap}div.band-row>div:first-child{flex:1 1 320px}</style>"""

# open on the next mission instead of the top of the last city
_TAIL = """<script>
(() => {
try {
  const s = JSON.parse(localStorage.getItem('questline-imperio-v1'));
  if (s && Object.keys(s.done || {}).length) document.querySelector('#go-next')?.click();
} catch (e) {}
})();
</script>"""


def render(journey: Path | None = None) -> bytes:
    """The guide made from a journey, or the file the player chose."""
    if journey:
        data = progress.load(guide_build.DATA, journey)
        if data is None:
            raise ValueError("esta jornada não tem guia")
        html = guide_build.render(data)
    else:
        html = progress.guide_file().read_text(encoding="utf-8")
    state, rev = progress.guide_state(journey)
    embedded = json.dumps(state, ensure_ascii=False).replace("<", "\\u003c")
    head = _HEAD.replace("__REV__", json.dumps(rev)).replace("__STATE__", embedded)
    start = html.index(">", html.index("<head")) + 1
    end = html.rindex("</body>")
    page = html[:start] + head + html[start:end] + _STYLE + _TAIL + html[end:]
    if journey:  # every guide shares the browser's storage, so each has its own key
        own = f"{KEY}:{journey.name}".replace("\\", "").replace("'", "\\'").replace("</", "")
        page = page.replace(f"'{KEY}'", f"'{own}'")
    return page.encode()
