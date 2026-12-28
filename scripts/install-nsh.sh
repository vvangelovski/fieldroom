#!/bin/sh
# Installs the nsh command that this repository is pinned to, into the folder given (./.nsh-dist
# by default). See docs/adr/0002-pin-nsh.md.
set -eu
version=0.11.1
folder=${1:-.nsh-dist}
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) name=linux-x86_64 sum=2458511b198e31e2c561a5ca4ac34bc84d0f4bcf3359eff6980d3c23385087b5 ;;
  Darwin-arm64) name=macos-arm64 sum=d9256eac09a4ace10a65efadf1b0251a7bd8da655676c7fa828d42bcad7ecbbd ;;
  *) echo "No pinned nsh for $(uname -s) on $(uname -m): add its SHA-256 here." >&2; exit 1 ;;
esac
mkdir -p "$folder"
archive="$folder/nsh.tar.gz"
curl -fsSL -o "$archive" "https://github.com/longbridge/nsh/releases/download/v$version/nsh-$name.tar.gz"
if command -v sha256sum >/dev/null; then found=$(sha256sum "$archive"); else found=$(shasum -a 256 "$archive"); fi
[ "${found%% *}" = "$sum" ] || { echo "nsh $version for $name isn't the archive we pinned." >&2; exit 1; }
tar -xzf "$archive" -C "$folder"
rm "$archive"
echo "Add $(cd "$folder" && pwd)/nsh/bin to PATH."
