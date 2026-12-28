#!/bin/sh
# Installs the Flutter that B and C are pinned to, into the folder given (./.flutter-dist by default).
# Nothing of Fieldroom itself needs it.
set -eu
version=3.50.4
folder=${1:-.flutter-dist}
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) name=linux/flutter_linux_$version-stable.tar.xz sum=42e2c5ae1fb14b1653570b17d5f7b30d11cc3fb412d03e695ef8150bb8abf468 ;;
  Darwin-arm64) name=macos/flutter_macos_arm64_$version-stable.zip sum=1a2b7f8d79929ac65234d9e779f88be6f7ef94b1244abd694637c371ed72f8ed ;;
  *) echo "No pinned Flutter for $(uname -s) on $(uname -m): add its SHA-256 here." >&2; exit 1 ;;
esac
mkdir -p "$folder"
archive="$folder/${name##*/}"
curl -fsSL -o "$archive" "https://storage.googleapis.com/flutter_infra_release/releases/stable/$name"
if command -v sha256sum >/dev/null; then found=$(sha256sum "$archive"); else found=$(shasum -a 256 "$archive"); fi
[ "${found%% *}" = "$sum" ] || { echo "Flutter $version for $name isn't the archive we pinned." >&2; exit 1; }
case "$archive" in *.zip) unzip -q "$archive" -d "$folder" ;; *) tar -xJf "$archive" -C "$folder" ;; esac
rm "$archive"
echo "Add $(cd "$folder" && pwd)/flutter/bin to PATH."
