"""Fixes for known errors in the VFJ design data.

The pipeline applies these fixes to the build copy of the VFJ (see
fl9_run.prepare_vfj). The files in sources/ do not change.

A VFJ contour is a list of node strings. Each node string has one or more
"x y" pairs and optional flags ("s", "g2", "{n:'name'}"). The last pair is
the on-curve point, the pairs before it are off-curve points. If the last
node has the flag "c", its on-curve point is the start point: the contour
closes with a curve. Without "c", the contour closes with a line.
"""

from dataclasses import dataclass

CLOSE = "c"


@dataclass(frozen=True)
class Point:
    """One on-curve point and the off-curve points of the segment that ends at it."""

    on: tuple[str, str]
    offs: tuple[tuple[str, str], ...]
    flags: tuple[str, ...]

    def xy(self) -> tuple[float, float]:
        return float(self.on[0]), float(self.on[1])


def parse_node(node: str) -> tuple[list[tuple[str, str]], list[str]]:
    tokens = node.split()
    numbers = [t for t in tokens if is_number(t)]
    flags = [t for t in tokens if not is_number(t)]
    pairs = list(zip(numbers[0::2], numbers[1::2], strict=True))
    return pairs, flags


def is_number(token: str) -> bool:
    try:
        float(token)
    except ValueError:
        return False
    return True


def parse(nodes: list[str]) -> list[Point]:
    """Cyclic list of points. Point 0 is the start point."""
    first, first_flags = parse_node(nodes[0])
    points = [Point(first[-1], (), tuple(first_flags))]
    for node in nodes[1:]:
        pairs, flags = parse_node(node)
        if CLOSE in flags:
            points[0] = Point(points[0].on, tuple(pairs), points[0].flags)
            continue
        points.append(Point(pairs[-1], tuple(pairs[:-1]), tuple(flags)))
    return points


def node_text(pairs, flags) -> str:
    return "  ".join(f"{x} {y}" for x, y in pairs) + "".join(f" {f}" for f in flags)


def serialize(points: list[Point]) -> list[str]:
    nodes = [node_text([points[0].on], points[0].flags)]
    nodes += [node_text([*p.offs, p.on], p.flags) for p in points[1:]]
    if points[0].offs:
        nodes.append(node_text(points[0].offs, [CLOSE]))
    return nodes


def reverse(points: list[Point]) -> list[Point]:
    """The same contour in the other direction, with the same start point."""
    count = len(points)
    out = []
    for i in range(count):
        point = points[-i % count]
        after = points[(-i + 1) % count]
        out.append(Point(point.on, tuple(reversed(after.offs)), point.flags))
    return out


def rotate(points: list[Point], start: int) -> list[Point]:
    return points[start:] + points[:start]


def signature(points: list[Point]) -> tuple[int, ...]:
    return tuple(len(p.offs) for p in points)


def normalized(points: list[Point]) -> list[tuple[float, float]]:
    xs, ys = zip(*(p.xy() for p in points), strict=True)
    w, h = (max(xs) - min(xs)) or 1, (max(ys) - min(ys)) or 1
    return [((x - min(xs)) / w, (y - min(ys)) / h) for x, y in zip(xs, ys, strict=True)]


def distance(a: list[Point], b: list[Point]) -> float:
    pairs = zip(normalized(a), normalized(b), strict=True)
    return sum((ax - bx) ** 2 + (ay - by) ** 2 for (ax, ay), (bx, by) in pairs)


def match(target: list[Point], contour: list[Point]) -> list[Point]:
    """Contour with the direction and start point that best match the target contour."""
    candidates = [rotate(c, i) for c in (contour, reverse(contour)) for i in range(len(contour))]
    compatible = [c for c in candidates if signature(c) == signature(target)]
    if not compatible:
        raise ValueError("no compatible direction and start point")
    return min(compatible, key=lambda c: distance(target, c))


def contours(layer: dict) -> list[dict]:
    elements = layer.get("elements", [])
    return [c for e in elements for c in e.get("elementData", {}).get("contours", [])]


def match_masters(glyph: dict, default_layer: str) -> int:
    """Align the contours of all master layers to the contours of the default layer."""
    layers = {layer["name"]: layer for layer in glyph["layers"]}
    targets = [parse(c["nodes"]) for c in contours(layers[default_layer])]
    changed = 0
    for name, layer in layers.items():
        if name == default_layer:
            continue
        for target, contour in zip(targets, contours(layer), strict=True):
            fixed = serialize(match(target, parse(contour["nodes"])))
            changed += fixed != contour["nodes"]
            contour["nodes"] = fixed
    return changed


def set_advance(glyph: dict, advance: int) -> None:
    """Set the advance width and center the outline in it, in all layers."""
    for layer in glyph["layers"]:
        shift = round((advance - layer.get("advanceWidth", 0)) / 2)
        if not layer.get("advanceWidth"):
            shift = round((advance - ink_width(layer)) / 2 - ink_left(layer))
        for element in layer.get("elements", []):
            transform = element.setdefault("transform", {})
            transform["xOffset"] = transform.get("xOffset", 0) + shift
        layer["advanceWidth"] = advance


def ink_xs(layer: dict) -> list[float]:
    return [float(x) for c in contours(layer) for n in c["nodes"] for x, _ in parse_node(n)[0]]


def ink_left(layer: dict) -> float:
    return min(ink_xs(layer))


def ink_width(layer: dict) -> float:
    return max(ink_xs(layer)) - min(ink_xs(layer))


# (style key, glyph name) -> fix. See tests/known_issues.py for the history.
CONTOURS = {("Ita", "exclamdown"), ("Ita", "c_h"), ("Ita", "c_k")}
# quarternote-musical (U+2669) is a thin vertical line with zero advance.
ADVANCES = {
    ("Ita", "six"): 1160,
    ("Upr", "quarternote-musical"): 600,
    ("Ita", "quarternote-musical"): 600,
}


def apply(vfj: dict, key: str) -> list[str]:
    """Apply all fixes for one style. Return the names of the changed glyphs."""
    font = vfj["font"]
    default = font.get("defaultMaster") or font["masters"][0]["fontMaster"]["name"]
    done = []
    for glyph in font["glyphs"]:
        name = glyph["name"]
        if (key, name) in CONTOURS and match_masters(glyph, default):
            done.append(name)
        if (key, name) in ADVANCES:
            set_advance(glyph, ADVANCES[(key, name)])
            done.append(name)
    return done
