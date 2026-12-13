"""Smooth shadings painted with the sh operator: the colour a shading shows
on the whole, so that a shape filled with a gradient (a bar painted as a
clip box and an axial shading: Office's gradient bars,
argumentative_theory-predictions_evidence-007) is read as one filled shape
of that colour.

Axial (type 2) and radial (type 3) shadings are read, their function
sampled (type 0, one input), exponential (type 2) or stitching (type 3) -
the colour at the middle of the stretch of an axial shading's axis that
the painted box shows (else of the domain) - in DeviceRGB, DeviceGray or
DeviceCMYK, or a Separation over one of them.  Anything else gives None.
"""

from __future__ import annotations

from typing import Any

from pdfminer.pdftypes import PDFStream, resolve1

from ..model import RGB
from .tint import numbers_of, tint_function

_MAX_SAMPLES = 1 << 16   # a sampled function of at most 65 536 samples (argumentative_theory-predictions_evidence-007: 512)
_MAX_DEPTH = 4           # stitching functions nested 4 deep at most (a guard against loops; argumentative_theory-predictions_evidence-007 nests none)


def _sampled(fn: PDFStream, t: float) -> list[float] | None:
    """A type 0 function of one input at t (within its domain): the
    nearest sample, decoded."""
    d = fn.attrs
    size = numbers_of(d.get("Size"))
    bps = resolve1(d.get("BitsPerSample"))
    rng = numbers_of(d.get("Range"))
    dom = numbers_of(d.get("Domain")) or [0.0, 1.0]
    if not size or len(size) != 1 or bps not in (8, 16) or not rng or len(rng) % 2:
        return None
    n_out, count = len(rng) // 2, int(size[0])
    if count < 1 or count > _MAX_SAMPLES:
        return None
    enc = numbers_of(d.get("Encode")) or [0.0, count - 1.0]
    dec = numbers_of(d.get("Decode")) or rng
    try:
        data = fn.get_data()
    except Exception:  # noqa: BLE001 - malformed PDF data can raise anything
        return None
    width = bps // 8
    if len(data) < count * n_out * width:
        return None
    lo, hi = dom[0], dom[1]
    u = 0.0 if hi == lo else (t - lo) / (hi - lo)
    k = min(count - 1, max(0, round(enc[0] + u * (enc[1] - enc[0]))))
    top = (1 << bps) - 1
    out = []
    for j in range(n_out):
        at = (k * n_out + j) * width
        raw = int.from_bytes(data[at:at + width], "big")
        out.append(dec[2 * j] + raw / top * (dec[2 * j + 1] - dec[2 * j]))
    return out


def _evaluate(fn: Any, t: float, depth: int = 0) -> list[float] | None:
    """A one-input function at t: sampled, exponential, stitching."""
    fn = resolve1(fn)
    d = fn.attrs if isinstance(fn, PDFStream) else fn
    if not isinstance(d, dict) or depth > _MAX_DEPTH:
        return None
    kind = resolve1(d.get("FunctionType"))
    if kind == 0 and isinstance(fn, PDFStream):
        return _sampled(fn, t)
    if kind == 2:
        f = tint_function(fn)
        return f(t) if f is not None else None
    if kind == 3:
        fns = resolve1(d.get("Functions"))
        bounds = numbers_of(d.get("Bounds")) or []
        dom = numbers_of(d.get("Domain")) or [0.0, 1.0]
        enc = numbers_of(d.get("Encode"))
        if not isinstance(fns, list) or not fns or len(bounds) != len(fns) - 1 or \
                not enc or len(enc) != 2 * len(fns):
            return None
        edges = [dom[0], *bounds, dom[1]]
        k = next((i for i in range(len(fns)) if t < edges[i + 1]), len(fns) - 1)
        a, b = edges[k], edges[k + 1]
        u = 0.0 if b == a else (t - a) / (b - a)
        return _evaluate(fns[k], enc[2 * k] + u * (enc[2 * k + 1] - enc[2 * k]), depth + 1)
    return None


def _rgb(comps: list[float], space: str) -> RGB | None:
    c = [min(1.0, max(0.0, v)) for v in comps]
    if space == "DeviceRGB" and len(c) == 3:
        return (c[0], c[1], c[2])
    if space == "DeviceGray" and len(c) == 1:
        return (c[0], c[0], c[0])
    if space == "DeviceCMYK" and len(c) == 4:
        k = c[3]
        return ((1 - c[0]) * (1 - k), (1 - c[1]) * (1 - k), (1 - c[2]) * (1 - k))
    return None


def axis_fraction(sh: Any, ctm: tuple[float, ...], box: tuple[float, float, float, float]) -> float | None:
    """Where along an axial shading's axis (0 at its start, 1 at its end)
    the middle of the stretch a page box shows lies: the box's corners
    projected on the axis (mapped to the page by ctm), clamped to 0 .. 1.
    None for any other shading."""
    sh = resolve1(sh)
    d = sh.attrs if isinstance(sh, PDFStream) else sh
    if not isinstance(d, dict) or resolve1(d.get("ShadingType")) != 2:
        return None
    c = numbers_of(d.get("Coords"))
    if not c or len(c) != 4:
        return None
    a, b, cc, dd, e, f = ctm
    p0 = (a * c[0] + cc * c[1] + e, b * c[0] + dd * c[1] + f)
    p1 = (a * c[2] + cc * c[3] + e, b * c[2] + dd * c[3] + f)
    vx, vy = p1[0] - p0[0], p1[1] - p0[1]
    n2 = vx * vx + vy * vy
    if n2 <= 0:
        return None
    ts = [((x - p0[0]) * vx + (y - p0[1]) * vy) / n2 for x in (box[0], box[2]) for y in (box[1], box[3])]
    lo, hi = max(0.0, min(ts)), min(1.0, max(ts))
    return 0.5 * (lo + hi) if hi >= lo else min(1.0, max(0.0, 0.5 * (min(ts) + max(ts))))


def axis_ends(sh: Any, ctm: tuple[float, ...], box: tuple[float, float, float, float],
              upright: bool) -> tuple[float, float] | None:
    """Where along an axial shading's axis (0 .. 1, clamped) the two ends
    of a page box lie: its bottom and top (upright) or its left and right
    sides, each end's middle projected on the axis (mapped by ctm).  None
    for any other shading."""
    sh = resolve1(sh)
    d = sh.attrs if isinstance(sh, PDFStream) else sh
    if not isinstance(d, dict) or resolve1(d.get("ShadingType")) != 2:
        return None
    c = numbers_of(d.get("Coords"))
    if not c or len(c) != 4:
        return None
    a, b, cc, dd, e, f = ctm
    p0 = (a * c[0] + cc * c[1] + e, b * c[0] + dd * c[1] + f)
    p1 = (a * c[2] + cc * c[3] + e, b * c[2] + dd * c[3] + f)
    vx, vy = p1[0] - p0[0], p1[1] - p0[1]
    n2 = vx * vx + vy * vy
    if n2 <= 0:
        return None
    mx, my = 0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3])
    ends = [(mx, box[1]), (mx, box[3])] if upright else [(box[0], my), (box[2], my)]
    t0, t1 = (min(1.0, max(0.0, ((x - p0[0]) * vx + (y - p0[1]) * vy) / n2)) for x, y in ends)
    return t0, t1


def shading_colour(sh: Any, t: float = 0.5) -> RGB | None:
    """The colour an axial or radial shading shows at fraction t of its
    domain (by default its middle; see the module's notes), or None."""
    sh = resolve1(sh)
    d = sh.attrs if isinstance(sh, PDFStream) else sh
    if not isinstance(d, dict) or resolve1(d.get("ShadingType")) not in (2, 3):
        return None
    cs = resolve1(d.get("ColorSpace"))
    tint = None
    if isinstance(cs, list) and len(cs) == 4 and getattr(resolve1(cs[0]), "name", None) == "Separation":
        # (one ink, its tint turned into the alternate space's colour by
        # the tint transform: experimental_psychology-book-450's grey
        # balls, shaded in /Black over DeviceCMYK)
        tint = cs[3]
        cs = resolve1(cs[2])
    space = getattr(cs, "name", cs if isinstance(cs, str) else None)
    if space not in ("DeviceRGB", "DeviceGray", "DeviceCMYK"):
        return None
    dom = numbers_of(d.get("Domain")) or [0.0, 1.0]
    at = dom[0] + t * (dom[1] - dom[0])
    fn = d.get("Function")
    if isinstance(resolve1(fn), list):
        # (one function per colour component)
        parts = [_evaluate(f, at) for f in resolve1(fn)]
        if any(p is None or len(p) != 1 for p in parts):
            return None
        comps = [p[0] for p in parts if p is not None]
    else:
        got = _evaluate(fn, at)
        if got is None:
            return None
        comps = got
    if tint is not None:
        if len(comps) != 1 or (alt := _evaluate(tint, comps[0])) is None:
            return None
        comps = alt
    return _rgb(comps, str(space))


def shading_bbox(sh: Any) -> tuple[float, float, float, float] | None:
    """A shading's BBox (in the space it is painted in), or None."""
    sh = resolve1(sh)
    d = sh.attrs if isinstance(sh, PDFStream) else sh
    b = numbers_of(d.get("BBox")) if isinstance(d, dict) else None
    return (min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])) if b and len(b) == 4 else None
