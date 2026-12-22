"""Meu personagem and the app's server. Run: python -m unittest discover tests"""

import json
import os
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

from bdo_empire import character, progress, workerman_server


class CharacterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_market_share(self):
        p = character.empty()
        self.assertEqual(character.market_kept(p), 0.65)
        p["pacote_valor"] = True
        self.assertEqual(character.market_kept(p), 0.845)
        p.update(anel_comerciante=True, fama=1.5)
        self.assertEqual(character.market_kept(p), 0.88725)
        p["pacote_valor"] = False
        self.assertEqual(character.market_kept(p), 0.69225)

    def test_weight_and_levels(self):
        p = character.empty()
        self.assertIsNone(character.weight_limit(p))
        p.update(peso_total=8000, passos_leves=5)
        self.assertEqual(character.weight_limit(p), 10000)
        for grade, level, label in (
            ("guru", 1, "Guru 1"),
            ("mestre", 3, "Mestre 3"),
            ("habil", 4, "Nível 24"),
            (None, None, None),
        ):
            self.assertEqual(character.level_label({"grau": grade, "nivel": level}), label)

    def test_invalid_fields_are_named_and_nothing_is_saved(self):
        with self.assertRaises(character.Invalid) as e:
            character.save(
                {
                    "cp": -1,
                    "energia": 1.5,
                    "fama": 2,
                    "peso_total": "8000",
                    "vidas": {"culinaria": {"grau": "guru", "nivel": 999}},
                }
            )
        self.assertEqual(
            set(e.exception.errors),
            {"cp", "energia", "fama", "peso_total", "vidas.culinaria"},
        )
        self.assertIsNone(character.load())

    def test_damaged_field_does_not_lose_the_rest(self):
        progress.save(
            character.PROFILE,
            {"cp": 400, "fama": 9, "vidas": {"pesca": {"grau": "?"}, "caca": {"grau": "mestre"}}},
        )
        p = character.load()
        self.assertEqual((p["cp"], p["fama"]), (400, 0))
        self.assertIsNone(p["vidas"]["pesca"]["grau"])
        self.assertEqual(p["vidas"]["caca"]["nivel"], 1)

    def test_server(self):
        with mock.patch.object(workerman_server, "site_dir", return_value=self.dir):
            host = workerman_server.start(self.dir).split("/")[2]
        good = {"Origin": f"http://{host}", "Content-Type": "application/json"}

        def call(method, path, headers=None, body=None):
            c = HTTPConnection(host, timeout=10)
            c.request(method, path, body, headers or {})
            r = c.getresponse()
            out = r.status, r.read()
            c.close()
            return out

        for path in ("/app/", "/app/app.js", "/app/app.css", "/app/arte/logo.png"):
            self.assertEqual(call("GET", path)[0], 200, path)
        self.assertEqual(call("GET", "/app/../app.py")[0], 404)
        self.assertEqual(call("GET", "/app/fonts/Jost-Regular.ttf")[0], 200)
        self.assertEqual(call("GET", "/api/personagem", {"Host": "evil.example"})[0], 403)
        body = json.dumps({"cp": 321, "pacote_valor": True})
        evil = {**good, "Origin": "https://evil.example"}
        self.assertEqual(call("POST", "/api/personagem", evil, body)[0], 403)
        self.assertEqual(call("POST", "/api/jornada", evil, "{}")[0], 403)
        self.assertIsNone(character.load())
        status, reply = call("POST", "/api/personagem", good, body)
        self.assertEqual((status, json.loads(reply)["recebe"]), (200, 0.845))
        self.assertEqual(character.load()["cp"], 321)
        status, reply = call("POST", "/api/personagem", good, '{"cp": "x"}')
        self.assertEqual((status, list(json.loads(reply)["erros"])), (400, ["cp"]))
        html = {**good, "Content-Type": "text/html"}
        self.assertEqual(call("POST", "/api/guia", html, "<html></html>")[0], 400)

        # another process may only drive the window when there is one
        root = f"http://{host}"
        self.assertFalse(workerman_server.post(root, "mostrar", {"tela": "guia"}))
        shown = []
        with mock.patch.object(workerman_server, "show_screen", lambda *a: shown.append(a)):
            self.assertEqual(workerman_server.find_app(), root)
            with mock.patch.dict(os.environ, {workerman_server.APP_ENV: root}):
                (self.dir / "optimized_empire.json").write_text("{}")
                where = workerman_server.open_empire(self.dir / "optimized_empire.json")
            self.assertFalse(workerman_server.post(root, "mostrar", {"tela": "outra"}))
        self.assertEqual(where, "na janela do BDO Empire")
        self.assertEqual(shown, [("workerman", True)])


if __name__ == "__main__":
    unittest.main()
