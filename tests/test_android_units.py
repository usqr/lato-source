"""Unit tests for android.py. No Android SDK, emulator or LatoVar build necessary."""

import base64
import io
import re
import signal
import subprocess
import sys

import pytest
from PIL import Image

import android
from android import AndroidError, Device, Sdk
from config import REPO, STYLES


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()


def ended_process():
    proc = subprocess.Popen([sys.executable, "-c", ""])
    proc.wait()
    return proc


@pytest.fixture
def sdk(tmp_path):
    root, jdk = tmp_path / "sdk", tmp_path / "jdk"
    for name in ("aapt2", "d8", "zipalign", "apksigner"):
        touch(root / "build-tools" / "35.0.0" / name)
    (root / "build-tools" / "9.0.0").mkdir()
    for path in (f"platforms/android-{android.API}/android.jar", "platform-tools/adb"):
        touch(root / path)
    touch(root / "emulator" / "emulator")
    touch(root / android.IMAGE / "system.img")
    touch(jdk / "bin" / "javac")
    (jdk / "release").write_text('JAVA_VERSION="17.0.20.1"\n')
    return Sdk(root, jdk)


def test_complete_sdk_has_no_missing_parts(sdk):
    assert sdk.missing() == []
    assert sdk.build_tools.name == "35.0.0"  # 9.0.0 is older, but sorts last as text


def test_missing_names_each_lost_part(sdk):
    (sdk.root / android.IMAGE / "system.img").unlink()
    lost = Sdk(sdk.root, None).missing()
    assert len(lost) == 2
    assert "system.img" in lost[0] and "JDK" in lost[1]


def test_missing_accepts_an_absent_sdk(tmp_path):
    assert Sdk(tmp_path / "none", None).missing()


def test_sdk_root_obeys_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path))
    assert android.sdk_root() == tmp_path


def test_sdk_root_has_a_default(monkeypatch):
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        monkeypatch.delenv(name, raising=False)
    assert android.sdk_root().parts[-3:] == ("Library", "Android", "sdk")


def test_java_home_obeys_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("JAVA_HOME", str(tmp_path))
    assert android.java_home() == tmp_path


def test_java_home_is_none_without_a_jdk(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "java_home")

    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(subprocess, "run", fail)
    assert android.java_home() is None


def test_java_home_does_not_use_failfast(monkeypatch):
    """Regression: with -F, java_home rejects "17+" and all the Android tests skip."""

    def run(cmd, **kwargs):
        assert "-F" not in cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="/jdk\n")

    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    assert str(android.java_home()) == "/jdk"


def test_an_old_jdk_is_a_missing_part(sdk):
    (sdk.jdk / "release").write_text('JAVA_VERSION="11.0.32"')
    assert sdk.missing() == [f"JDK 17 or later (found: {sdk.jdk})"]


def test_run_reports_the_output_of_a_failed_command(sdk):
    with pytest.raises(AndroidError, match="bad font") as caught:
        sdk.run(sys.executable, "-c", "import sys; sys.exit('bad font')")
    assert caught.value.output.strip() == "bad font"  # adb() searches this text


def test_run_reports_a_timeout(sdk):
    with pytest.raises(AndroidError, match="did not finish"):
        sdk.run(sys.executable, "-c", "import time; time.sleep(9)", timeout=0.1)


def test_write_avd_uses_the_fixed_image(tmp_path):
    android.write_avd(tmp_path)
    config = (tmp_path / "latovar.avd" / "config.ini").read_text()
    assert f"image.sysdir.1={android.IMAGE}/" in config
    assert str(tmp_path / "latovar.avd") in (tmp_path / "latovar.ini").read_text()


def test_free_port_skips_a_pair_in_use(monkeypatch):
    monkeypatch.setattr(android, "port_is_free", lambda port: port not in (5584, 5583))
    assert android.free_port() == 5580
    monkeypatch.setattr(android, "port_is_free", lambda port: False)
    with pytest.raises(AndroidError, match="no free"):
        android.free_port()


def test_encode_lines_keeps_unicode():
    decoded = base64.b64decode(android.encode_lines([(100, "Zażółć"), (900, "Ξ")])).decode()
    assert decoded == "100\tZażółć\n900\tΞ"


def test_check_result_reports_a_probe_error():
    android.check_result("INSTRUMENTATION_RESULT: result=OK\nINSTRUMENTATION_CODE: -1")
    with pytest.raises(AndroidError, match="rejected"):
        android.check_result("INSTRUMENTATION_RESULT: result=Android rejected the font")


def test_wait_for_boot_stops_when_the_emulator_stops(sdk):
    with pytest.raises(AndroidError, match="emulator stopped"):
        android.wait_for_boot(Device(sdk, "emulator-0", ended_process()))


def test_wait_for_boot_returns_after_the_boot(sdk, monkeypatch):
    monkeypatch.setattr(Sdk, "run", lambda *args, **kwargs: b"1\n")
    android.wait_for_boot(Device(sdk, "emulator-0"))


def test_wait_for_boot_reports_a_timeout(sdk, monkeypatch):
    monkeypatch.setattr(Device, "booted", lambda self: False)
    with pytest.raises(AndroidError, match="did not start"):
        android.wait_for_boot(Device(sdk, "emulator-0"), timeout=0.01)


@pytest.mark.parametrize(
    ("error", "calls"),
    (
        ("error: device offline", 3),
        ("error: device 'emulator-0' not found", 3),
        ("error: device still authorizing", 3),
        ("error: closed", 3),
        ("adb: error: connect failed: closed", 3),
        ("adb: failed to run abb_exec. Error: closed", 3),
        ("adb: error: connect failed: device still connecting", 3),
        ("error: protocol fault (couldn't read status): Undefined error: 0", 3),
        ("Connection reset by peer", 3),
        ("INSTALL_FAILED", 1),
        ("/system/bin/sh: am: not found", 1),
    ),
)
def test_adb_tries_again_only_after_a_lost_connection(sdk, monkeypatch, error, calls):
    """Regression: adb lost the emulator, and the Android tests failed."""
    seen = []

    def run(self, *args, **kwargs):
        seen.append(args)
        raise AndroidError(f"/offline/adb failed: {error}", error)

    monkeypatch.setattr(Sdk, "run", run)
    monkeypatch.setattr(android, "PAUSE", 0)
    with pytest.raises(AndroidError, match=re.escape(error)):
        Device(sdk, "emulator-0").adb("push", attempts=3)
    assert len(seen) == calls


def test_adb_continues_after_a_lost_connection(sdk, monkeypatch):
    answers = [AndroidError("lost", "device offline"), b"done"]

    def run(self, *args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, AndroidError):
            raise answer
        return answer

    monkeypatch.setattr(Sdk, "run", run)
    monkeypatch.setattr(android, "PAUSE", 0)
    assert Device(sdk, "emulator-0").adb("push") == b"done"


def test_adb_does_not_try_again_after_the_emulator_stops(sdk, monkeypatch):
    def run(self, *args, **kwargs):
        raise AndroidError("lost", "device offline")

    monkeypatch.setattr(Sdk, "run", run)
    with pytest.raises(AndroidError, match="emulator stopped"):
        Device(sdk, "emulator-0", ended_process()).adb("push")


def test_stop_ends_the_process_after_an_interrupt(monkeypatch):
    """A second Ctrl-C must not leave the emulator."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    wait = proc.wait

    def interrupted(timeout=None):
        if timeout:
            raise KeyboardInterrupt
        return wait(timeout=10)

    monkeypatch.setattr(proc, "terminate", lambda: None)
    monkeypatch.setattr(proc, "wait", interrupted)
    with pytest.raises(KeyboardInterrupt):
        android.stop(proc)
    assert proc.returncode == -signal.SIGKILL


def test_stop_lets_the_emulator_end_by_itself():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    android.stop(proc)
    assert proc.returncode == -signal.SIGTERM


def test_stop_kills_a_process_that_does_not_end(monkeypatch):
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    wait = proc.wait
    monkeypatch.setattr(proc, "terminate", lambda: None)
    monkeypatch.setattr(proc, "wait", lambda timeout=None: wait(0.1 if timeout else 10))
    android.stop(proc)
    assert proc.returncode == -signal.SIGKILL


def test_stop_accepts_an_ended_process():
    android.stop(ended_process())


@pytest.mark.parametrize("failure", ("boot", "install", "stop"))
def test_emulator_cleans_up_after_a_failure(sdk, monkeypatch, tmp_path, failure):
    calls = []

    def fail(*args, **kwargs):
        raise AndroidError("failed")

    monkeypatch.setattr(android, "WORK", tmp_path)
    monkeypatch.setattr(android, "build_apk", lambda sdk: tmp_path / "probe.apk")
    monkeypatch.setattr(android, "free_port", lambda: 5584)
    monkeypatch.setattr(android.subprocess, "Popen", lambda *args, **kwargs: "process")

    def wait_for_boot(device):
        assert device.proc == "process"
        if failure == "boot":
            fail()

    def stop(proc):
        calls.append(proc)
        if failure == "stop":
            fail()

    monkeypatch.setattr(android, "wait_for_boot", wait_for_boot)
    monkeypatch.setattr(Device, "adb", fail if failure == "install" else lambda *args: b"")
    monkeypatch.setattr(android, "stop", stop)
    monkeypatch.setattr(android, "stop_adb_server", lambda sdk: calls.append("server"))
    with pytest.raises(AndroidError, match="failed"), android.emulator(sdk):
        pass
    assert calls == ["process", "server"]


def test_stop_adb_server_accepts_no_server(sdk, monkeypatch):
    def run(self, *args, **kwargs):
        assert args == (sdk.adb, "kill-server")
        raise AndroidError("cannot connect to daemon")

    monkeypatch.setattr(Sdk, "run", run)
    android.stop_adb_server(sdk)


def test_pull_image_reports_data_that_is_not_a_png(sdk, monkeypatch):
    monkeypatch.setattr(Device, "adb", lambda self, *args: b"run-as: unknown package")
    monkeypatch.setattr(android, "PAUSE", 0)
    with pytest.raises(AndroidError, match="unknown package"):
        Device(sdk, "emulator-0").pull_image()


def test_pull_image_stops_after_the_emulator_stops(sdk, monkeypatch):
    monkeypatch.setattr(Device, "adb", lambda self, *args: b"")
    with pytest.raises(AndroidError, match="emulator stopped"):
        Device(sdk, "emulator-0", ended_process()).pull_image()


def test_all_baselines_exist():
    """A lost baseline only skips the visual test."""
    expected = {
        f"{s.id}-waterfall-{hint}-{px}px.png"
        for s in STYLES
        for hint in ("hinted", "unhinted")
        for px in (12, 16, 28)
    }
    folder = REPO / "tests" / "visual" / "baseline" / "android"
    assert {p.name for p in folder.glob("*.png")} == expected


def test_pull_image_gets_a_truncated_image_again(sdk, monkeypatch):
    buffer = io.BytesIO()
    Image.effect_noise((50, 50), 90).save(buffer, "PNG")
    png = buffer.getvalue()
    answers = [png[:500], png]
    monkeypatch.setattr(Device, "adb", lambda self, *args: answers.pop(0))
    monkeypatch.setattr(android, "PAUSE", 0)
    assert Device(sdk, "emulator-0").pull_image().size == (50, 50)
    assert answers == []


def test_env_uses_the_private_adb_server(sdk, monkeypatch):
    monkeypatch.setenv("ADB_SERVER_SOCKET", "tcp:5037")
    assert "ADB_SERVER_SOCKET" not in sdk.env()
    assert sdk.env()["ANDROID_ADB_SERVER_PORT"] == android.ADB_PORT
