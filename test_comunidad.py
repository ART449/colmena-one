import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import bee


class Comunidad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name)
        cls.env = dict(os.environ, INBEEBOX_HOME=str(cls.base / "datos"))
        cls.cmd = [sys.executable, str(Path(__file__).with_name("bee.py"))]
        cls.key = json.loads(
            subprocess.check_output(
                cls.cmd + ["--json", "init", "--title", "Prueba", "--admin", "ADMIN"],
                env=cls.env,
            )
        )["key"]
        (cls.base / "key").write_text(cls.key)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cls.url = "http://127.0.0.1:" + str(port)
        cls.server = subprocess.Popen(
            cls.cmd + ["gui", "--port", str(port)],
            env=cls.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(cls.stop)
        for _ in range(100):
            try:
                bee.request(cls.url)
                break
            except OSError:
                time.sleep(0.05)
        cls.other = bee.request(
            cls.url, "ADMIN", cls.key, dict(op="add", name="Lector")
        )["key"]

    @classmethod
    def stop(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)

    def call(self, op, low=False, **kw):
        return bee.request(
            self.url,
            "LECTOR" if low else "ADMIN",
            self.other if low else self.key,
            dict(op=op, **kw),
        )

    def send(self):
        return self.call("send", base="A", centro="B", accion="C", veredicto="D")

    def cli(self, *args, stdin=""):
        return subprocess.run(
            self.cmd
            + [
                "--url",
                self.url,
                "--agent",
                "ADMIN",
                "--key-file",
                str(self.base / "key"),
                *args,
            ],
            input=stdin,
            text=True,
            capture_output=True,
            env=self.env,
            timeout=8,
        )

    def test_fresh_init_protected(self):
        self.assertNotEqual(
            self.cli("init", "--title", "Otro", "--admin", "B").returncode, 0
        )
        self.assertEqual(self.call("status")["title"], "Prueba")

    def test_health(self):
        self.assertEqual(bee.request(self.url)["status"], "ok")

    def test_key(self):
        with self.assertRaisesRegex(ValueError, "401"):
            bee.request(self.url, "ADMIN", "bad", {"op": "status"})

    def test_no_cross_channel(self):
        with self.assertRaisesRegex(ValueError, "403"):
            self.call("read", True, channel="ops")

    def test_no_escalation(self):
        with self.assertRaisesRegex(ValueError, "403"):
            self.call("add", True, name="OTRO")

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "409"):
            self.call("add", name="LECTOR")

    def test_bad_node(self):
        with self.assertRaisesRegex(ValueError, "422"):
            self.call("pulse", node="../x")

    def test_two_aliases(self):
        self.call("pulse", node="a")
        self.call("pulse", True, node="b")
        self.assertGreaterEqual(len(self.call("status")["nodes"]), 2)
        self.assertTrue(
            all(x["agent"] == "LECTOR" for x in self.call("status", True)["nodes"])
        )

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, "422"):
            self.call("send", base="x")

    def test_delivery_and_cursor(self):
        a = self.send()
        self.assertEqual(self.call("pending", True)[-1]["id"], a["id"])
        b = self.send()
        with self.assertRaisesRegex(ValueError, "409"):
            self.call("ack", True, id=a["id"])
        self.call("ack", True, id=b["id"])
        self.assertEqual(self.call("pending", True), [])
        self.assertTrue(self.call("pending"))

    def test_cli_json(self):
        self.assertEqual(json.loads(self.cli("--json", "status").stdout)["me"], "ADMIN")

    def test_tui(self):
        r = self.cli("tui", stdin="3\n\nq\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("LECTOR", r.stdout)

    def test_rotation_revocation(self):
        first = self.call("add", name="TEMP")["key"]
        second = json.loads(self.cli("--json", "rotate", "TEMP", "--confirm").stdout)[
            "key"
        ]
        with self.assertRaisesRegex(ValueError, "401"):
            bee.request(self.url, "TEMP", first, dict(op="status"))
        self.assertEqual(
            bee.request(self.url, "TEMP", second, dict(op="status"))["me"], "TEMP"
        )
        self.assertEqual(self.cli("revoke", "TEMP", "--confirm").returncode, 0)
        with self.assertRaisesRegex(ValueError, "401"):
            bee.request(self.url, "TEMP", second, dict(op="status"))

    def test_clock(self):
        import hub

        with (
            patch.object(hub, "seen", {}),
            patch.object(hub.time, "monotonic", side_effect=[1, 90, 91, 86401]),
        ):
            hub.signals("A", True, "n")
            self.assertEqual(hub.signals("A", True)[0]["state"], "reciente")
            self.assertEqual(hub.signals("A", True)[0]["state"], "sin señal reciente")
            self.assertFalse(hub.signals("A", True))

    def test_origin(self):
        import urllib.request as w

        with self.assertRaises(w.HTTPError) as e:
            w.urlopen(
                w.Request(
                    self.url + "/api",
                    b"{}",
                    {
                        "Origin": "https://example.org",
                        "Content-Type": "application/json",
                    },
                )
            )
        self.assertEqual(e.exception.code, 403)

    def test_listen(self):
        msg = self.send()
        p = subprocess.Popen(
            self.cmd
            + [
                "--url",
                self.url,
                "--agent",
                "ADMIN",
                "--key-file",
                str(self.base / "key"),
                "--json",
                "listen",
            ],
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            time.sleep(1)
        finally:
            p.terminate()
            out, err = p.communicate(timeout=5)
        self.assertIn(msg["id"], out, err)
        self.assertIn(msg["id"], [r["id"] for r in self.call("pending")])

    def test_keyboard(self):
        try:
            import pexpect, curses
        except ImportError:
            self.skipTest("Requiere pexpect y curses")
        child = pexpect.spawn(
            self.cmd[0],
            self.cmd[1:]
            + [
                "--url",
                self.url,
                "--agent",
                "ADMIN",
                "--key-file",
                str(self.base / "key"),
                "tui",
            ],
            env=dict(self.env, TERM="xterm-256color", BEE_PLAIN=""),
            encoding="utf8",
            timeout=5,
            dimensions=(28, 90),
        )
        try:
            child.expect("INBEEBOX")
            child.send("jj")
            child.sendline("")
            child.expect("LECTOR")
            child.sendline("")
            child.expect("INBEEBOX")
            child.send("q")
            child.expect(pexpect.EOF)
        finally:
            child.close(force=True)
        self.assertEqual(child.exitstatus, 0)

    def test_start(self):
        folder = self.base / "nueva"
        result = subprocess.run(
            self.cmd + ["start"],
            input="Otra\nOPERADOR\n",
            env=dict(self.env, INBEEBOX_HOME=str(folder)),
            text=True,
            capture_output=True,
            timeout=5,
        )
        self.assertTrue((folder / "colmena.json").exists())
        self.assertIn("OPERADOR", result.stdout)
        self.assertEqual(result.returncode, 130)

    def test_invalid_channel_and_secret(self):
        for channel in ("../privado", "secretos"):
            with self.assertRaisesRegex(ValueError, "403"):
                self.call("read", channel=channel)

    def test_plain_client_rejects_remote(self):
        with self.assertRaises(ValueError):
            bee.request("http://example.org", "ADMIN", "", {})

    def test_browser(self):
        if not os.getenv("BEE_TEST_BROWSER"):
            self.skipTest("Opcional. Define BEE_TEST_BROWSER y prepara Playwright.")
        from playwright.sync_api import sync_playwright

        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.environ["BEE_TEST_BROWSER"], args=["--disable-gpu"]
            )
            p = browser.new_page(viewport={"width": 390, "height": 844})
            p.set_default_timeout(4000)
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.goto(self.url)
            p.fill("[name=agent]", "ADMIN")
            p.fill("[name=key]", self.key)
            p.click("#login button")
            p.locator("[data-a=report]").first.click()
            p.fill("[name=node]", "movil")
            p.click("#pulse button")
            p.wait_for_selector("text=Señal aceptada", state="visible")
            self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), 390)
            p.click("[data-a=menu].mobile.round")
            p.click("nav [data-a=home]")
            p.click("[data-a=compose]")
            for f in ("base", "centro", "accion", "veredicto"):
                p.fill("[name=" + f + "]", "Prueba <b>literal</b>")
            p.click("#send button")
            p.wait_for_selector(".bubble")
            self.assertEqual(p.locator(".bubble b").count(), 0)
            self.assertIn("literal", self.call("pending", True)[-1]["content"])
            p.set_viewport_size({"width": 1366, "height": 900})
            p.click("nav [data-a=agents]")
            p.click("[data-a=add]")
            p.fill("[name=name]", "NUEVO")
            p.click("#add button")
            p.wait_for_selector("dialog pre")
            self.assertTrue(p.inner_text("dialog pre"))
            p.click("dialog [data-a=close]")
            p.click("footer [data-a=exit]")
            p.wait_for_selector("#login")
            self.assertFalse(errors, errors)
            browser.close()


if __name__ == "__main__":
    unittest.main()
