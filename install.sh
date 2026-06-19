#!/bin/sh
set -eu

version="${NOIRSONANCE_KEYBOARD_VERSION:-1.1.0-noirsonance1}"
repository="${NOIRSONANCE_KEYBOARD_REPOSITORY:-NoirSonance/noirsonance-ssh-keyboard-cardputerzero}"
asset="noirsonance-ssh-keyboard_${version}_all.deb"
url="https://github.com/${repository}/releases/download/v1.1.0/${asset}"
temporary="$(mktemp -d)"
trap 'rm -rf "$temporary"' EXIT INT TERM

curl -fL "$url" -o "$temporary/$asset"
sudo apt install -y "$temporary/$asset"
echo "Installed. Open SSH Keyboard in APPLaunch or run: noirsonance-keyboard"
