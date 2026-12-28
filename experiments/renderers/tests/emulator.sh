#!/bin/sh
# Starts the Android emulator for the tests, and waits until it's up. Stops one that's running.
#
#     emulator.sh <yes|no>
#
# yes: it has a hardware keyboard, so the one on the screen stays away. no: the opposite, for R10.
# With yes, Android's own setting to show both only brings up the keyboard's toolbar.
set -eu
adb=$ANDROID_HOME/platform-tools/adb
if "$adb" get-state > /dev/null 2>&1; then
  "$adb" emu kill
  while pgrep qemu-system > /dev/null; do sleep 1; done
fi
sed -i '/^hw.keyboard *=/d' "$ANDROID_AVD_HOME/test.avd/config.ini"
echo "hw.keyboard=$1" >> "$ANDROID_AVD_HOME/test.avd/config.ini"
nohup "$ANDROID_HOME/emulator/emulator" -avd test -no-window -no-audio -no-boot-anim -no-snapshot \
  -gpu swiftshader_indirect > "$RUNNER_TEMP/emulator.log" 2>&1 &
timeout 300 "$adb" wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 1; done' ||
  { tail -50 "$RUNNER_TEMP/emulator.log"; exit 1; }
for scale in window_animation_scale transition_animation_scale; do "$adb" shell settings put global "$scale" 0; done
