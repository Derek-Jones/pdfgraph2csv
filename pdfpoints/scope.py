"""Caches that live as long as a page or a document, in one place.

A module-level dict that remembers answers keyed by object id outlives the
objects whose ids it holds: a freed id may come back as another object's,
and every page's entries stay to the end of the file.  Such a cache is made
as a `PageCache` or a `DocumentCache` instead.  Each one registers itself
when made; `forget_page()` (pipeline.extract, as each page ends) empties
every page cache, and `forget_document()` (as a document is opened) every
cache of both kinds.  No module needs a forget function of its own, and a
new cache cannot be left out of the clearing.

Interning tables keyed by value (shared style tuples, symbol names, literal
names) are not caches of objects and stay ordinary dicts.
"""

from __future__ import annotations

from typing import Callable, TypeVar

_K = TypeVar("_K")
_V = TypeVar("_V")

_PAGE: list[Callable[[], None]] = []      # how to empty each page cache
_DOCUMENT: list[Callable[[], None]] = []  # and each document cache


class PageCache(dict[_K, _V]):
    """A dict emptied as each page ends (forget_page)."""

    def __init__(self) -> None:
        super().__init__()
        _PAGE.append(self.clear)


class DocumentCache(dict[_K, _V]):
    """A dict emptied as each document is opened (forget_document)."""

    def __init__(self) -> None:
        super().__init__()
        _DOCUMENT.append(self.clear)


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
    """Empty every page and document cache (as a document is opened)."""
    forget_page()
    for clear in _DOCUMENT:
        clear()
