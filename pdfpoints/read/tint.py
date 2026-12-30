"""Tint transforms of Separation colour spaces: a PDF function from the
tint (0 to 1) to the colour in the alternate space.

Two kinds are read: exponential functions (type 2: C0 + t^N (C1 - C0))
and the PostScript calculator (type 4) for the stack operators such
transforms use ({0 0 0 4 -1 roll}: tint t as CMYK black,
BehavioralNetworkScience-303's R dots).  Sampled functions (type 0) and
anything else give None: the colour is read from the colorant's name when
that is Black or All (grey), else stays unknown.
"""

from __future__ import annotations

import math
import re
from typing import Any, Callable, Optional

from pdfminer.pdftypes import PDFStream, resolve1

_PS_MAX_OPS = 200       # a calculator program of at most 200 tokens
_PS_TOKEN_RE = re.compile(r"[{}]|[^\s{}]+")

TintFunction = Callable[[float], Optional[list[float]]]


def numbers_of(v: Any) -> list[float] | None:
    """A PDF array of numbers as floats, or None (not an array, or holding
    other things)."""
    v = resolve1(v)
    if not isinstance(v, list):
        return None
    out = [resolve1(x) for x in v]
    return [float(x) for x in out] if all(isinstance(x, (int, float)) for x in out) else None


def _exponential(d: dict[str, Any]) -> TintFunction | None:
    """A type 2 function: C0 + t^N (C1 - C0)."""
    c0 = numbers_of(d.get("C0")) or [0.0]
    c1 = numbers_of(d.get("C1")) or [1.0]
    n = resolve1(d.get("N"))
    if not isinstance(n, (int, float)) or len(c0) != len(c1):
        return None

    def f(t: float) -> list[float] | None:
        try:
            p = math.pow(max(t, 0.0), float(n))
        except (ValueError, OverflowError):
            return None
        return [a + p * (b - a) for a, b in zip(c0, c1)]
    return f


def _calculator(code: bytes) -> TintFunction | None:
    """A type 4 function of stack operators and arithmetic only (no
    branches): run on the tint as its one input."""
    toks = _PS_TOKEN_RE.findall(code.decode("latin-1", "replace"))
    if not toks or toks[0] != "{" or toks[-1] != "}" or "{" in toks[1:-1] or "}" in toks[1:-1] or \
            len(toks) > _PS_MAX_OPS:
        return None
    prog = toks[1:-1]

    def f(t: float) -> list[float] | None:
        st: list[float] = [t]
        try:
            for tok in prog:
                if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", tok):
                    st.append(float(tok))
                elif tok == "pop":
                    st.pop()
                elif tok == "dup":
                    st.append(st[-1])
                elif tok == "exch":
                    st[-1], st[-2] = st[-2], st[-1]
                elif tok == "index":
                    st.append(st[-1 - int(st.pop())])
                elif tok == "copy":
                    n = int(st.pop())
                    st.extend(st[len(st) - n:] if n else [])
                elif tok == "roll":
                    j, n = int(st.pop()), int(st.pop())
                    if n:
                        top = st[len(st) - n:]
                        j %= n
                        st[len(st) - n:] = top[-j:] + top[:-j] if j else top
                elif tok in ("add", "sub", "mul", "div", "min", "max"):
                    b, a = st.pop(), st.pop()
                    st.append({"add": a + b, "sub": a - b, "mul": a * b, "div": a / b if b else 0.0,
                               "min": min(a, b), "max": max(a, b)}[tok])
                elif tok == "neg":
                    st.append(-st.pop())
                elif tok == "abs":
                    st.append(abs(st.pop()))
                else:
                    return None
        except (IndexError, ValueError, ZeroDivisionError):
            return None
        return st
    return f


def tint_function(fn: Any) -> TintFunction | None:
    """The tint transform `fn` (a function dictionary or stream) as a
    callable, or None when it is of a kind not read here."""
    fn = resolve1(fn)
    d = fn.attrs if isinstance(fn, PDFStream) else fn
    if not isinstance(d, dict):
        return None
    kind = resolve1(d.get("FunctionType"))
    if kind == 2:
        return _exponential(d)
    if kind == 4 and isinstance(fn, PDFStream):
        try:
            return _calculator(fn.get_data())
        except Exception:  # noqa: BLE001 - malformed PDF data can raise anything
            return None
    return None
