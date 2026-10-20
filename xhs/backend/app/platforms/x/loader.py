from __future__ import annotations

import sys
from pathlib import Path

_VENDOR_DIR = Path(__file__).resolve().parents[3] / "vendor" / "xapis"
_TOP_LEVEL_PACKAGES = ("x_apis", "x_builder", "x_utils", "x_static")


class XVendorImportError(RuntimeError):
    """Raised when the vendored XApis package cannot be imported."""


def _ensure_vendor_path() -> Path:
    if not _VENDOR_DIR.is_dir():
        raise XVendorImportError(f"vendored xapis directory missing: {_VENDOR_DIR}")
    vendor_str = str(_VENDOR_DIR)
    if vendor_str not in sys.path:
        sys.path.insert(0, vendor_str)
    return _VENDOR_DIR


def _check_conflicts() -> None:
    for name in _TOP_LEVEL_PACKAGES:
        if name in sys.modules:
            module = sys.modules[name]
            origin = getattr(module, "__file__", None) or getattr(module, "__path__", None)
            origin_text = str(origin)
            if _VENDOR_DIR.as_posix() not in origin_text:
                raise XVendorImportError(
                    f"top-level package '{name}' already imported from outside vendor: {origin_text}"
                )


def load_apis():
    """Return (XAPI, XAuth, handle_work_info, extract_tweet_entries, extract_cursor)."""
    _ensure_vendor_path()
    _check_conflicts()
    try:
        from x_apis.x_api import XAPI
        from x_builder.auth import XAuth
        from x_utils.data_util import handle_work_info
        from x_utils.x_util import extract_cursor, extract_tweet_entries
    except ImportError as exc:
        raise XVendorImportError(
            f"failed to import vendored xapis package (missing dependency?): {exc}"
        ) from exc
    return XAPI, XAuth, handle_work_info, extract_tweet_entries, extract_cursor
