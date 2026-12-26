"""Names from typing that newer Pythons have, for the records' annotations
(model/, normalise/outlined_text/records.py): Required, Self
Unpack (Python 3.11) and TypeIs (Python 3.13), from typing_extensions before
that; and assert_never (Python 3.11), which is called, so has a body here.

The annotations are strings (`from __future__ import annotations`), read
at run time only by typeguard (PDFPOINTS_TYPEGUARD), which brings
typing_extensions with it; without either (Python 3.9 to 3.10, no
typing_extensions) the names stand for nothing, as no one reads them.
(The import shim each of the two modules had, 2026-12-20.)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NoReturn

__all__ = ["Required", "Self", "TypeIs", "Unpack", "assert_never"]

if TYPE_CHECKING:
    from typing_extensions import Required, Self, TypeIs, Unpack
else:
    try:
        from typing import Required
    except ImportError:
        try:
            from typing_extensions import Required
        except ImportError:
            Required = None
    try:
        from typing import TypeIs
    except ImportError:
        try:
            from typing_extensions import TypeIs
        except ImportError:
            TypeIs = None
    try:
        from typing import Self
    except ImportError:
        try:
            from typing_extensions import Self
        except ImportError:
            Self = None
    try:
        from typing import Unpack
    except ImportError:
        try:
            from typing_extensions import Unpack
        except ImportError:
            # (subscripted in annotations only, which are strings)
            Unpack = None


def assert_never(value: NoReturn) -> NoReturn:
    """The end of a chain of tests that covers every kind: mypy reports the
    call when a kind is left (one added since), and reaching it is an error."""
    raise AssertionError(f"a kind not provided for: {value!r}")
