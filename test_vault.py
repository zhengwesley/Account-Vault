import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from vault import Conflict, Vault

PW = "example-test-password"


class RoundTrip(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "test.kdbx"
        self.v = Vault(self.path, PW, new=True)

    def test_assets(self):
        a = self.v.save(
            None,
            "主账户",
            "abc@example.org",
            "test-secret",
            {"平台": "Google", "标签": "个人"},
        )
        b = self.v.save(None, "工作", "dev", "", {"平台": "GitHub", "登录来源": a})
        reopened = Vault(self.path, PW)
        self.assertEqual(reopened.entries[b].get_custom_property("登录来源"), a)
        self.assertNotIn(b"abc@example.org", self.path.read_bytes())
        with self.assertRaises(ValueError):
            reopened.delete(a)
        reopened.delete(b)
        self.assertNotIn(b, reopened.entries)
        self.assertIn(b, Vault(reopened.backup, PW).entries)
        with self.assertRaises(Conflict):
            self.v.delete(b)

    def test_password_and_edit(self):
        from pykeepass.exceptions import CredentialsError

        with self.assertRaises(CredentialsError):
            Vault(self.path, "wrong")
        with self.assertRaises(FileExistsError):
            Vault(self.path, PW, new=True)
        uid = self.v.save(
            None,
            "示例",
            "demo",
            "secret",
            {"平台": "Google", "辅助邮箱": "demo@example.org"},
        )
        self.v.save(uid, "改名", "demo", "changed", {"平台": "自定义"})
        e = Vault(self.path, PW).entries[uid]
        self.assertEqual(e.password, "changed")
        self.assertEqual(e.history[0].password, "secret")
        self.assertEqual(e.get_custom_property("辅助邮箱"), "demo@example.org")

    def test_failed_write(self):
        from unittest.mock import patch

        before = self.path.read_bytes()
        with patch("vault.atomic", side_effect=OSError), self.assertRaises(OSError):
            self.v.save(None, "测试", "demo", "sample", {})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.v.entries)

    def test_cli(self):
        cli = os.getenv("KEEPASSXC_CLI")
        if not cli:
            self.skipTest("set KEEPASSXC_CLI")
        key = self.v.save(
            None, "Demo", "abc@example.org", "test-secret", {"平台": "Google"}
        )

        def run(*cmd):
            return subprocess.check_output([cli, *cmd], text=True, input=PW + "\n")

        self.assertIn("Google", run("show", "-a", "平台", str(self.path), "Demo"))
        run("edit", "-u", "changed", str(self.path), "Demo")
        self.assertEqual(Vault(self.path, PW).entries[key].username, "changed")
