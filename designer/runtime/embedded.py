"""Run an explicitly trusted form in a separate copy of the packaged application."""

import os
import runpy
import sys
import traceback
from pathlib import Path


def _redirected_stream(fd):
    # A windowed bootloader has no console. QProcess supplies pipes even then.
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        handle = ctypes.windll.kernel32.GetStdHandle
        handle.restype = wintypes.HANDLE
        raw = handle(-10 - fd)
        if not raw or raw == wintypes.HANDLE(-1).value:
            return None
        fd = msvcrt.open_osfhandle(raw, os.O_WRONLY | os.O_BINARY)
    return open(fd, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)


def run_entry(filename):
    path = Path(filename)
    if not path.is_absolute() or not path.name.startswith("app_") or path.suffix != ".py":
        return 2
    for fd, name in [(1, "stdout"), (2, "stderr")]:
        stream = getattr(sys, name)
        try:
            if stream is None:
                setattr(sys, name, _redirected_stream(fd))
            elif hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (OSError, ValueError):
            pass
    try:
        os.chdir(path.parent)
        sys.argv[:] = [str(path)]
        sys.path.insert(0, str(path.parent))
        runpy.run_path(str(path), run_name="__main__")
    except Exception:  # noqa: BLE001 - report arbitrary project errors in the output dock
        traceback.print_exc()
        return 1
    return 0
