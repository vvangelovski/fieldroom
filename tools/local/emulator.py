"""An Android emulator of our own: its own virtual device, its own port, and gone after the run."""

import os
import subprocess
import time

import doctor
import targets
from steps import LOCAL, end_group

NAME = "fieldroom"


class NoEmulator(Exception):
    pass


class Emulator:
    """Starts empty each time. Other virtual devices aren't touched, and it refuses to run beside a connected device."""

    def __init__(self, log):
        self.log = log
        self.env = targets.environment() | {"ANDROID_AVD_HOME": str(LOCAL / "avd")}
        self.process = None

    def adb(self, *command, timeout=60):
        return subprocess.run(["adb", *command], env=self.env, capture_output=True, text=True, timeout=timeout, check=False).stdout.strip()

    def __enter__(self):
        if busy := doctor.Doctor().need_devices():
            raise NoEmulator(busy)
        home = LOCAL / "avd"
        if not (home / f"{NAME}.avd").is_dir():
            home.mkdir(parents=True, exist_ok=True)
            made = subprocess.run(
                [doctor.avdmanager(), "create", "avd", "-n", NAME, "-k", doctor.IMAGE, "-d", "pixel_6"],
                input="no\n", env=self.env, capture_output=True, text=True, timeout=120, check=False)
            if made.returncode:
                raise NoEmulator(f"avdmanager: {made.stderr.strip()[-300:]}")
        port = 5580  # With no other device connected, nobody has it.
        self.env["ANDROID_SERIAL"] = f"emulator-{port}"
        with open(self.log, "ab") as log:
            self.process = subprocess.Popen(
                [f"{self.env['ANDROID_HOME']}/emulator/emulator", "-avd", NAME, "-port", str(port), "-no-window", "-no-audio",
                 "-no-boot-anim", "-no-snapshot", "-wipe-data", "-gpu", "swiftshader_indirect"],
                env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        try:
            self._wait()
        except BaseException:
            self.__exit__()
            raise
        return self

    def _wait(self):
        end = time.monotonic() + 300
        while self.adb("shell", "getprop", "sys.boot_completed") != "1":
            if self.process.poll() is not None:
                raise NoEmulator(f"the emulator ended by itself, see {os.path.basename(self.log)}")
            if time.monotonic() > end:
                raise NoEmulator("the emulator didn't start in 300 s")
            time.sleep(1)
        for scale in ("window_animation_scale", "transition_animation_scale"):
            self.adb("shell", "settings", "put", "global", scale, "0")

    def __exit__(self, *_):
        if self.process:
            try:
                self.adb("emu", "kill", timeout=20)
                self.process.wait(20)
            except subprocess.TimeoutExpired:
                pass
            end_group(self.process)
