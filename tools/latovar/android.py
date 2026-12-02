"""Render the LatoVar fonts with the Android text stack in a temporary emulator.

It uses the local Android SDK and a JDK (17 or later). It needs no Gradle, no
sdkmanager and no AVD of the user: the AVD is temporary. The API level is fixed,
because another Android version can render other pixels.
"""

import base64
import io
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from PIL import Image

from config import BUILD, REPO, WEIGHTS
from proof import SAMPLES

API = 35
MIN_JDK = 17  # d8 and apksigner of build-tools 35 need it
IMAGE = Path(f"system-images/android-{API}/google_apis_playstore/arm64-v8a")
SOURCES = REPO / "tests" / "android"
WORK = BUILD / "android"
PACKAGE = "latovar.probe"
DEVICE_DIR = "/data/local/tmp"
PORTS = range(5554, 5586, 2)  # console ports that adb accepts
AVD_NAME = "latovar"
ADB_PORT = "5137"  # private adb server: another adb version cannot stop it
LOST = re.compile(
    r"device offline|device '[^']*' not found|still (authorizing|connecting)"
    r"|(error|failed): closed|protocol fault|Connection reset",
    re.IGNORECASE,
)
ATTEMPTS, PAUSE = 15, 2  # limit of the retries after a lost connection


class AndroidError(RuntimeError):
    """ "output" is the text of the failed command, without its arguments."""

    def __init__(self, message: str, output: str = ""):
        super().__init__(message)
        self.output = output


def sdk_root() -> Path:
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(name):
            return Path(os.environ[name])
    return Path.home() / "Library/Android/sdk"


def java_home() -> Path | None:
    """The JDK for javac, d8 and apksigner: JAVA_HOME, or the macOS selection."""
    if os.environ.get("JAVA_HOME"):
        return Path(os.environ["JAVA_HOME"])
    try:
        # Do not add -F: with -F, java_home does not accept "17+". Without it, java_home
        # can return an older JDK, so Sdk.missing reads the version.
        cmd = ["/usr/libexec/java_home", "-v", f"{MIN_JDK}+"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(result.stdout.strip())


def jdk_version(jdk: Path | None) -> int:
    """The major version from the release file of the JDK, or 0 if there is no JDK."""
    if jdk is None or not (jdk / "bin" / "javac").exists() or not (jdk / "release").exists():
        return 0
    found = re.search(r'JAVA_VERSION="(\d+)', (jdk / "release").read_text())
    return int(found[1]) if found else 0


def version_key(path: Path) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", path.name))


@dataclass(frozen=True)
class Sdk:
    root: Path
    jdk: Path | None

    @cached_property
    def build_tools(self) -> Path:
        found = sorted((self.root / "build-tools").glob("[0-9]*"), key=version_key)
        return found[-1] if found else self.root / "build-tools" / "none"

    @property
    def jar(self) -> Path:
        return self.root / "platforms" / f"android-{API}" / "android.jar"

    @property
    def adb(self) -> Path:
        return self.root / "platform-tools" / "adb"

    @property
    def emulator(self) -> Path:
        return self.root / "emulator" / "emulator"

    def missing(self) -> list[str]:
        """The parts that are not installed. An empty list: the tests can run."""
        tools = [self.build_tools / n for n in ("aapt2", "d8", "zipalign", "apksigner")]
        system = self.root / IMAGE / "system.img"
        paths = [*tools, self.jar, self.adb, self.emulator, system]
        lost = [str(p) for p in paths if not p.exists()]
        if jdk_version(self.jdk) < MIN_JDK:
            lost.append(f"JDK {MIN_JDK} or later (found: {self.jdk})")
        return lost

    def env(self) -> dict[str, str]:
        jdk = str(self.jdk)
        root = str(self.root)
        path = f"{jdk}/bin:{os.environ.get('PATH', '')}"
        # ADB_SERVER_SOCKET has priority over the port.
        env = {k: v for k, v in os.environ.items() if k != "ADB_SERVER_SOCKET"}
        return env | {
            "JAVA_HOME": jdk,
            "PATH": path,
            "ANDROID_ADB_SERVER_PORT": ADB_PORT,
            "ANDROID_HOME": root,
            "ANDROID_SDK_ROOT": root,
        }

    def run(self, *cmd, timeout: float = 120) -> bytes:
        args = [str(c) for c in cmd]
        try:
            result = subprocess.run(
                args, capture_output=True, env=self.env(), timeout=timeout, check=False
            )
        except subprocess.TimeoutExpired as error:
            raise AndroidError(f"{args[0]} did not finish in {timeout:.0f} s") from error
        if result.returncode != 0:
            text = (result.stdout + result.stderr).decode(errors="replace")
            raise AndroidError(f"{' '.join(args)} failed:\n{text}", text)
        return result.stdout


def find_sdk() -> Sdk:
    return Sdk(sdk_root(), java_home())


def build_apk(sdk: Sdk, work: Path = WORK) -> Path:
    """Compile and sign the probe APK with the SDK tools only."""
    shutil.rmtree(work / "apk", ignore_errors=True)
    out = work / "apk"
    out.mkdir(parents=True)
    raw, apk, key = out / "raw.apk", out / "probe.apk", out / "debug.jks"
    tools, bin_dir = sdk.build_tools, sdk.jdk / "bin"
    manifest = SOURCES / "AndroidManifest.xml"
    sdk.run(tools / "aapt2", "link", "-I", sdk.jar, "--manifest", manifest, "-o", raw)
    java = SOURCES / "Probe.java"
    sdk.run(bin_dir / "javac", "--release", "11", "-cp", sdk.jar, "-d", out, java)
    classes = sorted(out.rglob("*.class"))
    sdk.run(tools / "d8", "--min-api", "29", "--lib", sdk.jar, "--output", out, *classes)
    sdk.run(bin_dir / "jar", "uf", raw, "-C", out, "classes.dex")
    sdk.run(tools / "zipalign", "-f", "4", raw, apk)
    # A throwaway debug key: the APK goes only to the temporary emulator.
    name = ("-alias", "probe", "-keyalg", "RSA", "-dname", "CN=probe")
    store = ("-keystore", key, "-storepass", "android")
    sdk.run(bin_dir / "keytool", "-genkeypair", *store, *name)
    sdk.run(tools / "apksigner", "sign", "--ks", key, "--ks-pass", "pass:android", apk)
    return apk


def write_avd(folder: Path) -> None:
    avd = folder / f"{AVD_NAME}.avd"
    avd.mkdir(parents=True)
    (folder / f"{AVD_NAME}.ini").write_text(f"path={avd}\ntarget=android-{API}\n")
    settings = {
        "AvdId": AVD_NAME,
        "PlayStore.enabled": "true",
        "abi.type": "arm64-v8a",
        "disk.dataPartition.size": "2G",
        "hw.cpu.arch": "arm64",
        "hw.cpu.ncore": "4",
        "hw.lcd.density": "420",
        "hw.lcd.height": "2400",
        "hw.lcd.width": "1080",
        "hw.ramSize": "2048",
        "image.sysdir.1": f"{IMAGE}/",
        "tag.id": "google_apis_playstore",
        "target": f"android-{API}",
    }
    (avd / "config.ini").write_text("".join(f"{k}={v}\n" for k, v in settings.items()))


def port_is_free(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def free_port(ports=PORTS) -> int:
    """A console port that no other emulator uses. The adb port is the next port."""
    for port in reversed(ports):
        if port_is_free(port) and port_is_free(port + 1):
            return port
    raise AndroidError("no free emulator port")


def encode_lines(lines) -> str:
    """Pack (weight, text) pairs in one shell-safe argument."""
    text = "\n".join(f"{wght}\t{text}" for wght, text in lines)
    return base64.b64encode(text.encode()).decode()


def check_result(output: str) -> None:
    if "INSTRUMENTATION_RESULT: result=OK" not in output:
        raise AndroidError(f"the probe failed:\n{output}")


@dataclass(frozen=True)
class Device:
    sdk: Sdk
    serial: str
    proc: subprocess.Popen | None = None  # the emulator process

    def check_alive(self) -> None:
        if self.proc and self.proc.poll() is not None:
            raise AndroidError(f"the emulator stopped, see {WORK / 'emulator.log'}")

    def adb(self, *args, timeout: float = 60, attempts: int = ATTEMPTS) -> bytes:
        """Run adb. After a lost connection, try again: all the commands are repeatable."""
        for _ in range(attempts - 1):
            try:
                return self.sdk.run(self.sdk.adb, "-s", self.serial, *args, timeout=timeout)
            except AndroidError as error:
                if not LOST.search(error.output):
                    raise
            self.check_alive()
            time.sleep(PAUSE)
        return self.sdk.run(self.sdk.adb, "-s", self.serial, *args, timeout=timeout)

    def pull_image(self) -> Image.Image:
        """Get the image. A lost connection can truncate it without an adb error."""
        png = b""
        for _ in range(ATTEMPTS):
            png = self.adb("exec-out", "run-as", PACKAGE, "cat", "files/out.png")
            try:
                return Image.open(io.BytesIO(png)).convert("L")
            except OSError:
                self.check_alive()
            time.sleep(PAUSE)
        raise AndroidError(f"not a complete PNG: {len(png)} bytes, {png[:200]!r}")

    def booted(self) -> bool:
        try:
            return (
                self.adb("shell", "getprop", "sys.boot_completed", timeout=10, attempts=1).strip()
                == b"1"
            )
        except AndroidError:
            return False

    def render(self, font: Path, lines, px: int, hinted: bool) -> Image.Image:
        """Draw one line for each (weight, text) pair. Returns a grayscale image."""
        # The font names contain [ and ], which the device shell can expand.
        remote = f"{DEVICE_DIR}/font.ttf"
        self.adb("push", font, remote)
        self.adb("shell", "chmod", "644", remote)
        args = {
            "font": remote,
            "px": px,
            "hint": "on" if hinted else "off",
            "lines": encode_lines(lines),
        }
        extras = [part for key, value in args.items() for part in ("-e", key, value)]
        output = self.adb("shell", "am", "instrument", "-w", *extras, f"{PACKAGE}/.Probe")
        check_result(output.decode(errors="replace"))
        return self.pull_image()

    def waterfall(self, font: Path, px: int, hinted: bool) -> Image.Image:
        return self.render(font, [(w, SAMPLES[0]) for w, _ in WEIGHTS], px, hinted)


def wait_for_boot(device: Device, timeout: float = 240) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        device.check_alive()
        if device.booted():
            return
        time.sleep(1)
    raise AndroidError(f"the emulator did not start in {timeout:.0f} s")


def stop(proc: subprocess.Popen) -> None:
    """Stop our process only. "emu kill" could stop another emulator on the same port."""
    try:
        proc.terminate()
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass
    finally:  # also after a second Ctrl-C
        proc.kill()
        proc.wait()


def stop_adb_server(sdk: Sdk) -> None:
    try:
        sdk.run(sdk.adb, "kill-server", timeout=10)
    except AndroidError:
        pass  # no server runs


@contextmanager
def emulator(sdk: Sdk):
    """Start a headless emulator with a temporary AVD. Yields a Device with the probe APK."""
    apk = build_apk(sdk)
    port = free_port()
    cmd = [str(sdk.emulator), "-avd", AVD_NAME, "-port", str(port)]
    cmd += ["-no-window", "-no-audio", "-no-boot-anim", "-no-snapshot", "-no-metrics"]
    cmd += ["-gpu", "swiftshader_indirect"]
    with tempfile.TemporaryDirectory(prefix="latovar-avd-", ignore_cleanup_errors=True) as tmp:
        write_avd(Path(tmp))
        env = sdk.env() | {"ANDROID_AVD_HOME": tmp}
        with (WORK / "emulator.log").open("wb") as log:
            proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
        device = Device(sdk, f"emulator-{port}", proc)
        try:
            wait_for_boot(device)
            device.adb("install", "-r", apk)
            yield device
        finally:
            try:
                stop(proc)
            finally:
                stop_adb_server(sdk)
