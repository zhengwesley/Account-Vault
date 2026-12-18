import secrets

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from vault import LINKS

PLATFORMS = [
    "Google",
    "Microsoft",
    "GitHub",
    "Apple",
    "OpenAI",
    "Telegram",
    "Cloudflare",
]


def button(name, action, style=""):
    b = QPushButton(name)
    b.setObjectName(style)
    b.clicked.connect(action)
    b.setAutoDefault(False)
    return b


def label(text, style=""):
    l = QLabel(text)
    l.setTextFormat(Qt.PlainText)
    l.setObjectName(style)
    return l


def row(*widgets):
    box = QHBoxLayout()
    for w in widgets:
        if w is None:
            box.addStretch()
        else:
            box.addWidget(w)
    return box


def combo(options, current):
    c = QComboBox()
    c.addItems(options)
    if current and current not in options:
        c.addItem(current)
    if current:
        c.setCurrentText(current)
    return c


def secret():
    p = QLineEdit()
    p.setEchoMode(QLineEdit.Password)
    return p


def reveal(p):
    p.setEchoMode(
        QLineEdit.Normal if p.echoMode() == QLineEdit.Password else QLineEdit.Password
    )


class Editor(QDialog):
    def __init__(self, parent, key):
        super().__init__(parent)
        self.key = key
        self.setWindowTitle("账号资料")
        self.resize(570, 475)
        entries = parent.vault.entries
        e = entries.get(key)
        d = e.custom_properties if e else {}
        layout = QVBoxLayout(self)
        layout.addWidget(label("编辑账号" if key else "添加账号", "heading"))
        tabs = QTabWidget()
        layout.addWidget(tabs)

        def page(name):
            w = QWidget()
            tabs.addTab(w, name)
            form = QFormLayout(w)
            form.setSpacing(12)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            return form

        form = page("基本资料")
        self.fields = {}
        for name, options in [
            ("平台", PLATFORMS),
            ("名称", None),
            ("账号", None),
            ("密码", None),
            ("用途", None),
            ("标签", None),
            ("重要程度", ["普通", "重要", "核心"]),
            ("状态", ["正常", "待检查", "停用"]),
        ]:
            if name == "平台" and e and not d.get(name):
                d[name] = "其他"
            w = combo(options, d.get(name)) if options else QLineEdit(d.get(name) or "")
            self.fields[name] = w
            if name == "平台":
                w.setEditable(True)
                w.setInsertPolicy(QComboBox.NoInsert)
            if name == "密码":
                w.setEchoMode(QLineEdit.Password)
                self.pw = w
                form.addRow(
                    name,
                    row(
                        w,
                        button("显隐", lambda: reveal(self.pw)),
                        button(
                            "生成", lambda: self.pw.setText(secrets.token_urlsafe(18))
                        ),
                    ),
                )
            else:
                form.addRow(name, w)
        if e:
            for name, value in [
                ("名称", e.title),
                ("账号", e.username),
                ("密码", e.password),
            ]:
                self.fields[name].setText(value or "")
        self.fields["名称"].setPlaceholderText("例如：个人主账号")
        self.fields["标签"].setPlaceholderText("工作、开发、订阅")
        self.fields["平台"].setToolTip("可直接输入任意平台名称")
        form = page("安全与关联")
        for name in ["辅助邮箱", "绑定手机", "两步验证"]:
            w = QLineEdit(d.get(name) or "")
            self.fields[name] = w
            form.addRow(name, w)
        self.fields["两步验证"].setPlaceholderText("记录方式，例如安全密钥")
        for name in LINKS:
            c = QComboBox()
            c.addItem("未关联", "")
            for uid, other in entries.items():
                if key != uid:
                    c.addItem(f"{other.title} · {other.username}", uid)
            if d.get(name):
                if c.findData(d[name]) < 0:
                    c.addItem("来源不可用", d[name])
                c.setCurrentIndex(c.findData(d[name]))
            self.fields[name] = c
            form.addRow(name, c)
        form.addRow(
            label(
                "来源指本账号依赖的其他账号，例如用于登录 GitHub 的 Google 账号。",
                "muted",
            )
        )
        self.fields["平台"].currentTextChanged.connect(self.template)
        self.template(self.fields["平台"].currentText())
        self.error = label("", "danger")
        layout.addLayout(
            row(
                self.error,
                None,
                button("取消", self.reject),
                button("保存账号", self.accept, "primary"),
            )
        )

    def template(self, name):
        self.fields["用途"].setPlaceholderText(
            "例如：Gmail、Gemini、Google Cloud"
            if name == "Google"
            else "例如：工作、开发、个人"
        )
        self.fields["账号"].setPlaceholderText(
            "name@gmail.com" if name == "Google" else "邮箱、手机号或用户名"
        )

    def accept(self):
        d = {
            n: (
                w.currentData()
                if n in LINKS
                else w.currentText()
                if isinstance(w, QComboBox)
                else w.text()
            )
            for n, w in self.fields.items()
        }
        if not all(d[n].strip() for n in ("平台", "名称", "账号")):
            self.error.setText("请填写平台、名称和账号")
            return
        self.values = (self.key, d.pop("名称"), d.pop("账号"), d.pop("密码"), d)
        super().accept()
