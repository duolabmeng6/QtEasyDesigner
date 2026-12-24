"""Child process boundaries for the packaged and source builds."""

import os
import sys
from contextlib import contextmanager

from PySide6.QtCore import QProcessEnvironment


def child_environment(*, embedded=False):
    env = QProcessEnvironment.systemEnvironment()
    env.insert("PYTHONIOENCODING", "utf-8")
    env.insert("PYTHONUTF8", "1")
    if not embedded:
        for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__"):
            env.remove(key)
    if getattr(sys, "frozen", False) and not embedded:
        for key in ("LD_LIBRARY_PATH", "LIBPATH", "DYLD_LIBRARY_PATH"):
            if env.contains(key + "_ORIG"):
                env.insert(key, env.value(key + "_ORIG"))
            else:
                env.remove(key)
        for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
            env.remove(key)
        root = os.path.normcase(
            os.path.abspath(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
        )
        parts = env.value("PATH").split(os.pathsep)
        env.insert(
            "PATH",
            os.pathsep.join(
                p
                for p in parts
                if p and not (os.path.normcase(os.path.abspath(p)) + os.sep).startswith(root + os.sep)
            ),
        )
    return env


@contextmanager
def external_libraries():
    """Don't pass the PyInstaller bootloader's DLL directory to an installed Python/editor."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes

        set_directory = ctypes.windll.kernel32.SetDllDirectoryW
        set_directory(None)
        try:
            yield
        finally:
            set_directory(sys._MEIPASS)
    else:
        yield
