"""FontBakery 'universal' profile (includes the OpenType profile).

A FAIL is permitted only when it is on this allowlist with a reason.
Each reason says why the pipeline does not change the font. The JSON and
text reports go to build/LatoVar/qa/.
"""

import json
import re
import subprocess
import sys

import pytest

from config import FAMILIES, QA

pytestmark = pytest.mark.font

ALLOWED_FAILS = {
    "family/win_ascent_and_descent": (
        "Kept as in static Lato 3, so line spacing on Windows does not change."
    ),
    "os2_metrics_match_hhea": "Kept as in static Lato 3, so line spacing does not change.",
    "case_mapping": (
        "IPA letters (U+0265, U+0266 and more) have no capital forms in the Lato design."
    ),
    "nested_components": (
        "FontLab export; renders correctly. Flattening changes gvar and is a source task."
    ),
    "opentype/glyf_non_transformed_duplicate_components": (
        "Source issue in f_j and f_f_j; reported for the designer."
    ),
}


def run_fontbakery(paths, report):
    QA.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "fontbakery",
        "check-universal",
        "--json",
        str(report),
        "-l",
        "WARN",
        *map(str, paths),
    ]
    with open(report.with_suffix(".txt"), "w") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=False)
    return json.loads(report.read_text())


def failing_checks(data):
    found = {}
    for section in data["sections"]:
        for check in section["checks"]:
            if check["result"] in ("FAIL", "ERROR"):
                key = check.get("key", [None, ""])[1]
                found[re.sub(r"^<FontBakeryCheck:|>$", "", key)] = check["result"]
    return found


@pytest.mark.parametrize("family", FAMILIES, ids=lambda f: f[0].family)
def test_fontbakery_has_no_new_fails(family):
    """One run for each family, so the family checks see upright and italic together."""
    if not all(s.ttf.exists() for s in family):
        pytest.skip("fonts not built")
    report = QA / f"fontbakery-{family[0].ps_family}.json"
    data = run_fontbakery([s.ttf for s in family], report)
    new = {k: v for k, v in failing_checks(data).items() if k not in ALLOWED_FAILS}
    assert not new, f"new FontBakery problems: {new}"
