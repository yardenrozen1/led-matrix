"""Runs the built-in self-check of every brain module.

Run:  .venv\\Scripts\\python check_all.py
"""
import importlib
import sys

MODULES = ["pixelfont", "widgets", "beat", "lights", "party", "now_playing", "listen", "recognize", "settings", "modes", "renderer", "sources", "board", "state", "server", "pin"]

if __name__ == "__main__":
    failed = False
    for name in MODULES:
        try:
            importlib.import_module(name).self_check()
            print(f"{name} OK")
        except Exception as error:
            failed = True
            print(f"{name} FAILED: {error!r}")
    sys.exit(1 if failed else 0)
