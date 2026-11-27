"""Run the FontLab 9 export step (fl9_export.vfpy) for all styles."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import design_fixes
from config import BUILD, FAMILY, FL9_APP, FL9_UFO_PROFILE, FL9_VF_PROFILE, SOURCES, Style

SCRIPT = Path(__file__).with_name("fl9_export.vfpy")
JOB = BUILD / "work" / "fl9-job.json"
LOG = BUILD / "work" / "fl9.log"


class FontLabError(RuntimeError):
    pass


CRASH_REPORTS = Path.home() / "Library/Application Support/FontLab/FontLab 9/crash-reports/pending"


def pending_crash_reports(folder: Path = CRASH_REPORTS) -> list[Path]:
    """FontLab shows a dialog for each pending crash report at startup. The dialog stops the job."""
    return sorted(folder.glob("*.json")) if folder.exists() else []


def fontlab_is_running() -> bool:
    """True if a FontLab process runs. Uses ps, because pgrep can fail without an error."""
    result = subprocess.run(["ps", "-axo", "comm"], capture_output=True, text=True, check=True)
    return any("FontLab" in line for line in result.stdout.splitlines())


def strip_tt_hints(vfj: dict) -> int:
    """Remove stored visual TrueType hints ('tth') from all glyph layers.

    Lato3Ita2M.vfj has old TT hints on the Hairline master only. FontLab then
    compiles only part of them for the VF, and many glyphs get no hinting.
    Without stored hints, FontLab autohints every glyph at export, in the two styles.
    """
    count = 0
    for glyph in vfj["font"]["glyphs"]:
        for layer in glyph.get("layers", []):
            if layer.pop("tth", None) is not None:
                count += 1
    return count


def rename(vfj: dict, family: str) -> None:
    """Use the LatoVar family name in the build copy, so the exported files use it too."""
    font = vfj["font"]
    font["info"]["tfn"] = family
    for master in font["masters"]:
        fm = master["fontMaster"]
        fm["sgn"] = family
        fm["ffn"] = f"{family} {fm['name']}"
        fm["psn"] = f"{family.replace(' ', '')}-{fm['name']}"


def prepare_vfj(style: Style) -> int:
    """Write the build copy of the VFJ. The source file does not change."""
    data = json.loads(style.vfj.read_text(encoding="utf-8"))
    removed = strip_tt_hints(data)
    print(f"{style.id}: design fixes in {design_fixes.apply(data, style.key)}")
    rename(data, FAMILY)
    style.build_vfj.parent.mkdir(parents=True, exist_ok=True)
    style.build_vfj.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return removed


def job_for(style: Style) -> dict:
    return {
        "vfj": str(style.build_vfj),
        "exports": [
            {
                "profile": FL9_UFO_PROFILE,
                "dest": str(style.fl9_ufo_dir),
                "content": "ContentMasters",
            },
            {
                "profile": FL9_VF_PROFILE,
                "dest": str(style.fl9_vf_dir),
                "content": "ContentInstances",
            },
        ],
    }


def write_job(styles=SOURCES) -> dict:
    for style in styles:
        for folder in (style.fl9_ufo_dir, style.fl9_vf_dir):
            shutil.rmtree(folder, ignore_errors=True)
    spec = {"log": str(LOG), "jobs": [job_for(s) for s in styles]}
    JOB.parent.mkdir(parents=True, exist_ok=True)
    JOB.write_text(json.dumps(spec, indent=2))
    LOG.unlink(missing_ok=True)
    return spec


def read_log() -> str:
    return LOG.read_text() if LOG.exists() else ""


def wait(proc: subprocess.Popen, timeout: float) -> str:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return read_log()
        time.sleep(2)
    proc.kill()
    raise FontLabError(f"FontLab did not finish in {timeout:.0f} s\n{read_log()}")


def run(timeout: float = 900) -> str:
    """Export UFO masters and the hinted VF for each style with FontLab 9."""
    if fontlab_is_running():
        raise FontLabError("FontLab is open. Save your work, quit FontLab, and run again.")
    if pending_crash_reports():
        raise FontLabError(
            "FontLab has a pending crash report. Open FontLab once, close the dialog, "
            "quit FontLab, and run again."
        )
    if not FL9_APP.exists():
        raise FontLabError(f"FontLab 9 not found at {FL9_APP}")
    for style in SOURCES:
        print(f"{style.id}: removed old TT hints from {prepare_vfj(style)} layers")
    write_job()
    proc = subprocess.Popen(
        [str(FL9_APP), str(SCRIPT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    log = wait(proc, timeout)
    if "DONE" not in log:
        raise FontLabError(f"FontLab export failed:\n{log}")
    return log


def exported_vf(style: Style) -> Path:
    found = sorted(style.fl9_vf_dir.glob("*.ttf"))
    if len(found) != 1:
        raise FontLabError(f"expected one VF in {style.fl9_vf_dir}, found {found}")
    return found[0]


def exported_designspace(style: Style) -> Path:
    found = sorted(style.fl9_ufo_dir.glob("*.designspace"))
    if len(found) != 1:
        raise FontLabError(f"expected one designspace in {style.fl9_ufo_dir}, found {found}")
    return found[0]
