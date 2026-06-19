#!/usr/bin/env python3
"""On-device guide and exit-chord editor for NoirSonance SSH Keyboard."""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from noir_runtime import BaseApp, Surface, run_app
from settings import display_exit_chord, load_settings, normalize_exit_chord, save_settings


W, H = 320, 170
BG = "#080a0b"
PANEL = "#111518"
PANEL_2 = "#171d21"
TEXT = "#f2eee7"
MUTED = "#89939b"
DIM = "#46515a"
RED = "#b92828"
GREEN = "#8dbb4b"
GREEN_DARK = "#24351e"
AMBER = "#d89a42"
WHITE = "#ffffff"


def local_ip():
    try:
        result = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=1, check=False)
        addresses = [item for item in result.stdout.split() if not item.startswith("127.")]
        if addresses:
            return addresses[0]
    except (OSError, subprocess.SubprocessError):
        pass
    return "<device-ip>"


class SSHKeyboardApp(BaseApp):
    app_id = "noirsonance-ssh-keyboard"
    title = "NoirSonance SSH Keyboard"

    def __init__(self):
        super().__init__()
        self.mode = "home"
        self.ip = local_ip()
        self.chord = load_settings()["exit_chord"]
        self.draft = self.chord
        self.error = ""

    def ready(self):
        return Path("/run/noirsonance-keyboard.sock").is_socket()

    def save_chord(self):
        try:
            normalized = normalize_exit_chord(self.draft)
            save_settings({"exit_chord": normalized})
        except (ValueError, OSError) as error:
            self.error = str(error)
            return
        self.chord = normalized
        self.draft = normalized
        self.mode = "home"
        self.error = ""
        self.set_notice(f"Saved: {display_exit_chord(self.chord)}", 3)

    def handle_key(self, key, char="", pressed=True):
        if not pressed:
            return
        if self.mode == "edit":
            if key == "escape":
                self.mode = "home"
                self.draft = self.chord
                self.error = ""
            elif key == "backspace":
                self.draft = self.draft[:-1]
                self.error = ""
            elif key == "enter":
                self.save_chord()
            elif key == "1":
                self.draft = "ctrl+w+e"
            elif key == "2":
                self.draft = "ctrl+q+x"
            elif key == "3":
                self.draft = "ctrl+alt+x"
            elif char and char.isprintable() and len(self.draft) < 28:
                self.draft += char.lower()
                self.error = ""
            return
        if key in ("q", "escape"):
            self.quit = True
        elif key == "e":
            self.mode = "edit"
            self.draft = self.chord
        elif key == "t":
            try:
                subprocess.run(["noirsonance-keyboard", "--send-test"], timeout=2, check=True)
                self.set_notice("Relay test sent successfully")
            except (OSError, subprocess.SubprocessError):
                self.set_notice("Relay test failed", 3)
        elif key == "r":
            self.ip = local_ip()
            self.chord = load_settings()["exit_chord"]
            self.set_notice("Status refreshed")

    def header(self, s):
        s.rect(0, 0, W - 1, H - 1, fill=BG)
        s.rect(0, 0, W - 1, 24, fill="#0d1012")
        s.text(8, 5, "Noir", TEXT, 10, True)
        s.text(30, 5, "Sonance", RED, 10, True)
        s.text(84, 6, "SSH KEYBOARD", MUTED, 8, True)
        status = "READY" if self.ready() else "OFFLINE"
        color = GREEN if self.ready() else RED
        s.ellipse(270, 8, 277, 15, fill=color)
        s.text(309, 6, status, color, 8, True, anchor="ne")
        s.line(7, 23, 313, 23, fill="#272d31")

    def keycap(self, s, x, y, width, label, active=False):
        s.rounded_rect(x, y + 2, x + width, y + 26, 4, fill="#080a0b", outline="#30383e")
        s.rounded_rect(x, y, x + width, y + 22, 4, fill=TEXT if not active else GREEN, outline=WHITE)
        s.text(x + width / 2, y + 11, label, "#16191b", 9 if width > 35 else 11, True, anchor="mm")

    def render_home(self, s):
        s.text(10, 31, "TYPE HERE. CONTROL THERE.", TEXT, 12, True)
        s.text(10, 46, "Turn any SSH terminal into the Cardputer keyboard.", MUTED, 8)

        s.rounded_rect(8, 60, 312, 101, 6, fill=PANEL, outline="#30383e")
        s.rounded_rect(14, 67, 52, 94, 4, fill=GREEN_DARK, outline="#4e6d3b")
        s.text(33, 74, "SSH", GREEN, 8, True, anchor="n")
        s.text(62, 65, f"ssh -t pi@{self.ip}", TEXT, 9, True, mono=True)
        s.text(62, 82, "noirsonance-keyboard", GREEN, 10, True, mono=True)

        s.text(9, 108, "EXIT RELAY", MUTED, 7, True)
        tokens = display_exit_chord(self.chord).split("+")
        widths = [47 if len(token) > 1 else 29 for token in tokens]
        total = sum(widths) + (len(widths) - 1) * 17
        x = (W - total) // 2
        for index, (token, width) in enumerate(zip(tokens, widths)):
            self.keycap(s, x, 116, width, token, index == len(tokens) - 1)
            x += width
            if index < len(tokens) - 1:
                s.text(x + 8, 127, "+", DIM, 11, True, anchor="mm")
                x += 17

        s.text(9, 153, "[E] customize", GREEN, 8, True)
        s.text(118, 153, "[T] test", AMBER, 8, True)
        s.text(208, 153, "[R] refresh", MUTED, 8)
        s.text(310, 153, "Q close", MUTED, 8, anchor="ne")

    def render_edit(self, s):
        s.text(10, 31, "CUSTOM EXIT CHORD", TEXT, 12, True)
        s.text(10, 47, "Use Ctrl or Alt plus one to three letters.", MUTED, 8)
        s.text(10, 66, "EXIT CHORD", GREEN, 7, True)
        s.rounded_rect(9, 77, 311, 103, 5, fill=PANEL_2, outline=GREEN)
        s.text(19, 84, self.draft or "ctrl+w+e", TEXT if self.draft else DIM, 11, True, mono=True)
        s.rect(20 + min(len(self.draft), 27) * 7, 96, 26 + min(len(self.draft), 27) * 7, 98, fill=GREEN)
        if self.error:
            s.text(10, 108, self.error[:58], "#ff8178", 7)
        else:
            s.text(10, 108, "Quick presets", MUTED, 7, True)
        presets = (("1", "Ctrl+W+E"), ("2", "Ctrl+Q+X"), ("3", "Ctrl+Alt+X"))
        for index, (key, label) in enumerate(presets):
            x = 9 + index * 103
            s.rounded_rect(x, 121, x + 96, 140, 4, fill=PANEL, outline="#30383e")
            s.text(x + 8, 126, key, GREEN, 8, True)
            s.text(x + 21, 126, label, TEXT, 8, True)
        s.text(10, 154, "Enter save", GREEN, 8, True)
        s.text(310, 154, "ESC cancel", MUTED, 8, anchor="ne")

    def render(self):
        s = Surface()
        self.header(s)
        if self.mode == "edit":
            self.render_edit(s)
        else:
            self.render_home(s)
        if self.notice:
            s.rounded_rect(70, 146, 312, 166, 5, fill="#1c2327", outline=GREEN)
            s.text(81, 152, self.notice[:41], TEXT, 8)
        return s


if __name__ == "__main__":
    raise SystemExit(run_app(SSHKeyboardApp))
