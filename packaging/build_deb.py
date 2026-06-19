#!/usr/bin/env python3
"""Build the NoirSonance SSH Keyboard Debian package without dpkg-deb."""

from __future__ import annotations

import io
import tarfile
import time
from pathlib import Path


PACKAGE = "noirsonance-ssh-keyboard"
VERSION = "1.1.0-noirsonance1"


def parent_dirs(name):
    parts = name.strip("/").split("/")[:-1]
    current = ""
    for part in parts:
        current = f"{current}/{part}" if current else part
        yield current


def tar_gz(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.GNU_FORMAT) as archive:
        directories = set()
        for name in files:
            for directory in parent_dirs(name):
                if directory in directories:
                    continue
                info = tarfile.TarInfo("./" + directory)
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                info.uid = info.gid = 0
                info.uname = info.gname = "root"
                info.mtime = int(time.time())
                archive.addfile(info)
                directories.add(directory)
        for name, (data, mode) in files.items():
            info = tarfile.TarInfo("./" + name.lstrip("/"))
            info.size = len(data)
            info.mode = mode
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mtime = int(time.time())
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def write_ar(path, members):
    with path.open("wb") as output:
        output.write(b"!<arch>\n")
        for name, data in members:
            header = (
                f"{name + '/':<16}{int(time.time()):<12}{0:<6}{0:<6}"
                f"{'100644':<8}{len(data):<10}`\n"
            ).encode("ascii")
            output.write(header)
            output.write(data)
            if len(data) % 2:
                output.write(b"\n")


def main():
    root = Path(__file__).resolve().parents[1]
    control = f"""Package: {PACKAGE}
Version: {VERSION}
Architecture: all
Maintainer: NoirSonance <rimedag-nullworks@users.noreply.github.com>
Section: utils
Priority: optional
Depends: python3, python3-evdev, python3-pil
Description: SSH keyboard relay and guide app for NoirSonance Cardputer Zero
""".encode()
    postinst = b"""#!/bin/sh
set -eu
target=/usr/local/bin/applaunch-combined-keyboard.py
backup=/var/lib/noirsonance-ssh-keyboard/applaunch-combined-keyboard.py.original
mkdir -p /var/lib/noirsonance-ssh-keyboard
if [ -f "$target" ] && [ ! -f "$backup" ]; then
    cp -p "$target" "$backup"
fi
install -m 0755 /usr/lib/noirsonance-keyboard/applaunch-combined-keyboard.py "$target"
install -d -m 0775 -o root -g input /var/lib/noirsonance-ssh-keyboard
if [ ! -f /var/lib/noirsonance-ssh-keyboard/config.json ]; then
    printf '{\n  "exit_chord": "ctrl+w+e"\n}\n' > /var/lib/noirsonance-ssh-keyboard/config.json
fi
chown root:input /var/lib/noirsonance-ssh-keyboard/config.json
chmod 0664 /var/lib/noirsonance-ssh-keyboard/config.json
systemctl daemon-reload
systemctl restart applaunch-combined-keyboard.service
sleep 1
systemctl restart APPLaunch.service
exit 0
"""
    prerm = b"""#!/bin/sh
set -eu
if [ "$1" = remove ] || [ "$1" = deconfigure ]; then
    target=/usr/local/bin/applaunch-combined-keyboard.py
    backup=/var/lib/noirsonance-ssh-keyboard/applaunch-combined-keyboard.py.original
    if [ -f "$backup" ]; then
        install -m 0755 "$backup" "$target"
    fi
    systemctl restart applaunch-combined-keyboard.service || true
    sleep 1
    systemctl restart APPLaunch.service || true
fi
exit 0
"""
    data = {
        "usr/lib/noirsonance-keyboard/client.py": ((root / "client.py").read_bytes(), 0o755),
        "usr/lib/noirsonance-keyboard/settings.py": ((root / "settings.py").read_bytes(), 0o644),
        "usr/lib/noirsonance-keyboard/applaunch-combined-keyboard.py": ((root / "applaunch-combined-keyboard.py").read_bytes(), 0o755),
        "usr/local/bin/noirsonance-keyboard": ((root / "noirsonance-keyboard").read_bytes(), 0o755),
        "usr/share/doc/noirsonance-ssh-keyboard/README.md": ((root / "README.md").read_bytes(), 0o644),
        "usr/share/doc/noirsonance-ssh-keyboard/LICENSE": ((root / "LICENSE").read_bytes(), 0o644),
        "usr/share/APPLaunch/apps/noirsonance-ssh-keyboard/app.py": ((root / "app.py").read_bytes(), 0o644),
        "usr/share/APPLaunch/apps/noirsonance-ssh-keyboard/noir_runtime.py": ((root / "noir_runtime.py").read_bytes(), 0o644),
        "usr/share/APPLaunch/apps/noirsonance-ssh-keyboard/settings.py": ((root / "settings.py").read_bytes(), 0o644),
        "usr/share/APPLaunch/bin/noirsonance-ssh-keyboard-app": (
            b'#!/bin/sh\nexec python3 /usr/share/APPLaunch/apps/noirsonance-ssh-keyboard/app.py "$@"\n',
            0o755,
        ),
        "usr/share/APPLaunch/applications/noirsonance-ssh-keyboard.desktop": (
            b"[Desktop Entry]\nName=SSH Keyboard\nExec=/usr/share/APPLaunch/bin/noirsonance-ssh-keyboard-app\nTerminal=false\nSysplause=true\nIcon=share/images/noirsonance-ssh-keyboard.png\nType=Application\n",
            0o644,
        ),
        "usr/share/APPLaunch/share/images/noirsonance-ssh-keyboard.png": ((root / "packaging/icon.png").read_bytes(), 0o644),
        "usr/share/noirsonance-ssh-keyboard/app-builder.json": ((root / "app-builder.json").read_bytes(), 0o644),
    }
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / f"{PACKAGE}_{VERSION}_all.deb"
    write_ar(output, [
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", tar_gz({
            "control": (control, 0o644),
            "postinst": (postinst, 0o755),
            "prerm": (prerm, 0o755),
        })),
        ("data.tar.gz", tar_gz(data)),
    ])
    print(f"built {output}")


if __name__ == "__main__":
    main()
