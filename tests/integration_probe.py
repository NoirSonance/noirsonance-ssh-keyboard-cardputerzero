#!/usr/bin/env python3
"""Verify that the SSH relay reaches the stable combined input device."""

from __future__ import annotations

import select
import subprocess
import time

from evdev import InputDevice, ecodes as e


def main():
    device = InputDevice("/dev/input/noirsonance-combined-kbd")
    subprocess.run(["noirsonance-keyboard", "--send-test"], check=True)
    deadline = time.monotonic() + 3
    observed = []
    while time.monotonic() < deadline:
        readable, _, _ = select.select([device.fd], [], [], 0.25)
        if not readable:
            continue
        for event in device.read():
            if event.type == e.EV_KEY and event.code == e.KEY_F12:
                observed.append(event.value)
        if observed[-2:] == [1, 0]:
            print("integration ok: SSH socket -> combined keyboard -> KEY_F12 down/up")
            return 0
    raise RuntimeError(f"F12 event did not reach combined keyboard: {observed}")


if __name__ == "__main__":
    raise SystemExit(main())
