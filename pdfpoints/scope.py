"""Caches that live as long as a page or a document, in one place.

A module-level dict that remembers answers keyed by object id outlives the
objects whose ids it holds: a freed id may come back as another object's,
and every page's entries stay to the end of the file.  Such a cache is made
as a `PageCache` instead, which registers itself when made;
`forget_page()` (pipeline.extract, as each page ends, and
`forget_document()` as a document is opened) empties every one.  No module
needs a forget function of its own, and a new cache cannot be left out of
the clearing.  (A cache kept for a whole document, DocumentCache, had no
user and went, 2026-12-20.)

Interning tables keyed by value (shared style tuples, symbol names, literal
names) are not caches of objects and stay ordinary dicts.
"""

from __future__ import annotations

import functools
from typing import Callable, TypeVar

_K = TypeVar("_K")
_V = TypeVar("_V")
_A = TypeVar("_A")
_R = TypeVar("_R")

_PAGE: list[Callable[[], None]] = []      # how to empty each page cache


class PageCache(dict[_K, _V]):
    """A dict emptied as each page ends (forget_page)."""

    def __init__(self) -> None:
        super().__init__()
        _PAGE.append(self.clear)


def once_a_page(fn: Callable[[_A], _R]) -> Callable[[_A], _R]:
    """fn, its answer for each object kept while the page lasts: a list of
    paths looked through once for all the graphs of the page, an axis's
    mapping once for all its points.  Kept by the object's id with the
    object itself, so that the id is not given to another, and with its
    length, so that a list grown since is looked through again (one changed
    in place, its length the same, is not seen).  The answer is shared: not
    to be changed."""
    kept: PageCache[int, tuple[_A, int, _R]] = PageCache()

    @functools.wraps(fn)
    def once(a: _A) -> _R:
        n = len(a) if isinstance(a, (list, tuple, dict)) else 0
        got = kept.get(id(a))
        if got is not None and got[0] is a and got[1] == n:
            return got[2]
        r = fn(a)
        kept[id(a)] = (a, n, r)
        return r
    _KEPT[once] = kept.clear
    return once


_KEPT: dict[Callable[..., object], Callable[[], None]] = {}      # how to empty the cache of each once_a_page


def let_go(fn: Callable[..., object]) -> None:
    """Empty the cache of one once_a_page function before the page ends: what
    the steps to come do not ask for."""
    _KEPT[fn]()


def on_page_end(fn: Callable[[], None]) -> Callable[[], None]:
    """Register another clearing step run as each page ends (state that is
    not a dict: interpreter.close_scratch closes a scratch document).
    Returns `fn`, so that it can be used as a decorator."""
    _PAGE.append(fn)
    return fn


def forget_page() -> None:
    """Empty every page cache (pipeline.extract, as each page ends)."""
    for clear in _PAGE:
        clear()


def forget_document() -> None:
    """Empty every page cache as a document is opened (nothing of an
    earlier document stays, even after a page that stopped part way)."""
    forget_page()
