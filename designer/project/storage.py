"""Transactional saves for the small, fixed set of files belonging to one form."""

import errno
import json
import os
import shutil
import stat
import sys
from dataclasses import dataclass
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLockFile

from designer.codegen.generator import generate, unmodified
from designer.codegen.source import Application
from designer.core.document import DesignError, Document, identifier
from designer.project.assets import for_directory
from designer.project.serialization import dumps, loads

RUNTIME = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "qtefun"


def design_path(path):
    path = Path(path).expanduser().absolute()
    if path.suffix.lower() == ".py":
        for prefix in ("ui_", "app_", "bind_"):
            if path.stem.startswith(prefix):
                return path.with_name(path.stem[len(prefix) :] + ".json")
        raise DesignError("请选择设计文件或对应的 ui_、bind_、app_ 文件。")
    if path.suffix.lower() != ".json":
        raise DesignError("请选择 .json 设计文件。")
    return path


def _names(path):
    return [path.name, *(prefix + path.stem + ".py" for prefix in ("ui_", "bind_", "app_"))]


def _read(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        raise DesignError(f"为保护原文件，请直接打开实际文件：{path}")
    if not stat.S_ISREG(mode):
        raise DesignError(f"目标不是文件：{path}")
    return path.read_bytes()


def _snapshot(path):
    return {name: _read(path.parent / name) for name in _names(path)}


def _digest(data):
    return None if data is None else sha256(data).hexdigest()


def _save_file(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _directory(path, kind):
    folder = path.parent / (".qted-" + path.stem + "." + kind)
    if folder.is_symlink():
        raise DesignError(f"恢复目录不能是符号链接：{folder}")
    return folder


class InterruptedSave(DesignError):
    pass


def _lock(path):
    lock = QLockFile(str(_directory(path, "lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error() == QLockFile.LockError.PermissionError:
            raise PermissionError(
                errno.EACCES, "工程目录不可写，请检查文件夹权限或另存为。", str(path.parent)
            )
        raise DesignError("文件被其他设计器锁定或所在目录不可写，请稍后重试或另存为。")
    return lock


def _record(path, folder):
    """Accept only exact, self-consistent journals generated for this document."""
    if not folder.is_dir() or folder.is_symlink():
        raise DesignError(f"请检查恢复目录：{folder}")
    try:
        changes = json.loads(_read(folder / "changes.json") or b"")
        if not isinstance(changes, dict) or not changes:
            raise ValueError
        expected = {"changes.json"}
        record = {}
        for name, pair in changes.items():
            if name not in _names(path) or not isinstance(pair, list) or len(pair) != 2:
                raise ValueError
            before = _read(folder / name)
            if before is not None:
                expected.add(name)
            if (
                _digest(before) != pair[0]
                or not isinstance(pair[1], str)
                or len(pair[1]) != 64
                or len(bytes.fromhex(pair[1])) != 32
                or pair[0] == pair[1]
            ):
                raise ValueError
            record[name] = (before, pair[1])
        if expected != {file.name for file in folder.iterdir()}:
            raise ValueError
        return record
    except (ValueError, TypeError, RecursionError) as exc:
        raise DesignError(f"无法验证恢复记录，请检查备份：{folder}") from exc


def _restore(path):
    """Validate the entire set before touching a target. Recovery is repeatable."""
    folder = _directory(path, "pending")
    if not folder.exists():
        return
    restore = []
    for name, (before, after) in _record(path, folder).items():
        target = path.parent / name
        now = _read(target)
        if now == before:
            continue
        if _digest(now) != after:
            raise DesignError(f"{name} 同时被外部修改，请手动核对备份：{folder}")
        restore.append((target, before, now))
    with TemporaryDirectory(prefix=".qted-restore-", dir=path.parent) as tmp:
        for target, before, now in restore:
            if _read(target) != now:
                raise DesignError(f"{target.name} 在恢复期间被修改，请检查备份：{folder}")
            if before is None:
                target.unlink()
            else:
                temp = Path(tmp) / target.name
                _save_file(temp, before)
                shutil.copymode(folder / target.name, temp)
                os.replace(temp, target)
        # Detach only the verified journal. A crash during cleanup is harmless.
        _record(path, folder)
        folder.rename(Path(tmp) / "done")


def recover(path):
    path = design_path(path)
    lock = _lock(path)
    try:
        _restore(path)
    finally:
        lock.unlock()


def _prepare_runtime(directory, stage):
    """Only install absent runtime sources. Never overwrite a project's own qtefun."""
    target = directory / "qtefun"
    if target.exists() or target.is_symlink():
        if not (target / "组件" / "主窗口.py").is_file():
            raise DesignError(f"已有 qtefun 不完整，未覆盖。请检查 {target}")
        return False
    if not (RUNTIME / "组件" / "主窗口.py").is_file():
        raise DesignError("缺少 qtefun 子模块，请初始化子模块，或为新窗口选择原生模式。")
    for subdir in (Path("."), Path("组件")):
        dest = stage / "qtefun" / subdir
        dest.mkdir(parents=True, exist_ok=True)
        for file in (RUNTIME / subdir).glob("*.py"):
            shutil.copyfile(file, dest / file.name)
    return True


def _write_group(path, before, changes, chinese):
    pending, backup = _directory(path, "pending"), _directory(path, "backup")
    if pending.exists():
        raise InterruptedSave(f"检测到中断的保存：{pending}")
    if not changes and (not chinese or (path.parent / "qtefun" / "组件" / "主窗口.py").is_file()):
        return
    if backup.exists() and changes:
        _record(path, backup)
    # Nothing can be published until all outputs and rollback data are complete.
    with TemporaryDirectory(prefix=".qted-stage-", dir=path.parent) as tmp:
        stage = Path(tmp)
        saved = stage / "previous"
        saved.mkdir()
        copy_runtime = chinese and _prepare_runtime(path.parent, stage)
        journal = {}
        for name, content in changes.items():
            old = before[name]
            _save_file(stage / name, content)
            if old is not None:
                target = path.parent / name
                if not target.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
                    raise DesignError(f"{name} 是只读文件，请另存为。")
                _save_file(saved / name, old)
                shutil.copymode(target, saved / name)
                shutil.copymode(target, stage / name)
            journal[name] = [_digest(old), _digest(content)]
        _save_file(saved / "changes.json", json.dumps(journal).encode())
        if _snapshot(path) != before:
            raise DesignError("工程在准备保存期间发生变化，已取消写入。")
        if copy_runtime:
            (stage / "qtefun").rename(path.parent / "qtefun")
        if not changes:
            return
        saved.rename(pending)
        try:
            for name in changes:
                if _read(path.parent / name) != before[name]:
                    raise DesignError(f"{name} 在写入前被修改。")
                os.replace(stage / name, path.parent / name)
            if backup.exists():
                _record(path, backup)
                backup.rename(stage / "obsolete")
            pending.rename(backup)
        except Exception:
            _restore(path)
            raise


@dataclass
class SavePlan:
    path: Path
    before: dict[str, bytes | None]
    changes: dict[str, bytes]
    chinese: bool
    notices: list[str]

    def diff(self):
        lines = []
        for name, data in self.changes.items():
            old = self.before[name]
            if old is not None:
                lines.extend(
                    unified_diff(
                        old.decode("utf-8-sig", "replace").splitlines(),
                        data.decode("utf-8-sig").splitlines(),
                        "原文件/" + name,
                        "拟保存/" + name,
                        lineterm="",
                    )
                )
        return "\n".join(lines)

    def commit(self, *, confirmed=False):
        if self.notices and not confirmed:
            raise DesignError("\n".join(self.notices))
        lock = _lock(self.path)
        try:
            if _snapshot(self.path) != self.before:
                raise DesignError("确认期间文件被修改，请重新保存并核对差异。")
            _write_group(self.path, self.before, self.changes, self.chinese)
            return Project(self.path, {**self.before, **self.changes})
        finally:
            lock.unlock()


@dataclass
class Project:
    path: Path
    snapshot: dict[str, bytes | None]

    @classmethod
    def open(cls, path):
        path = design_path(path)
        if _directory(path, "pending").exists():
            raise InterruptedSave(f"检测到上次保存中断，是否恢复到保存前的版本？\n{path}")
        files = _snapshot(path)
        if files[path.name] is None:
            raise DesignError(f"设计文件不存在：{path}")
        return cls(path, files), loads(files[path.name])

    @property
    def app(self):
        return self.path.with_name("app_" + self.path.stem + ".py")

    def application(self):
        data = _read(self.app)
        return Application(data.decode("utf-8-sig")) if data is not None else None

    @staticmethod
    def plan(doc: Document, path, previous=None):
        path = design_path(path)
        identifier(path.stem, "文件名")
        try:
            is_dir = stat.S_ISDIR(path.parent.stat().st_mode)
        except FileNotFoundError:
            is_dir = False
        if not is_dir:
            raise DesignError(f"目标目录不存在：{path.parent}")
        if _directory(path, "pending").exists():
            raise InterruptedSave("存在未完成的保存，请先重新打开原文件并恢复。")
        before = _snapshot(path)
        notices = []
        existing = previous is not None and previous.path == path
        appname = "app_" + path.stem + ".py"
        if existing:
            for name, old in previous.snapshot.items():
                if before[name] != old:
                    if name == appname and before[name] is not None:
                        notices.append(f"{name} 已在外部编辑。将保留磁盘上的最新版并合并缺少的事件。")
                    else:
                        raise DesignError(f"{name} 在外部发生变化。请重新打开，或另存到空目录。")
        elif any(data is not None for data in before.values()):
            raise DesignError("目标已有同名设计或 Python 文件，请更换名称或选择空目录。")
        current = before[appname]
        startup = None
        if previous:
            if doc.version == 1:
                startup = loads(previous.snapshot[previous.path.name]).root.events.get("创建完毕")
            if not existing:
                original = _read(previous.app)
                if original is not None:
                    current = _copy_app(previous, path, doc.version, original)
                elif previous.snapshot[previous.app.name] is not None:
                    raise DesignError(f"{previous.app.name} 已在外部移走，请先找回业务文件再另存。")
        doc.validate()
        doc = for_directory(doc, path.parent, previous.path.parent if previous else None)
        # A user-owned qtefun can predate support for some widgets. Inspect
        # filenames only, without importing or modifying code in the project.
        runtime = path.parent / "qtefun"
        wrappers = None
        if doc.mode == "中文" and runtime.is_dir():
            wrappers = {p.stem for p in (runtime / "组件").glob("*.py") if p.is_file()}
        output = generate(doc, path.stem, current, startup=startup, available_wrappers=wrappers)
        output[path.name] = dumps(doc)
        changes = {k: v for k, v in output.items() if before[k] != v}
        for name in changes:
            if before[name] is None or name == path.name:
                continue
            if name == appname:
                notices.append(f"{name} 需要更新生成区或追加事件方法，请核对差异。")
            elif not unmodified(before[name]):
                notices.append(f"{name} 是旧版文件或曾被手动修改。保存将重新生成此文件，请核对差异。")
        return SavePlan(path, before, changes, doc.mode == "中文", notices)


def _copy_app(previous, path, version, data):
    """When copying a project, carry business code over; never discard it on migration."""
    app = Application(data.decode("utf-8-sig"))
    if version == 1:
        return data
    old = loads(previous.snapshot[previous.path.name])
    text = (
        app.migrate(path.stem, old.root.events.get("创建完毕"))
        if old.version == 1
        else app.retarget(previous.path.stem, path.stem)
    )
    return (b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b"") + text.encode()
