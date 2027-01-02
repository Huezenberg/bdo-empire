"""Looking for a newer version and getting its installer. Run: python -m unittest discover tests"""

import hashlib
import io
import json
import socket
import ssl
import tempfile
import time
import unittest
from unittest import mock
from urllib import error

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
            "_open": self.answer,
        }.items():
            patch = mock.patch.object(updates, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(updates.tempfile, "gettempdir", lambda: tmp.name)
        patch.start()
        self.addCleanup(patch.stop)

    def answer(self, url, _timeout):
        found = self.answers.get(url) or error.HTTPError(url, 404, "Not Found", None, None)
        if isinstance(found, Exception):
            raise found
        return io.BytesIO(found)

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

    def test_reads_the_file_of_the_release_when_the_api_refuses(self):
        self.answers[updates.LATEST] = error.HTTPError("", 403, "rate limit exceeded", None, None)
        ours = {
            "versao": "2.0.70",
            "sha256": hashlib.sha256(FILE).hexdigest(),
            "bytes": len(FILE),
            "url": updates.FILES + "latest/" + updates.INSTALLER,
        }
        self.answers[updates.VERSION_FILE] = json.dumps(ours).encode()
        self.assertEqual(updates.check()["publicada"], "2.0.70")
        updates.download()
        self.assertEqual(self.wait()["estado"], "pronto")

    def test_the_api_answers_when_the_file_is_bad(self):
        for bad in (b"<html>", b"[]", b"{}", TimeoutError()):
            updates._found = None
            self.answers[updates.VERSION_FILE] = bad
            self.assertEqual(updates.check()["publicada"], "2.0.60", bad)

    def test_says_what_went_wrong(self):
        for problem, text in (
            (error.HTTPError("", 403, "", None, None), "limitou"),
            (error.HTTPError("", 502, "", None, None), "erro 502"),
            (error.URLError(socket.gaierror(11001, "x")), "DNS"),
            (error.URLError(ssl.SSLCertVerificationError(1, "x")), "antivírus"),
            (error.URLError(TimeoutError()), "demorou"),
            (TimeoutError(), "demorou"),
            (error.URLError(ConnectionRefusedError()), "ConnectionRefusedError"),
            (b"<html>login</html>", "login"),
        ):
            self.answers[updates.LATEST] = self.answers[updates.VERSION_FILE] = problem
            with self.assertRaisesRegex(ValueError, text):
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
