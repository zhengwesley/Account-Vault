import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog

from app import Window
from test_vault import PW

app = QApplication.instance() or QApplication([])


class Flow(unittest.TestCase):
    def test_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "demo.kdbx")
            w = Window()
            w.show()
            with patch.object(QFileDialog, "getSaveFileName", return_value=(path, "")):
                w.choose(True)
            w.master.setText(PW)
            w.confirm.setText(PW)
            w.unlock()

            def fill():
                d = app.activeModalWidget()
                d.fields["名称"].setText("示例账号")
                d.fields["账号"].setText("test@example.org")
                d.pw.setText("demo")
                d.accept()

            QTimer.singleShot(0, fill)
            w.edit(None)
            self.assertEqual(w.name.text(), "示例账号")
            w.search.setText("xyz")
            self.assertEqual(w.list.count(), 0)
            w.search.clear()
            w.copy_password()
            self.assertEqual(app.clipboard().text(), "demo")
            w.clear_clip()
            self.assertEqual(app.clipboard().text(), "")
            w.copy_password()
            app.clipboard().setText("other")
            w.clear_clip()
            self.assertEqual(app.clipboard().text(), "other")
            QTimer.singleShot(20, w.timer.timeout.emit)
            w.edit(w.current())
            self.assertIsNone(w.vault)
            self.assertEqual(w.currentIndex(), 0)
            dest = str(Path(tmp) / "restored.kdbx")
            with (
                patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")),
                patch.object(QFileDialog, "getSaveFileName", return_value=(dest, "")),
            ):
                w.restore()
            w.master.setText(PW)
            w.unlock()
            self.assertEqual(w.name.text(), "示例账号")
            w.close()
