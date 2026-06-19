#!/usr/bin/env python3
"""Expose one stable APPLaunch keyboard fed by physical and SSH inputs."""

from __future__ import annotations

import grp
import os
import select
import socket
import struct
import time
from pathlib import Path

from evdev import InputDevice, UInput, ecodes as e, list_devices


VIRTUAL_NAME = "NoirSonance Combined Keyboard"
STABLE_PATH = Path("/dev/input/noirsonance-combined-kbd")
APPLAUNCH_PATH = Path("/dev/input/by-path/platform-3f804000.i2c-event")
SSH_SOCKET = Path("/run/noirsonance-keyboard.sock")
PACKET = struct.Struct("!Hh")
REFRESH_SECONDS = 10.0

KEY_NAMES = """
KEY_ESC KEY_1 KEY_2 KEY_3 KEY_4 KEY_5 KEY_6 KEY_7 KEY_8 KEY_9 KEY_0
KEY_MINUS KEY_EQUAL KEY_BACKSPACE KEY_TAB KEY_Q KEY_W KEY_E KEY_R KEY_T
KEY_Y KEY_U KEY_I KEY_O KEY_P KEY_LEFTBRACE KEY_RIGHTBRACE KEY_ENTER
KEY_LEFTCTRL KEY_A KEY_S KEY_D KEY_F KEY_G KEY_H KEY_J KEY_K KEY_L
KEY_SEMICOLON KEY_APOSTROPHE KEY_GRAVE KEY_LEFTSHIFT KEY_BACKSLASH KEY_Z
KEY_X KEY_C KEY_V KEY_B KEY_N KEY_M KEY_COMMA KEY_DOT KEY_SLASH
KEY_RIGHTSHIFT KEY_KPASTERISK KEY_LEFTALT KEY_SPACE KEY_CAPSLOCK
KEY_F1 KEY_F2 KEY_F3 KEY_F4 KEY_F5 KEY_F6 KEY_F7 KEY_F8 KEY_F9 KEY_F10
KEY_NUMLOCK KEY_SCROLLLOCK KEY_KP7 KEY_KP8 KEY_KP9 KEY_KPMINUS KEY_KP4
KEY_KP5 KEY_KP6 KEY_KPPLUS KEY_KP1 KEY_KP2 KEY_KP3 KEY_KP0 KEY_KPDOT
KEY_F11 KEY_F12 KEY_KPENTER KEY_RIGHTCTRL KEY_KPSLASH KEY_SYSRQ
KEY_RIGHTALT KEY_HOME KEY_UP KEY_PAGEUP KEY_LEFT KEY_RIGHT KEY_END
KEY_DOWN KEY_PAGEDOWN KEY_INSERT KEY_DELETE KEY_LEFTMETA KEY_RIGHTMETA
KEY_COMPOSE KEY_POWER KEY_SLEEP KEY_WAKEUP KEY_FN
"""

KEY_CODES = sorted(
    code
    for name in KEY_NAMES.split()
    for code in [getattr(e, name, None)]
    if isinstance(code, int)
)
KEY_CODE_SET = set(KEY_CODES)

CARDPUTER_USB_NAMES = (
    "M5Stack StampS3 Keyboard",
    "Cardputer",
)

CARDPUTER_ADV_REMAP = {
    e.KEY_SEMICOLON: e.KEY_UP,
    e.KEY_COMMA: e.KEY_LEFT,
    e.KEY_DOT: e.KEY_DOWN,
    e.KEY_SLASH: e.KEY_RIGHT,
    e.KEY_GRAVE: e.KEY_ESC,
}

CARDPUTER_ADV_FN_REMAP = {
    e.KEY_BACKSPACE: e.KEY_DELETE,
}


def keyboard_candidates() -> dict[str, str]:
    paths: dict[str, str] = {}
    for path in list_devices():
        try:
            dev = InputDevice(path)
            name = dev.name or ""
            caps = dev.capabilities().get(e.EV_KEY, [])
            if not caps or name == VIRTUAL_NAME or name == "M5Stack CardKB2 UART":
                continue
            if (
                "XING WEI" in name
                or name == "CardKB2-016E"
                or any(marker in name for marker in CARDPUTER_USB_NAMES)
            ):
                paths[path] = name
        except OSError:
            continue
    return dict(sorted(paths.items()))


def event_path_for_virtual() -> str | None:
    for path in list_devices():
        try:
            if InputDevice(path).name == VIRTUAL_NAME:
                return path
        except OSError:
            continue
    return None


def point_stable_paths(target: str) -> None:
    STABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    APPLAUNCH_PATH.parent.mkdir(parents=True, exist_ok=True)
    for link in (STABLE_PATH, APPLAUNCH_PATH):
        try:
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(target)
        except OSError as error:
            print(f"failed to link {link}: {error}", flush=True)


def open_sources() -> dict[int, InputDevice]:
    opened: dict[int, InputDevice] = {}
    for path in keyboard_candidates():
        try:
            device = InputDevice(path)
            opened[device.fd] = device
            print(f"source {path}: {device.name}", flush=True)
        except OSError:
            continue
    return opened


def open_ssh_socket():
    SSH_SOCKET.parent.mkdir(parents=True, exist_ok=True)
    if SSH_SOCKET.exists() or SSH_SOCKET.is_socket():
        SSH_SOCKET.unlink()
    bridge = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    bridge.bind(str(SSH_SOCKET))
    os.chmod(SSH_SOCKET, 0o660)
    try:
        os.chown(SSH_SOCKET, 0, grp.getgrnam("input").gr_gid)
    except KeyError:
        pass
    bridge.setblocking(False)
    print(f"SSH keyboard socket {SSH_SOCKET}", flush=True)
    return bridge


def is_cardputer_adv(source_name: str) -> bool:
    return any(marker in source_name for marker in CARDPUTER_USB_NAMES)


def remap_code(source_name: str, code: int, fn_active: bool = False) -> int:
    if is_cardputer_adv(source_name) and fn_active:
        return CARDPUTER_ADV_FN_REMAP.get(code, CARDPUTER_ADV_REMAP.get(code, code))
    if is_cardputer_adv(source_name):
        return CARDPUTER_ADV_REMAP.get(code, code)
    return code


def forward_ssh_packets(bridge, ui):
    while True:
        try:
            payload = bridge.recv(PACKET.size)
        except BlockingIOError:
            return
        if len(payload) != PACKET.size:
            continue
        code, value = PACKET.unpack(payload)
        if code not in KEY_CODE_SET or value not in (0, 1, 2):
            continue
        ui.write(e.EV_KEY, code, value)
        ui.syn()


def main() -> int:
    os.umask(0o022)
    caps = {e.EV_KEY: KEY_CODES}
    bridge = open_ssh_socket()
    try:
        with UInput(caps, name=VIRTUAL_NAME, version=0x0001) as ui:
            target = None
            deadline = time.time() + 5
            while time.time() < deadline and target is None:
                target = event_path_for_virtual()
                time.sleep(0.1)
            if target is None:
                raise RuntimeError("virtual keyboard did not appear")

            print(f"virtual {target}: {VIRTUAL_NAME}", flush=True)
            point_stable_paths(target)

            sources = open_sources()
            fn_pressed: set[int] = set()
            active_remaps: dict[tuple[int, int], int] = {}
            last_refresh = 0.0
            while True:
                now = time.time()
                if now - last_refresh >= REFRESH_SECONDS:
                    current_paths = set(keyboard_candidates())
                    open_paths = {device.path for device in sources.values()}
                    for fd, device in list(sources.items()):
                        if device.path not in current_paths:
                            try:
                                device.close()
                            except OSError:
                                pass
                            fn_pressed.discard(fd)
                            for key in [key for key in active_remaps if key[0] == fd]:
                                active_remaps.pop(key, None)
                            sources.pop(fd, None)
                            print(f"removed {device.path}: {device.name}", flush=True)
                    for path in sorted(current_paths - open_paths):
                        try:
                            device = InputDevice(path)
                            sources[device.fd] = device
                            print(f"source {path}: {device.name}", flush=True)
                        except OSError:
                            pass
                    last_refresh = now

                readers = [bridge, *sources]
                try:
                    readable, _, _ = select.select(readers, [], [], 0.5)
                except OSError:
                    for device in sources.values():
                        device.close()
                    sources = open_sources()
                    continue

                if bridge in readable:
                    forward_ssh_packets(bridge, ui)

                for fd in [item for item in readable if isinstance(item, int)]:
                    device = sources.get(fd)
                    if device is None:
                        continue
                    try:
                        for event in device.read():
                            if event.type != e.EV_KEY:
                                continue
                            source_name = device.name or ""
                            if is_cardputer_adv(source_name) and event.code == e.KEY_FN:
                                if event.value:
                                    fn_pressed.add(fd)
                                else:
                                    fn_pressed.discard(fd)
                                continue

                            key = (fd, event.code)
                            if event.value == 0:
                                translated = active_remaps.pop(
                                    key,
                                    remap_code(source_name, event.code, fd in fn_pressed),
                                )
                            else:
                                translated = remap_code(source_name, event.code, fd in fn_pressed)
                                if event.value == 1:
                                    active_remaps[key] = translated

                            ui.write(e.EV_KEY, translated, event.value)
                            ui.syn()
                    except OSError:
                        try:
                            device.close()
                        except OSError:
                            pass
                        fn_pressed.discard(fd)
                        for key in [key for key in active_remaps if key[0] == fd]:
                            active_remaps.pop(key, None)
                        sources.pop(fd, None)
    finally:
        bridge.close()
        try:
            SSH_SOCKET.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
