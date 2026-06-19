# NoirSonance SSH Keyboard

Use any SSH terminal as a keyboard for Cardputer Zero. Normal typing, arrows,
Enter, Escape, Tab, Backspace, navigation keys, modifiers, and function keys
are emitted through the existing NoirSonance combined `uinput` keyboard.

## Use it

Open **SSH Keyboard** in APPLaunch for the device IP, current relay status, and
exit-chord editor. From another computer or phone:

```bash
ssh -t pi@device.local
noirsonance-keyboard
```

The default exit chord is `Ctrl+W+E`: hold Ctrl, press W, then press E. The
relay also accepts Ctrl+W followed by a plain E, which makes the chord reliable
across different SSH terminals. Change it from the on-device app or for one
session with:

```bash
noirsonance-keyboard --exit-chord ctrl+q+x
```

Other commands:

```bash
noirsonance-keyboard --status
noirsonance-keyboard --send-test
```

## Install

Download the Debian package from the latest GitHub release, then:

```bash
sudo apt install ./noirsonance-ssh-keyboard_1.1.0-noirsonance1_all.deb
```

The package preserves USB and CardKB input. It adds a group-protected Unix
datagram socket at `/run/noirsonance-keyboard.sock`; no network port is opened.
Removing the package restores the original combined-keyboard script.

## Build and test

```bash
python3 -m unittest discover -s tests -v
python3 packaging/build_deb.py
```

Licensed under the MIT License.
