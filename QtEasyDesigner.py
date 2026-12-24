"""Stable entry point for desktop users, the PyCharm plugin and frozen builds."""

import os
import sys


def main():
    # Explicit child mode only. Opening a design or using F5 never executes code.
    if len(sys.argv) == 3 and sys.argv[1] == "--run-project":
        from designer.runtime.embedded import run_entry

        return run_entry(sys.argv[2])
    if "test" in sys.argv[1:]:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if "--legacy" in sys.argv:
        if getattr(sys, "frozen", False):
            raise SystemExit("经典版仅支持从源码运行，2.0 可直接打开旧工程。")
        import runpy

        sys.argv.remove("--legacy")
        runpy.run_module("classic_designer", run_name="__main__")
        return 0
    from designer.application import run

    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
