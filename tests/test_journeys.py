"""Journeys in folders. Run: python -m unittest discover tests"""

import io
import json
import os
import tempfile
import unittest
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from bdo_empire import journeys, optimize_job, progress, workerman_server


class JourneysTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        env = mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": str(self.dir / "p")})
        env.start()
        self.addCleanup(env.stop)

    def filled(self, name, stage=3):
        home = journeys.path(journeys.create(name))
        progress.save(progress.JOURNEY, {"stage": stage, "saved_at": "hoje"}, home=home)
        (home / journeys.EMPIRE_FILE).write_text('{"n": 1}')
        return name

    def test_each_journey_keeps_its_own_files(self):
        self.filled("Balenos", 2)
        self.filled("Valência", 5)
        home = journeys.path("Balenos")
        self.assertEqual(progress.load(progress.JOURNEY, home=home)["stage"], 2)
        found = {j["nome"]: j["parou"]["nome"] for j in journeys.all_journeys()}
        self.assertEqual(found, {"Balenos": "Caravana", "Valência": "Otimizar"})

    def test_names(self):
        self.assertEqual(journeys.clean_name("  a/b:c.. "), "a b c")
        for bad in ("", "..", "CON", "nul.txt", None):
            with self.assertRaises(ValueError):
                journeys.clean_name(bad)
        journeys.create("Um")
        with self.assertRaises(ValueError):
            journeys.create("um")
        for outside in ("..", "../p", "Dois", "", None):
            with self.assertRaises(ValueError):
                journeys.path(outside)

    def test_rename_and_remove_lose_nothing(self):
        self.filled("Um")
        journeys.create("Dois")
        with self.assertRaises(ValueError):
            journeys.rename("Um", "dois")
        self.assertEqual(journeys.rename("Um", "Três"), "Três")
        journeys.remove("Três")
        self.assertEqual([j["nome"] for j in journeys.all_journeys()], ["Dois"])
        kept = list((progress.folder() / "jornadas-excluidas").glob("*/jornada.json"))
        self.assertEqual(len(kept), 1)

    def test_export_and_import(self):
        self.filled("Valência")
        home = journeys.path("Valência")
        progress.save(progress.JOURNEY, {"stage": 4}, archive=True, home=home)
        (home / "relatorio.html").write_text("<script>")
        content = journeys.export("Valência")
        names = zipfile.ZipFile(io.BytesIO(content)).namelist()
        self.assertEqual(names, ["Valência/jornada.json", "Valência/optimized_empire.json", "Valência/relatorio.html"])
        new = journeys.import_zip(content, "Valência")
        report = journeys.path(new) / "relatorio.html"
        self.assertFalse(report.is_file() and "<script>" in report.read_text())
        self.assertEqual(new, "Valência 2")
        self.assertEqual((journeys.path(new) / journeys.EMPIRE_FILE).read_text(), '{"n": 1}')

    def test_import_refuses_other_files(self):
        with self.assertRaises(ValueError):
            journeys.import_zip(b"nada", "x")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("../../evil.exe", "x")
            z.writestr("a/jornada.json", '{"stage": 0}')
        name = journeys.import_zip(out.getvalue(), "x")
        self.assertEqual([p.name for p in journeys.path(name).iterdir()], ["jornada.json"])

    def test_migrates_the_single_journey_once(self):
        progress.save(progress.JOURNEY, {"stage": 6})
        Path("planos").mkdir()
        Path("planos/optimized_empire.json").write_text("{}")
        journeys.migrate()
        self.assertEqual(journeys.all_journeys()[0]["parou"]["nome"], "Resultado")
        self.assertTrue((journeys.path(journeys.DEFAULT) / journeys.EMPIRE_FILE).is_file())
        self.assertTrue((progress.folder() / "jornada.json").is_file())
        journeys.remove(journeys.DEFAULT)
        journeys.migrate()
        self.assertEqual(journeys.all_journeys(), [])

    def test_server(self):
        self.filled("Império 1")
        with mock.patch.object(workerman_server, "site_dir", return_value=self.dir):
            host = workerman_server.start().split("/")[2]
        good = {"Origin": f"http://{host}", "Content-Type": "application/json"}

        def call(method, path, headers=None, body=None):
            c = HTTPConnection(host, timeout=10)
            c.request(method, path, body, headers or {})
            r = c.getresponse()
            out = r.status, r.read()
            c.close()
            return out

        def post(action, data, headers=good):
            return call("POST", f"/api/{action}", headers, json.dumps(data))

        empire = f"/workerman/imports/{quote('Império 1')}/optimized_empire.json"
        self.assertEqual(call("GET", empire), (200, b'{"n": 1}'))
        for path in ("Dois/optimized_empire.json", "../perfil.json", "%2e%2e/perfil.json"):
            self.assertEqual(call("GET", f"/workerman/imports/{path}")[0], 404, path)
        status, content = call("GET", f"/api/jornada-exportar?nome={quote('Império 1')}")
        self.assertEqual(status, 200)
        zipped = {**good, "Content-Type": "application/zip", "X-Nome": quote("Cópia.zip")}
        status, reply = call("POST", "/api/jornada-importar", zipped, content)
        self.assertEqual((status, json.loads(reply)), (200, {"nome": "Cópia"}))
        evil = {**good, "Origin": "https://evil.example"}
        for action in ("jornada-criar", "jornada-excluir", "escolher-arquivo"):
            self.assertEqual(post(action, {"nome": "Cópia"}, evil)[0], 403)
        with mock.patch.object(optimize_job, "running", return_value="Cópia"):
            self.assertEqual(post("jornada-excluir", {"nome": "Cópia"})[0], 400)
        self.assertEqual(post("jornada-excluir", {"nome": "Cópia"})[0], 200)

        self.assertEqual(post("escolher-arquivo", {})[0], 400)  # no window here
        with mock.patch.object(workerman_server, "choose_file", lambda *_: None):
            self.assertEqual(post("escolher-arquivo", {"aceita": [".html"]}), (200, b"{}"))
            self.assertEqual(post("escolher-arquivo", {"aceita": ["*.*|x"]})[0], 400)


if __name__ == "__main__":
    unittest.main()
