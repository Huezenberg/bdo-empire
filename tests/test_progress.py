"""Saved progress and the guide server. Run: python -m unittest discover tests"""

import json
import os
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

from bdo_empire import progress, workerman_server

STATE = {"v": 1, "done": {"n1": True}}
PAGE = "<html><head></head><body><script>'questline-imperio-v1'</script></body></html>"


class ProgressTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"BDO_EMPIRE_PROGRESSO": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def copies(self, name):
        return list((self.dir / "copias").glob(f"{name}-*.json"))

    def test_one_copy_a_day_and_limit(self):
        for i in range(4):
            progress.save(progress.JOURNEY, {"stage": i})
        self.assertEqual(progress.load(progress.JOURNEY), {"stage": 3})
        self.assertEqual(len(self.copies(progress.JOURNEY)), 1)
        for i in range(progress.KEEP + 3):
            progress.save(progress.JOURNEY, {"stage": i}, archive=True)
        self.assertEqual(len(self.copies(progress.JOURNEY)), progress.KEEP)

    def test_damaged_file_falls_back_to_copy(self):
        progress.save(progress.JOURNEY, {"stage": 1})
        progress.save(progress.JOURNEY, {"stage": 2})
        (self.dir / "jornada.json").write_text('{"stage":')
        self.assertEqual(progress.load(progress.JOURNEY), {"stage": 1})

    def test_guide_conflict_and_forced_save(self):
        rev = progress.save_guide_state(STATE, "")
        with self.assertRaises(progress.Conflict):
            progress.save_guide_state(STATE, "")
        newer = {"v": 1, "done": {}}
        progress.save_guide_state(newer, "", force=True)
        self.assertEqual(progress.guide_state()[0], newer)
        self.assertEqual(json.loads(self.copies("guia")[0].read_text()), STATE)
        with self.assertRaises(ValueError):
            progress.save_guide_state({"v": 2, "done": {}}, rev)

    def test_install_rejects_other_pages(self):
        other = self.dir / "x.html"
        other.write_text("<html></html>")
        with self.assertRaises(ValueError):
            progress.install_guide(other)
        self.assertFalse(progress.guide_file().exists())

    def test_server_accepts_only_its_own_page(self):
        source = self.dir / "q.html"
        source.write_text(PAGE)
        progress.install_guide(source)
        with mock.patch.object(workerman_server, "site_dir", return_value=self.dir):
            base = workerman_server.start(self.dir)
        host = base.split("/")[2]

        def call(method, path, headers=None, body=None):
            c = HTTPConnection(host, timeout=5)
            c.request(method, path, body, headers or {})
            status = c.getresponse().status
            c.close()
            return status

        self.assertEqual(call("GET", "/guia/"), 200)
        self.assertEqual(call("GET", "/guia/", {"Host": "evil.example"}), 403)
        good = {"Origin": f"http://{host}", "Content-Type": "application/json"}
        body = json.dumps(STATE)
        path = "/guia/progresso"
        evil = {**good, "Origin": "https://evil.example"}
        self.assertEqual(call("POST", path, evil, body), 403)
        self.assertEqual(
            call("POST", path, {**good, "Content-Type": "text/plain"}, body), 403
        )
        self.assertIsNone(progress.guide_state()[0])
        self.assertEqual(call("POST", path, good, "[1]"), 400)
        self.assertEqual(call("POST", path, good, body), 200)
        self.assertEqual(call("POST", path, good, body), 409)
        self.assertEqual(progress.guide_state()[0], STATE)


if __name__ == "__main__":
    unittest.main()
