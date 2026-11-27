"""LatoVar pipeline driver.

Usage (from the repository root):
    uv run tools/latovar/pipeline.py all        # all steps in order
    uv run tools/latovar/pipeline.py fl9        # FontLab 9: UFO masters + hinted VF
    uv run tools/latovar/pipeline.py reference  # preflight + fontc reference VF
    uv run tools/latovar/pipeline.py finalize   # LatoVar names, STAT, WOFF2
    uv run tools/latovar/pipeline.py proof      # PNG proofs and HTML specimen
"""

import argparse
import sys

import finalize
import fl9_run
import preflight
import proof
import reference
from config import SOURCES, STYLES


def step_fl9() -> None:
    print(fl9_run.run())


def step_reference() -> None:
    """One fontc reference for each style. The two versions share it."""
    for style in SOURCES:
        source = fl9_run.exported_designspace(style)
        designspace, names = preflight.fix_designspace(source, style.fixed_ufo_dir)
        print(f"{style.id}: decomposed {names}")
        print(f"{style.id}: reference -> {reference.build(designspace, style.reference)}")


def step_finalize() -> None:
    for style in STYLES:
        font = finalize.finalize(fl9_run.exported_vf(style), style)
        for path in finalize.write(font, style):
            print(f"{style.id}: {path}")


def step_proof() -> None:
    for path in proof.build_all():
        print(path)


STEPS = {
    "fl9": step_fl9,
    "reference": step_reference,
    "finalize": step_finalize,
    "proof": step_proof,
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build the LatoVar variable fonts")
    parser.add_argument("step", choices=["all", *STEPS])
    args = parser.parse_args(argv)
    todo = list(STEPS) if args.step == "all" else [args.step]
    for name in todo:
        print(f"== {name}")
        STEPS[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
