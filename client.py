#!/usr/bin/env python3
"""Relay an SSH terminal keyboard into the NoirSonance APPLaunch keyboard."""

from __future__ import annotations

import argparse
import os
import select
import socket
import struct
import sys
import termios
import tty
import time

from evdev import ecodes as e
from settings import display_exit_chord, exit_sequences, load_settings, normalize_exit_chord


SOCKET_PATH = "/run/noirsonance-keyboard.sock"
PACKET = struct.Struct("!Hh")

KEYS = {
    **{chr(ord("a") + index): getattr(e, f"KEY_{chr(ord('A') + index)}") for index in range(26)},
    **{str(index): getattr(e, f"KEY_{index}") for index in range(10)},
    " ": e.KEY_SPACE,
    "-": e.KEY_MINUS,
    "=": e.KEY_EQUAL,
    "[": e.KEY_LEFTBRACE,
    "]": e.KEY_RIGHTBRACE,
    "\\": e.KEY_BACKSLASH,
    ";": e.KEY_SEMICOLON,
    "'": e.KEY_APOSTROPHE,
    "`": e.KEY_GRAVE,
    ",": e.KEY_COMMA,
    ".": e.KEY_DOT,
    "/": e.KEY_SLASH,
}

SHIFTED = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5",
    "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
    "_": "-", "+": "=", "{": "[", "}": "]", "|": "\\",
    ":": ";", '"': "'", "~": "`", "<": ",", ">": ".", "?": "/",
}

SPECIAL = {
    b"\x1b[A": e.KEY_UP,
    b"\x1b[B": e.KEY_DOWN,
    b"\x1b[C": e.KEY_RIGHT,
    b"\x1b[D": e.KEY_LEFT,
    b"\x1b[H": e.KEY_HOME,
    b"\x1b[F": e.KEY_END,
    b"\x1b[1~": e.KEY_HOME,
    b"\x1b[2~": e.KEY_INSERT,
    b"\x1b[3~": e.KEY_DELETE,
    b"\x1b[4~": e.KEY_END,
    b"\x1b[5~": e.KEY_PAGEUP,
    b"\x1b[6~": e.KEY_PAGEDOWN,
    b"\x1bOP": e.KEY_F1,
    b"\x1bOQ": e.KEY_F2,
    b"\x1bOR": e.KEY_F3,
    b"\x1bOS": e.KEY_F4,
    b"\x1b[15~": e.KEY_F5,
    b"\x1b[17~": e.KEY_F6,
    b"\x1b[18~": e.KEY_F7,
    b"\x1b[19~": e.KEY_F8,
    b"\x1b[20~": e.KEY_F9,
    b"\x1b[21~": e.KEY_F10,
    b"\x1b[23~": e.KEY_F11,
    b"\x1b[24~": e.KEY_F12,
}


def tap(code: int, modifiers=()):
    events = [(modifier, 1) for modifier in modifiers]
    events.extend(((code, 1), (code, 0)))
    events.extend((modifier, 0) for modifier in reversed(tuple(modifiers)))
    return events


def character_events(character: str, modifiers=()):
    if character in SHIFTED:
        return tap(KEYS[SHIFTED[character]], (*modifiers, e.KEY_LEFTSHIFT))
    lower = character.lower()
    if lower not in KEYS:
        return []
    shifted = character.isalpha() and character.isupper()
    extra = (e.KEY_LEFTSHIFT,) if shifted else ()
    return tap(KEYS[lower], (*modifiers, *extra))


class KeyDecoder:
    def __init__(self, chord="ctrl+w+e"):
        self.buffer = b""
        self.exit_sequences = exit_sequences(chord)

    def feed(self, data: bytes):
        self.buffer += data
        events = []
        should_exit = False
        while self.buffer:
            matched_exit = next((sequence for sequence in self.exit_sequences if self.buffer.startswith(sequence)), None)
            if matched_exit:
                self.buffer = self.buffer[len(matched_exit):]
                should_exit = True
                break
            if any(sequence.startswith(self.buffer) for sequence in self.exit_sequences):
                break

            first = self.buffer[0]
            if first != 0x1B:
                self.buffer = self.buffer[1:]
                events.extend(self._plain(first))
                continue

            exact = next((sequence for sequence in SPECIAL if self.buffer.startswith(sequence)), None)
            if exact:
                events.extend(tap(SPECIAL[exact]))
                self.buffer = self.buffer[len(exact):]
                continue

            if (
                any(sequence.startswith(self.buffer) for sequence in SPECIAL)
                or any(sequence.startswith(self.buffer) for sequence in self.exit_sequences)
            ):
                break

            if len(self.buffer) == 1:
                break

            second = self.buffer[1]
            self.buffer = self.buffer[2:]
            if 1 <= second <= 26:
                code = getattr(e, f"KEY_{chr(ord('A') + second - 1)}")
                events.extend(tap(code, (e.KEY_LEFTALT, e.KEY_LEFTCTRL)))
            elif 32 <= second <= 126:
                events.extend(character_events(chr(second), (e.KEY_LEFTALT,)))
            else:
                events.extend(tap(e.KEY_ESC))
        return events, should_exit

    def flush_pending(self):
        if self.buffer == b"\x1b":
            self.buffer = b""
            return tap(e.KEY_ESC)
        if self.buffer:
            pending = self.buffer
            self.buffer = b""
            events = tap(e.KEY_ESC) if pending.startswith(b"\x1b") else []
            start = 1 if pending.startswith(b"\x1b") else 0
            for byte in pending[start:]:
                events.extend(self._plain(byte))
            return events
        return []

    def pending_timeout(self):
        if self.buffer and any(sequence.startswith(self.buffer) for sequence in self.exit_sequences):
            return 0.8
        return 0.04

    @staticmethod
    def _plain(byte: int):
        if byte in (10, 13):
            return tap(e.KEY_ENTER)
        if byte in (8, 127):
            return tap(e.KEY_BACKSPACE)
        if byte == 9:
            return tap(e.KEY_TAB)
        if 1 <= byte <= 26:
            code = getattr(e, f"KEY_{chr(ord('A') + byte - 1)}")
            return tap(code, (e.KEY_LEFTCTRL,))
        if 32 <= byte <= 126:
            return character_events(chr(byte))
        return []


class Relay:
    def __init__(self, path=SOCKET_PATH):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            self.socket.connect(path)
        except OSError:
            self.socket.close()
            raise

    def send(self, events):
        for code, value in events:
            self.socket.send(PACKET.pack(code, value))

    def close(self):
        self.socket.close()


def interactive(relay: Relay, chord: str):
    if not sys.stdin.isatty():
        raise RuntimeError("interactive mode needs an SSH terminal; reconnect with ssh -t")
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    decoder = KeyDecoder(chord)
    last_input = time.monotonic()
    print("NoirSonance Keyboard connected.")
    print(f"Keystrokes now control APPLaunch. Press {display_exit_chord(chord)} to return to SSH.\n")
    try:
        tty.setraw(fd)
        while True:
            readable, _, _ = select.select([fd], [], [], 0.04)
            if readable:
                data = os.read(fd, 64)
                if not data:
                    break
                last_input = time.monotonic()
                events, should_exit = decoder.feed(data)
                relay.send(events)
                if should_exit:
                    break
            else:
                if decoder.buffer and time.monotonic() - last_input >= decoder.pending_timeout():
                    relay.send(decoder.flush_pending())
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)
    print("\nNoirSonance Keyboard disconnected. Back in the SSH shell.")


def main():
    parser = argparse.ArgumentParser(description="Control APPLaunch with your SSH keyboard")
    parser.add_argument("--status", action="store_true", help="check whether the relay is available")
    parser.add_argument("--send-test", action="store_true", help="send a harmless F12 test event")
    parser.add_argument("--exit-chord", help="override the configured exit chord for this session")
    args = parser.parse_args()
    try:
        chord = normalize_exit_chord(args.exit_chord or load_settings()["exit_chord"])
    except ValueError as error:
        print(f"Invalid exit chord: {error}", file=sys.stderr)
        return 2
    try:
        relay = Relay()
    except OSError as error:
        print(f"NoirSonance Keyboard is unavailable: {error}", file=sys.stderr)
        return 1
    try:
        if args.status:
            print(f"NoirSonance Keyboard is ready. Exit: {display_exit_chord(chord)}")
        elif args.send_test:
            relay.send(tap(e.KEY_F12))
            print("Sent F12 test event.")
        else:
            interactive(relay, chord)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 2
    finally:
        relay.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
