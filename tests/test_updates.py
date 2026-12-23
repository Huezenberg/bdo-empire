"""Looking for a newer version and getting its installer. Run: python -m unittest discover tests"""

import hashlib
import io
import json
import tempfile
import time
import unittest
from unittest import mock

from bdo_empire import updates

FILE = b"instalador" * 1000


def release(version="2.0.60", content=FILE, **asset) -> dict:
    return {
        "name": f"BDO Empire {version} (latest)",
        "tag_name": "latest",
        "assets": [
            {
                "name": updates.INSTALLER,
                "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
                "size": len(content),
                "browser_download_url": updates.FILES + "latest/" + updates.INSTALLER,
            }
            | asset
        ],
    }


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.answers = {updates.LATEST: json.dumps(release()).encode()}
        self.answers[updates.FILES + "latest/" + updates.INSTALLER] = FILE
        for name, value in {
            "_found": None,
            "_job": {"estado": None},
            "current": lambda: "2.0.51",
            "installed": lambda: True,
            "close_window": None,
            "_open": lambda url, _timeout: io.BytesIO(self.answers[url]),
        }.items():
            patch = mock.patch.object(updates, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(updates.tempfile, "gettempdir", lambda: tmp.name)
        patch.start()
        self.addCleanup(patch.stop)

    def publish(self, **changes):
        self.answers[updates.LATEST] = json.dumps(release(**changes)).encode()

    def wait(self) -> dict:
        for _ in range(100):
            if updates.state()["estado"] != "baixando":
                break
            time.sleep(0.02)
        return updates.state()

    def test_only_a_higher_number_is_new(self):
        for published, new in (("2.0.60", True), ("2.0.51", False), ("2.0.9", False), ("2.1.0", True)):
            updates._found = None
            self.publish(version=published)
            self.assertEqual(updates.check()["nova"], new, published)
        with mock.patch.object(updates, "current", lambda: None):
            self.assertFalse(updates.check()["nova"])

    def test_refuses_a_release_that_cannot_be_checked(self):
        for bad in (
            {"digest": None},
            {"digest": "md5:abc"},
            {"browser_download_url": "https://example.com/x.exe"},
            {"name": "outro.exe"},
        ):
            updates._found = None
            self.publish(**bad)
            with self.assertRaises(ValueError):
                updates.check()

    def test_downloads_checks_and_opens(self):
        updates.download()
        self.assertEqual(self.wait()["estado"], "pronto")
        with mock.patch.object(updates.os, "startfile", create=True) as opened:
            updates.install()
            opened.assert_called_once()
            opened.call_args.args[0].write_bytes(b"trocado")
            with self.assertRaises(ValueError):
                updates.install()
            opened.assert_called_once()

    def test_a_different_file_is_thrown_away(self):
        self.answers[updates.FILES + "latest/" + updates.INSTALLER] = b"outro"
        updates.download()
        self.assertEqual(self.wait()["estado"], "falhou")
        self.assertFalse(updates._target(updates._release()).exists())
        with self.assertRaises(ValueError):
            updates.install()

    def test_waits_for_the_optimizer_and_for_the_installer_version(self):
        updates.download()
        self.wait()
        with mock.patch("bdo_empire.optimize_job.running", lambda: "x"), self.assertRaises(ValueError):
            updates.install()
        with mock.patch.object(updates, "installed", lambda: False), self.assertRaises(ValueError):
            updates.download()


if __name__ == "__main__":
    unittest.main()
