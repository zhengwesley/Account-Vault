import os
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from pykeepass import PyKeePass, create_database
from PySide6.QtCore import QLockFile

LINKS = ("注册来源", "登录来源", "恢复来源")


class Conflict(Exception):
    pass


def atomic(path, data, replace=False):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            if replace:
                os.replace(temp, path)
            else:
                os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)


class Vault:
    def __init__(self, path, password, new=False):
        self.path = Path(path).resolve()
        self.backup = None
        if new:
            if len(password.strip()) < 12:
                raise ValueError("主密码至少需要 12 个字符")
            stream = BytesIO()
            create_database(stream, password=password)
            atomic(self.path, stream.getvalue())
        self.raw = self.path.read_bytes()
        self.db = PyKeePass(BytesIO(self.raw), password=password)
        if self.db.version[0] != 4:
            raise ValueError("仅支持 KDBX 4")
        self.index()

    def index(self):
        trash = self.db.recyclebin_group
        self.entries = {}
        for e in self.db.entries:
            group = e.parentgroup
            while group is not None and group != trash:
                group = group.parentgroup
            if group is None:
                self.entries[str(e.uuid)] = e

    def save(self, key, title, user, password, fields):
        if not title.strip() or not user.strip():
            raise ValueError("请填写名称和账号")
        for value in (title, user, password, *fields.values()):
            if any(ord(c) < 32 or c in "\ufffe\uffff" for c in value):
                raise ValueError("字段包含控制字符")
        if key:
            e = self.entries[key]
            e.save_history()
            e.title = title
            e.username = user
            e.password = password
            e.touch(modify=True)
        else:
            e = self.db.add_entry(
                self.db.root_group, title, user, password, force_creation=True
            )
        for name, value in fields.items():
            protected = name in e.custom_properties and e.is_custom_property_protected(
                name
            )
            e.set_custom_property(
                name, value, protect=protected or name in ("辅助邮箱", "绑定手机")
            )
        self.commit()
        return str(e.uuid)

    def delete(self, key):
        if any(
            e.custom_properties.get(link) == key
            for e in self.entries.values()
            for link in LINKS
        ):
            raise ValueError("其他账号依赖此账号，请先解除关联")
        self.db.trash_entry(self.entries[key])
        self.commit()

    def commit(self):
        lock = QLockFile(str(self.path) + ".avlock")
        try:
            buf = BytesIO()
            self.db.save(buf)
            data = buf.getvalue()
            checked = PyKeePass(BytesIO(data), password=self.db.password)
            if not lock.tryLock(0) or self.path.read_bytes() != self.raw:
                raise Conflict()
            directory = self.path.parent / (self.path.name + ".backups")
            directory.mkdir(mode=0o700, exist_ok=True)
            self.backup = directory / datetime.now().strftime("%Y%m%d-%H%M%S-%f.kdbx")
            atomic(self.backup, self.raw)
            if self.path.read_bytes() != self.raw:
                raise Conflict()
            atomic(self.path, data, True)
            self.db = checked
            self.raw = data
        except Exception:
            self.db = PyKeePass(BytesIO(self.raw), password=self.db.password)
            raise
        finally:
            if lock.isLocked():
                lock.unlock()
            self.index()
