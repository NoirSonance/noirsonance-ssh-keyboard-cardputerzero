#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["NOIRSONANCE_DATA_DIR"] = str(ROOT / ".preview-data")
os.environ["NOIRSONANCE_KEYBOARD_CONFIG"] = str(ROOT / ".preview-data" / "config.json")

from app import SSHKeyboardApp
from noir_runtime import render_png


def main():
    target = ROOT / "packaging" / "store" / "screenshots"
    target.mkdir(parents=True, exist_ok=True)
    app = SSHKeyboardApp()
    app.ip = "device.local"
    app.ready = lambda: True
    render_png(app.render(), str(target / "home.png"))
    app.mode = "edit"
    render_png(app.render(), str(target / "customize.png"))


if __name__ == "__main__":
    main()
