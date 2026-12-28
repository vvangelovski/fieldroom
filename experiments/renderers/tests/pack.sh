#!/bin/sh
# Builds one candidate for macOS and packs its .app, for renderers.yml: pack.sh <a|b|c> <folder>
set -eu
app=$("$(dirname "$0")/../build.sh" "$1" macos "$GITHUB_RUN_ID-$1" | tail -1)
[ -d "$app" ]
mkdir -p "$2"
tar -cf "$2/$1.tar" -C "$(dirname "$app")" "$(basename "$app")"
