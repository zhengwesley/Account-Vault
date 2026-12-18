import gc
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from editor import Editor, button, label, reveal, row, secret
from vault import LINKS, Conflict, Vault, atomic


class Window(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("屿册   /   账号资产管理器")
        self.resize(970, 664)
        self.vault = None
        self.timer = QTimer(self)
        self.timer.setInterval(300000)
        self.timer.timeout.connect(self.lock)
        self.clip = QTimer(self)
        self.clip.setSingleShot(True)
        self.clip.timeout.connect(self.clear_clip)
        QApplication.instance().installEventFilter(self)
        home = QWidget()
        self.addWidget(home)
        lay = QVBoxLayout(home)
        lay.addStretch()
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(460)
        form = QVBoxLayout(card)
        form.setContentsMargins(36, 34, 36, 36)
        form.setSpacing(16)
        form.addWidget(label("◈   屿册     /     ACCOUNT VAULT", "brand"))
        form.addWidget(label("个人账号资产库", "title"))
        form.addWidget(
            label("本地存储   ·   KDBX 加密   ·   5 分钟无操作自动锁定", "muted")
        )
        self.path = QLineEdit()
        self.path.setReadOnly(True)
        self.path.setPlaceholderText("选择一个 .kdbx 文件")
        form.addWidget(self.path)
        form.addLayout(
            row(
                button("打开已有库", lambda: self.choose(False)),
                button("＋ 新建密码库", lambda: self.choose(True)),
                button("从备份恢复", self.restore),
            )
        )
        self.master = secret()
        self.master.setPlaceholderText("主密码")
        self.confirm = secret()
        self.confirm.setPlaceholderText("再次输入主密码")
        self.confirm.hide()
        self.new = False
        self.enter = button("解锁", self.unlock, "primary")
        self.enter.setMinimumHeight(44)
        for w in [self.master, self.confirm]:
            form.addWidget(w)
            w.returnPressed.connect(self.unlock)
        self.msg = label("", "danger")
        self.msg.setWordWrap(True)
        form.addWidget(self.msg)
        form.addWidget(self.enter)
        lay.addWidget(card, 0, Qt.AlignCenter)
        lay.addStretch()

    def eventFilter(self, obj, event):
        if (
            event.type()
            in (
                QEvent.KeyPress,
                QEvent.MouseButtonPress,
                QEvent.Wheel,
                QEvent.MouseMove,
            )
            and self.vault
        ):
            self.timer.start()
        return False

    def choose(self, new):
        picker = QFileDialog.getSaveFileName if new else QFileDialog.getOpenFileName
        path = picker(
            self, "新建密码库" if new else "打开密码库", "", "KeePass (*.kdbx)"
        )[0]
        if not path:
            return
        if new and not path.lower().endswith(".kdbx"):
            path += ".kdbx"
        self.path.setText(path)
        self.new = new
        self.confirm.setVisible(new)
        self.enter.setText("创建并解锁" if new else "解锁")
        self.master.clear()
        self.confirm.clear()
        self.master.setFocus()
        self.msg.setText(
            "请使用至少 12 个字符的独有长密码，遗失后无法找回。" if new else ""
        )
        return True

    def restore(self):
        src = QFileDialog.getOpenFileName(self, "选择加密备份", "", "KeePass (*.kdbx)")[
            0
        ]
        if not src:
            return
        if not self.choose(True):
            return
        try:
            atomic(Path(self.path.text()), Path(src).read_bytes())
        except OSError:
            self.msg.setText("恢复失败，请选择不存在的新文件。")
            return
        self.new = False
        self.confirm.hide()
        self.enter.setText("解锁")
        self.msg.setText("已复制备份，请使用备份时的主密码。")

    def unlock(self):
        if not self.path.text():
            self.msg.setText("请先打开或新建密码库")
            return
        if self.new and self.master.text() != self.confirm.text():
            self.msg.setText("两次输入不一致")
            return
        try:
            self.vault = Vault(self.path.text(), self.master.text(), self.new)
        except FileExistsError:
            self.msg.setText("已有同名文件，请换一个文件名")
            return
        except Exception as error:  # noqa: BLE001 - handle malformed vaults without logging any decrypted fields
            self.msg.setText(
                (
                    "创建失败，请检查路径和密码长度"
                    if self.new
                    else "无法打开，请检查主密码、文件格式和权限"
                )
                + f"（{type(error).__name__}）"
            )
            return
        finally:
            self.master.clear()
            self.confirm.clear()
        self.new = False
        self.confirm.hide()
        self.enter.setText("解锁")
        self.msg.clear()
        self.build()
        self.timer.start()

    def build(self):
        page = QWidget()
        self.addWidget(page)
        self.setCurrentWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(18)
        layout.addLayout(
            row(
                label("◈   屿册", "title"),
                label("  /   " + self.vault.path.name, "muted"),
                None,
                button("＋ 添加账号", lambda: self.edit(None), "primary"),
                button("锁定", self.lock),
            )
        )
        content = QHBoxLayout()
        layout.addLayout(content, 1)
        content.setSpacing(18)
        side = QVBoxLayout()
        content.addLayout(side, 2)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索平台、账号、用途、标签…")
        side.addWidget(self.search)
        self.list = QListWidget()
        side.addWidget(self.list)
        self.count = label("", "muted")
        side.addWidget(self.count)
        card = QFrame()
        card.setObjectName("card")
        content.addWidget(card, 3)
        panel = QVBoxLayout(card)
        panel.setContentsMargins(25, 24, 25, 24)
        panel.setSpacing(16)
        self.meta = label("", "brand")
        self.name = label("", "heading")
        self.name.setWordWrap(True)
        panel.addWidget(self.meta)
        panel.addWidget(self.name)
        self.info = QWidget()
        self.info.setObjectName("info")
        panel.addWidget(self.info)
        f = QFormLayout(self.info)
        f.setContentsMargins(0, 0, 0, 0)
        f.setSpacing(12)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.values = {}
        for n in [
            "账号",
            "密码",
            "用途",
            "标签",
            "辅助邮箱",
            "绑定手机",
            "两步验证",
            *LINKS,
            "依赖此账号",
        ]:
            w = secret() if n == "密码" else label("")
            self.values[n] = w
            if n == "密码":
                w.setReadOnly(True)
                f.addRow(
                    label(n, "muted"),
                    row(
                        w,
                        button("显隐", lambda: reveal(self.values["密码"])),
                        button("复制", self.copy_password),
                    ),
                )
            else:
                w.setTextInteractionFlags(Qt.TextSelectableByMouse)
                w.setWordWrap(True)
                f.addRow(label(n, "muted"), w)
        panel.addStretch()
        self.edit_btn = button("编辑资料", lambda: self.edit(self.current()), "primary")
        self.del_btn = button("移入回收站", self.remove, "danger")
        panel.addLayout(row(self.del_btn, None, self.edit_btn))
        self.status = label("保存时自动备份   ·   复制的密码将在 20 秒后清除", "muted")
        layout.addWidget(self.status)
        self.list.currentRowChanged.connect(self.detail)
        self.search.textChanged.connect(lambda: self.refresh())
        self.refresh()

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def refresh(self, key=None):
        self.list.clear()
        match = 0
        for uid, e in self.vault.entries.items():
            d = e.custom_properties
            platform = d.get("平台") or "其他"
            text = f"{e.title or '未命名'}    ·    {platform}\n{e.username or ''}"
            if (
                self.search.text().casefold()
                not in (
                    text
                    + " ".join(
                        d.get(n) or ""
                        for n in ["用途", "标签", "重要程度", "状态", "辅助邮箱"]
                    )
                ).casefold()
            ):
                continue
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, uid)
            self.list.addItem(item)
            if key == uid:
                match = self.list.count() - 1
        self.count.setText(
            f"显示 {self.list.count()}   /   共 {len(self.vault.entries)} 个账号"
        )
        self.list.setCurrentRow(match)
        self.detail()

    def detail(self):
        key = self.current()
        entries = self.vault.entries
        e = entries.get(key)
        for w in [self.info, self.edit_btn, self.del_btn]:
            w.setVisible(e is not None)
        if not e:
            self.meta.setText("账号资产")
            self.name.setText(
                "无匹配结果" if entries else "点击「添加账号」记录第一个账号"
            )
            return
        d = e.custom_properties
        self.meta.setText(
            "   /   ".join(
                d.get(n) or default
                for n, default in [
                    ("平台", "其他"),
                    ("重要程度", "普通"),
                    ("状态", "正常"),
                ]
            )
        )
        self.name.setText(e.title or "未命名")
        self.values["密码"].setEchoMode(QLineEdit.Password)
        d.update(
            {
                "账号": e.username,
                "密码": e.password,
                "依赖此账号": "、".join(
                    x.title or x.username or "未命名"
                    for x in entries.values()
                    if key in [x.custom_properties.get(l) for l in LINKS]
                ),
            }
        )
        for n, w in self.values.items():
            val = d.get(n)
            val = entries[val].title if n in LINKS and val in entries else val
            w.setText(val or ("" if n == "密码" else "—"))

    def edit(self, key):
        if key:
            entry = self.vault.entries[key]
            if any(
                any(c in (v or "") for c in "\n\r") or len(v or "") > 32767
                for v in (
                    entry.title,
                    entry.username,
                    entry.password,
                    *entry.custom_properties.values(),
                )
            ):
                self.status.setText("此条目含多行或超长字段，请在 KeePassXC 中编辑。")
                return
        dlg = Editor(self, key)
        if dlg.exec() and self.vault:
            self.change(self.vault.save, *dlg.values)
        dlg.deleteLater()

    def remove(self):
        key = self.current()
        if (
            QMessageBox.question(self, "确认删除", "将所选账号移入 KDBX 回收站？")
            == QMessageBox.Yes
            and self.vault
        ):
            self.change(self.vault.delete, key)

    def change(self, action, *args):
        try:
            key = action(*args)
        except Conflict:
            self.lock()
            self.msg.setText("文件已变化或正在写入，本次修改未保存。请重新解锁。")
            return
        except ValueError:
            self.status.setText(
                "请先解除其他账号对此账号的依赖。"
                if action == self.vault.delete
                else "无法保存，请检查输入内容。"
            )
            return
        except Exception as error:  # noqa: BLE001 - show only the exception type after vault rollback
            self.status.setText(
                f"保存失败，请检查文件权限和可用空间。（{type(error).__name__}）"
            )
            return
        self.search.clear()
        self.refresh(key)
        self.status.setText(
            "已保存   ·   上一版备份在同目录的 " + self.vault.path.name + ".backups"
        )

    def copy_password(self):
        data = QMimeData()
        data.setText(self.values["密码"].text())
        data.setData("application/x-kde-passwordManagerHint", b"secret")
        self.copied = data
        QApplication.clipboard().setMimeData(data)
        self.clip.start(20000)
        self.status.setText("已复制密码，20 秒后清除")

    def clear_clip(self):
        cb = QApplication.clipboard()
        data = cb.mimeData()
        if data and data is getattr(self, "copied", None):
            cb.clear()
        self.clip.stop()
        self.copied = None

    def lock(self):
        self.timer.stop()
        self.clear_clip()
        self.vault = None
        while QApplication.activeModalWidget():
            dialog = QApplication.activeModalWidget()
            dialog.reject()
            if dialog == QApplication.activeModalWidget():
                break
        page = self.currentWidget()
        self.setCurrentIndex(0)
        if self.indexOf(page) > 0:
            self.removeWidget(page)
            page.deleteLater()
        self.master.setFocus()
        gc.collect()

    def closeEvent(self, event):
        self.lock()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(Path(__file__).with_name("theme.qss").read_text())
    window = Window()
    window.show()
    sys.exit(app.exec())
