"""Shared settings for the LatoVar pipeline: paths, styles and weight names."""

from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "build" / "LatoVar"
FONTS = BUILD / "fonts"
PROOF = BUILD / "proof"
QA = BUILD / "qa"

FAMILY = "LatoVar"
LITE_FAMILY = "LatoVar Lite"
FULL_DEFAULT = 400  # default weight of the full version: Regular
FL9_APP = Path("/Applications/FontLab 9.app/Contents/MacOS/FontLab 9")
FL9_UFO_PROFILE = "DesignSpace + UFO"
FL9_VF_PROFILE = "Variable TT"

# User-facing weight value and the style name that FontLab and Lato use.
WEIGHTS = (
    (100, "Hairline"),
    (200, "Thin"),
    (300, "Light"),
    (400, "Regular"),
    (500, "Medium"),
    (600, "Semibold"),
    (700, "Bold"),
    (800, "Heavy"),
    (900, "Black"),
)


@dataclass(frozen=True)
class Style:
    """One font file: upright or italic, full (default Regular) or lite (default Hairline).

    FontLab exports one 2-master VF for each style (key). The lite version is
    this VF. For the full version, finalize moves the default to Regular,
    which adds a third master at wght 400. The two versions share the work folder.
    """

    key: str
    vfj: Path
    italic: bool
    lite: bool = False

    @property
    def id(self) -> str:
        return self.key + ("Lite" if self.lite else "")

    @property
    def family(self) -> str:
        return LITE_FAMILY if self.lite else FAMILY

    @property
    def ps_family(self) -> str:
        return self.family.replace(" ", "")

    @property
    def default_weight(self) -> int | None:
        """New default weight for finalize, or None to keep the FontLab default (Hairline)."""
        return None if self.lite else FULL_DEFAULT

    @property
    def work(self) -> Path:
        return BUILD / "work" / self.key

    @property
    def build_vfj(self) -> Path:
        """Build copy of the VFJ that FontLab opens (see fl9_run.prepare_vfj)."""
        return self.work / f"{FAMILY}-{self.key}.vfj"

    @property
    def fl9_vf_dir(self) -> Path:
        return self.work / "fl9-vf"

    @property
    def fl9_ufo_dir(self) -> Path:
        return self.work / "fl9-ufo"

    @property
    def fixed_ufo_dir(self) -> Path:
        return self.work / "ufo-fixed"

    @property
    def reference(self) -> Path:
        """fontc build from the UFO masters. The two versions of a style share it."""
        return self.work / f"{FAMILY}-{self.key}-reference.ttf"

    @property
    def stem(self) -> str:
        return f"{self.ps_family}-Italic[wght]" if self.italic else f"{self.ps_family}[wght]"

    @property
    def ttf(self) -> Path:
        return FONTS / f"{self.stem}.ttf"

    @property
    def woff2(self) -> Path:
        return FONTS / f"{self.stem}.woff2"


UPRIGHT = Style("Upr", REPO / "sources" / "Lato3Upr2M.vfj", italic=False)
ITALIC = Style("Ita", REPO / "sources" / "Lato3Ita2M.vfj", italic=True)
UPRIGHT_LITE = Style("Upr", UPRIGHT.vfj, italic=False, lite=True)
ITALIC_LITE = Style("Ita", ITALIC.vfj, italic=True, lite=True)
SOURCES = (UPRIGHT, ITALIC)  # one FontLab export and one fontc reference for each
STYLES = (UPRIGHT, ITALIC, UPRIGHT_LITE, ITALIC_LITE)
FAMILIES = ((UPRIGHT, ITALIC), (UPRIGHT_LITE, ITALIC_LITE))
