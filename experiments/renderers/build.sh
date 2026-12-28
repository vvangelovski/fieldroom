#!/bin/sh
# One candidate's release package, from its lockfiles. The last line it prints is where it is.
#
#     build.sh <a|b|c> <linux|macos|android> <build id> [arm64|x64, for Android]
#
# a needs Rust and nsh (scripts/install-nsh.sh), b needs Rust 1.97.0 and Flutter (install-flutter.sh),
# c needs Flutter only. The build id is shown on the screen.
set -eu
candidate=$1 platform=$2 build=$3 abi=${4:-x64}
here=$(cd "$(dirname "$0")" && pwd)
if [ "$candidate" = a ]; then
  cd "$here/nsh"
  export BUILD_ID="$build"
  rm -rf .nsh/out
  case "$platform" in
    android) [ "$abi" = x64 ] && nshabi=x86_64 || nshabi=arm64-v8a
             nsh package . --target android --abi "$nshabi" >&2; find "$PWD/.nsh/out" -name '*.apk' ;;
    macos) nsh package . --target macos >&2; find "$PWD/.nsh/out" -maxdepth 2 -name '*.app' ;;
    linux) nsh package . --target linux >&2; find "$PWD/.nsh/out" -maxdepth 1 -name '*.tar.gz' ;;
  esac
else
  cd "$here/flutter/app_$candidate"
  flutter pub get --enforce-lockfile >&2
  case "$platform" in
    android) flutter build apk --release --target-platform "android-$abi" --dart-define="BUILD_ID=$build" >&2
             echo "$PWD/build/app/outputs/flutter-apk/app-release.apk" ;;
    macos) flutter build macos --release --dart-define="BUILD_ID=$build" >&2
           echo "$PWD/build/macos/Build/Products/Release/renderer_$candidate.app" ;;
    linux) flutter build linux --release --dart-define="BUILD_ID=$build" >&2
           echo "$PWD/build/linux/x64/release/bundle" ;;
  esac
fi
