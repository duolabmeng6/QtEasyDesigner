"""Assemble the preview downloads from the checked-out revision and pinned submodules."""

import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from designer.project.storage import Project
from designer.templates import login

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist" / "preview"


def tracked(directory, *paths):
    names = subprocess.check_output(["git", "ls-files", "-z", "--", *paths], cwd=directory)
    for name in names.decode("utf-8").split("\0"):
        if not name:
            continue
        path = directory / name
        if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts:
            yield path


def sources():
    # GitHub's default source archive omits submodule contents. Include the
    # runtime sources explicitly, without any Git metadata or build caches.
    files = set(tracked(ROOT))
    files.update(tracked(ROOT / "qtefun", "*.py", "README.md"))
    files.update(tracked(ROOT / "pyefun", "pyefun/*.py", "LICENSE", "README.md"))
    files.update(tracked(ROOT / "qtAutoUpdateApp", "自动更新模块", "README.md"))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    with ZipFile(OUTPUT / "QtEasyDesigner-source.zip", "w", ZIP_DEFLATED) as archive:
        for path in sorted(files):
            if path.name.startswith(".env") or path.suffix in {".pyc", ".p12", ".key", ".pem"}:
                continue
            archive.write(path, Path("QtEasyDesigner") / path.relative_to(ROOT))
        archive.writestr(
            "QtEasyDesigner/版本信息.txt", f"源码提交 {commit}\n启动方式见 README.md。\n"
        )


def example(folder):
    doc = login()
    doc.root.children[-1].props["标题"] = "打招呼"
    project = Project.plan(doc, folder / "登录窗口.json").commit()
    path = project.app
    code = path.read_text(encoding="utf-8")
    handler = (
        "        账号 = self.账号编辑框.内容.strip()\n"
        '        self.登录按钮.标题 = f"你好，{账号}" if 账号 else "请先输入账号"'
    )
    path.write_text(code.replace("        pass", handler, 1), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """from app_登录窗口 import QApplication, MainWin
app = QApplication([])
window = MainWin()
window.ui.账号编辑框.setText("小明")
window.ui.登录按钮.click()
assert window.ui.登录按钮.text() == "你好，小明"
""",
        ],
        cwd=folder,
        env={**os.environ, "PYTHONPATH": "", "QT_QPA_PLATFORM": "offscreen"},
        check=True,
        timeout=30,
    )
    files = [folder / name for name in project.snapshot]
    files.extend(sorted((folder / "qtefun").rglob("*.py")))
    with ZipFile(OUTPUT / "QtEasyDesigner-Login-Example.zip", "w", ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, Path("LoginExample") / file.relative_to(folder))


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sources()
    with tempfile.TemporaryDirectory() as tmp:
        example(Path(tmp))
    with tarfile.open(OUTPUT / "QtEasyDesigner-Linux-x86_64.tar.gz", "w:gz") as archive:
        archive.add(ROOT / "dist" / "QtEasyDesigner", "QtEasyDesigner")
    for file in OUTPUT.glob("*.zip"):
        with ZipFile(file) as archive:
            if damaged := archive.testzip():
                raise RuntimeError(f"压缩包文件损坏 {damaged}")


if __name__ == "__main__":
    main()
