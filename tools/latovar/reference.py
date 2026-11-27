"""Build an unhinted reference VF with fontc from the fixed UFO masters.

The tests compare the hinted FontLab VF with this open build. If the two
compilers agree on outlines, metrics and features, the FontLab binary is
a faithful compile of the sources.
"""

import shutil
import subprocess
from pathlib import Path


def fontc_path() -> str:
    exe = shutil.which("fontc")
    if not exe:
        raise RuntimeError("fontc not found. Run 'uv sync' first.")
    return exe


def build(designspace: Path, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [fontc_path(), str(designspace), "-o", str(output)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"fontc failed:\n{result.stdout}\n{result.stderr}")
    return output
