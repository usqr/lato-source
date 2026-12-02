"""Visual tests in the Android text stack. They need the local Android SDK and a JDK.

The images must be identical, because the renders are repeatable and the image is
fixed. A missing baseline skips the test: a person must examine the images in
build/LatoVar/proof/android, and then approve them:
    LATOVAR_UPDATE_BASELINE=1 uv run pytest tests/test_android_visual.py
"""

import os
from functools import cache

import numpy as np
import pytest
from PIL import Image, ImageChops

import android
from config import ITALIC, PROOF, UPRIGHT
from test_font_visual import BASELINE, DIFF_DIR, SNAPSHOT_TOLERANCE, pixel_change

MISSING = android.find_sdk().missing()
pytestmark = [
    pytest.mark.font,
    pytest.mark.visual,
    pytest.mark.android,
    pytest.mark.skipif(bool(MISSING), reason=f"Android SDK parts missing: {MISSING}"),
]

SIZES = (12, 16, 28)
STEMS = ("H", "n", "l")
STEM_TOLERANCE = 0.25  # pixels, for all stems of one letter together


@pytest.fixture(scope="module")
def device():
    """One emulator starts for all the tests."""
    with android.emulator(android.find_sdk()) as emulator:
        yield emulator


@pytest.fixture(scope="module")
def waterfall(device):
    """Cached waterfall renders. "attempt" is a part of the cache key."""
    return cache(lambda ttf, px, hinted, attempt=1: device.waterfall(ttf, px, hinted))


@pytest.mark.parametrize("hinted", (True, False), ids=("hinted", "unhinted"))
@pytest.mark.parametrize("px", SIZES)
def test_android_matches_baseline(style, waterfall, px, hinted):
    image = waterfall(style.ttf, px, hinted)
    name = f"{style.id}-waterfall-{'hinted' if hinted else 'unhinted'}-{px}px.png"
    proof = PROOF / "android" / name
    proof.parent.mkdir(parents=True, exist_ok=True)
    image.save(proof, optimize=True)
    target = BASELINE / "android" / name
    if os.environ.get("LATOVAR_UPDATE_BASELINE"):
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target, optimize=True)
        pytest.skip(f"baseline written: {name} (review it, then commit it)")
    if not target.exists():
        pytest.skip(f"no approved baseline, see {proof}")
    approved = Image.open(target).convert("L")
    same = image.size == approved.size and image.tobytes() == approved.tobytes()
    if not same:
        (DIFF_DIR / "android").mkdir(parents=True, exist_ok=True)
        ImageChops.difference(image, approved).save(DIFF_DIR / "android" / name)
    assert same, f"the image is not identical to {target}, see {DIFF_DIR}"


def test_android_render_is_repeatable(style, waterfall):
    first, second = (waterfall(style.ttf, 12, True, attempt=n) for n in (1, 2))
    assert first.tobytes() == second.tobytes()


def test_android_applies_the_weight_axis(style, waterfall):
    """Each weight must have more ink than the lighter weight (unhinted)."""
    pixels = 255 - np.asarray(waterfall(style.ttf, 28, False), dtype=int)
    ink = [int(row.sum()) for row in np.split(pixels, len(android.WEIGHTS))]
    assert ink == sorted(set(ink)), ink


def test_android_hinting_is_active(style, waterfall):
    hinted, plain = (waterfall(style.ttf, 12, h) for h in (True, False))
    assert pixel_change(hinted, plain) > 0.01


def stem_ink(image, px, lines) -> list[float]:
    """Width of the ink in pixels in each line, at a height that has only vertical stems."""
    ink = (255 - np.asarray(image, dtype=float)) / 255
    rows = [round(px * 2 * i + px * 1.4) for i in range(lines)]
    low, high = round(px * 0.17), round(px * 0.26)
    return [float(ink[y - high : y - low].sum(axis=1).mean()) for y in rows]


@pytest.mark.parametrize(("px", "wght"), ((28, 400), (12, 700), (16, 400)))
def test_android_hinting_keeps_stem_widths(style, device, px, wght):
    """Regression: x hints rounded each stem to full pixels, for example H 3 px and l 2 px."""
    lines = [(wght, text) for text in STEMS]
    hinted, plain = (
        stem_ink(device.render(style.ttf, lines, px, h), px, len(lines)) for h in (True, False)
    )
    changes = {t: round(a - b, 2) for t, a, b in zip(STEMS, hinted, plain, strict=True)}
    assert all(abs(c) <= STEM_TOLERANCE for c in changes.values()), changes


@pytest.mark.skipif(not (UPRIGHT.ttf.exists() and ITALIC.ttf.exists()), reason="not built")
def test_android_check_finds_a_wrong_font(waterfall):
    """Negative control: the italic font must not pass as the upright font."""
    upright, italic = (waterfall(s.ttf, 28, True) for s in (UPRIGHT, ITALIC))
    assert pixel_change(upright, italic) > SNAPSHOT_TOLERANCE * 10
