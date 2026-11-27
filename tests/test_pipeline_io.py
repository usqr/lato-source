"""Unit tests for the file and render helpers. No FontLab and no LatoVar build necessary."""

import subprocess
from dataclasses import replace

import numpy as np
import pytest
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.ttLib import TTFont
from PIL import Image

import finalize
import fl9_run
import pipeline
import proof
import reference
from config import UPRIGHT
from test_pipeline_units import master, tiny_vf


@pytest.fixture
def style(tmp_path, monkeypatch):
    """UPRIGHT with all build paths moved to tmp_path."""
    monkeypatch.setattr("config.BUILD", tmp_path)
    monkeypatch.setattr("config.FONTS", tmp_path / "fonts")
    monkeypatch.setattr(type(UPRIGHT), "work", property(lambda s: tmp_path / "work" / s.key))
    monkeypatch.setattr(type(UPRIGHT), "ttf", property(lambda s: tmp_path / "fonts" / "v.ttf"))
    monkeypatch.setattr(type(UPRIGHT), "woff2", property(lambda s: tmp_path / "fonts" / "v.woff2"))
    return replace(UPRIGHT)


# proof ------------------------------------------------------------------


def test_paste_clips_at_the_canvas_edge():
    canvas = np.zeros((4, 4), dtype=np.uint8)
    proof.paste(canvas, np.full((3, 3), 200, dtype=np.uint8), 2, -1)
    assert canvas[:2, 2:].tolist() == [[200, 200], [200, 200]]
    assert canvas[:, :2].sum() == 0 and canvas[2:].sum() == 0


def test_stack_puts_images_below_each_other():
    out = proof.stack([Image.new("L", (5, 2), 0), Image.new("L", (3, 4), 0)])
    assert out.size == (5, 6)


def test_renderer_draws_ink(tmp_path):
    renderer = proof.Renderer(tiny_vf(tmp_path / "vf.ttf"), 400, 40)
    pixels, _, _ = renderer.glyph(1)
    assert pixels.sum() > 0
    line = renderer.line("AA")
    assert np.asarray(line).min() < 128


def test_glyph_grid_has_a_cell_for_each_glyph(tmp_path):
    image = proof.glyph_grid(tiny_vf(tmp_path / "vf.ttf"), 400, cell=20, cols=2)
    assert image.size == (40, 20)


def test_write_specimen_copies_the_template(tmp_path, monkeypatch):
    monkeypatch.setattr(proof, "PROOF", tmp_path)
    target = proof.write_specimen()
    assert target.read_text().startswith("<!doctype html>")
    assert "LatoVar[wght].woff2" in target.read_text()


# reference ---------------------------------------------------------------


def test_reference_build_compiles_a_designspace(tmp_path):
    doc = DesignSpaceDocument()
    doc.addAxis(AxisDescriptor(name="weight", tag="wght", minimum=0, default=0, maximum=1000))
    for value in (0, 1000):
        font = master(composite=True)
        font.info.unitsPerEm, font.info.familyName = 1000, "T"
        font.info.styleName = str(value)
        font.save(tmp_path / f"M{value}.ufo", overwrite=True)
        doc.addSource(
            SourceDescriptor(path=str(tmp_path / f"M{value}.ufo"), location={"weight": value})
        )
    doc.write(tmp_path / "t.designspace")
    out = reference.build(tmp_path / "t.designspace", tmp_path / "out" / "t.ttf")
    assert "fvar" in TTFont(out)


def test_reference_build_reports_fontc_errors(tmp_path):
    with pytest.raises(RuntimeError, match="fontc failed"):
        reference.build(tmp_path / "missing.designspace", tmp_path / "t.ttf")


# fl9_run ------------------------------------------------------------------


def test_write_job_lists_both_exports(style, monkeypatch, tmp_path):
    monkeypatch.setattr(fl9_run, "JOB", tmp_path / "job.json")
    monkeypatch.setattr(fl9_run, "LOG", tmp_path / "fl9.log")
    spec = fl9_run.write_job([style])
    assert spec["log"] == str(tmp_path / "fl9.log")
    assert (tmp_path / "job.json").exists() and len(spec["jobs"][0]["exports"]) == 2


def test_exported_vf_needs_exactly_one_file(style):
    style.fl9_vf_dir.mkdir(parents=True)
    with pytest.raises(fl9_run.FontLabError):
        fl9_run.exported_vf(style)
    (style.fl9_vf_dir / "a.ttf").write_bytes(b"")
    assert fl9_run.exported_vf(style).name == "a.ttf"


def test_exported_designspace_needs_exactly_one_file(style):
    style.fl9_ufo_dir.mkdir(parents=True)
    with pytest.raises(fl9_run.FontLabError):
        fl9_run.exported_designspace(style)


def test_pending_crash_reports_lists_json_files(tmp_path):
    assert fl9_run.pending_crash_reports(tmp_path / "missing") == []
    (tmp_path / "a.json").write_text("{}")
    assert fl9_run.pending_crash_reports(tmp_path) == [tmp_path / "a.json"]


def test_wait_returns_the_log_when_the_process_ends(monkeypatch, tmp_path):
    monkeypatch.setattr(fl9_run, "LOG", tmp_path / "fl9.log")
    (tmp_path / "fl9.log").write_text("DONE\n")
    proc = subprocess.Popen(["true"])
    assert fl9_run.wait(proc, timeout=10) == "DONE\n"


def test_wait_kills_a_process_after_the_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(fl9_run, "LOG", tmp_path / "fl9.log")
    proc = subprocess.Popen(["sleep", "30"])
    with pytest.raises(fl9_run.FontLabError, match="did not finish"):
        fl9_run.wait(proc, timeout=0.1)
    assert proc.wait(timeout=5) != 0


# finalize.write and build ----------------------------------------------------


def test_finalize_write_makes_ttf_and_woff2(style, tmp_path):
    font = finalize.finalize(tiny_vf(tmp_path / "in.ttf"), style)
    paths = finalize.write(font, style)
    assert [p.suffix for p in paths] == [".ttf", ".woff2"]
    assert TTFont(paths[1]).flavor == "woff2"


def test_version_string_uses_font_revision(tmp_path):
    font = TTFont(tiny_vf(tmp_path / "vf.ttf"))
    font["head"].fontRevision = 3.1
    assert finalize.version_string(font) == "Version 3.100"


def test_build_rejects_an_unknown_step():
    with pytest.raises(SystemExit):
        pipeline.main(["nothing"])


def test_build_all_runs_every_step_in_order(monkeypatch):
    done = []
    monkeypatch.setattr(
        pipeline, "STEPS", {k: (lambda k=k: done.append(k)) for k in pipeline.STEPS}
    )
    assert pipeline.main(["all"]) == 0
    assert done == ["fl9", "reference", "finalize", "proof"]
