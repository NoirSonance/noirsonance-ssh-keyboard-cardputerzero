#!/usr/bin/env python3
"""Shared configuration and terminal encoding for the SSH keyboard exit chord."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

try:
    import grp
except ImportError:  # Windows simulator
    grp = None


CONFIG_PATH = Path(os.environ.get(
    "NOIRSONANCE_KEYBOARD_CONFIG",
    "/var/lib/noirsonance-ssh-keyboard/config.json",
))
DEFAULT_EXIT_CHORD = "ctrl+w+e"
MODIFIERS = {"ctrl", "alt", "shift"}


def normalize_exit_chord(value: str) -> str:
    tokens = [token.strip().lower() for token in value.split("+") if token.strip()]
    modifiers = []
    keys = []
    for token in tokens:
        if token in MODIFIERS and not keys:
            if token not in modifiers:
                modifiers.append(token)
        elif len(token) == 1 and token.isalpha():
            keys.append(token)
        else:
            raise ValueError("Use modifiers and letters, for example ctrl+w+e")
    if not keys or not ({"ctrl", "alt"} & set(modifiers)):
        raise ValueError("Exit chord needs Ctrl or Alt and at least one letter")
    if len(keys) > 3:
        raise ValueError("Exit chord can contain at most three letter keys")
    ordered = [name for name in ("ctrl", "shift", "alt") if name in modifiers]
    return "+".join([*ordered, *keys])


def display_exit_chord(value: str) -> str:
    normalized = normalize_exit_chord(value)
    return "+".join(token.upper() if len(token) == 1 else token.title() for token in normalized.split("+"))


def exit_sequences(value: str) -> tuple[bytes, ...]:
    tokens = normalize_exit_chord(value).split("+")
    modifiers = {token for token in tokens if token in MODIFIERS}
    keys = [token for token in tokens if token not in MODIFIERS]

    encoded = bytearray()
    for key in keys:
        byte = ord(key) - ord("a") + 1 if "ctrl" in modifiers else ord(key.upper() if "shift" in modifiers else key)
        if "alt" in modifiers:
            encoded.append(0x1B)
        encoded.append(byte)

    variants = {bytes(encoded)}
    if "ctrl" in modifiers and len(keys) > 1:
        prefix = bytearray()
        for key in keys[:-1]:
            if "alt" in modifiers:
                prefix.append(0x1B)
            prefix.append(ord(key) - ord("a") + 1)
        for final in (keys[-1], keys[-1].upper()):
            candidate = bytearray(prefix)
            if "alt" in modifiers:
                candidate.append(0x1B)
            candidate.extend(final.encode("ascii"))
            variants.add(bytes(candidate))
    return tuple(sorted(variants, key=lambda item: (-len(item), item)))


def load_settings() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    try:
        chord = normalize_exit_chord(str(data.get("exit_chord", DEFAULT_EXIT_CHORD)))
    except ValueError:
        chord = DEFAULT_EXIT_CHORD
    return {"exit_chord": chord}


def save_settings(settings: dict) -> dict:
    chord = normalize_exit_chord(str(settings.get("exit_chord", DEFAULT_EXIT_CHORD)))
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = CONFIG_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps({"exit_chord": chord}, indent=2) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o664)
    temporary.replace(CONFIG_PATH)
    try:
        if grp is None:
            raise KeyError
        os.chown(CONFIG_PATH, -1, grp.getgrnam("input").gr_gid)
    except (KeyError, PermissionError, OSError):
        pass
    return {"exit_chord": chord}
