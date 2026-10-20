from __future__ import annotations

import sys
from pathlib import Path

_VENDOR_DIR = Path(__file__).resolve().parents[3] / "vendor" / "douyin_spider"
_TOP_LEVEL_PACKAGES = ("dy_apis", "builder", "utils", "static")

_loaded = False


class DouyinVendorImportError(RuntimeError):
    """Raised when the vendored DouYin_Spider packages cannot be imported."""


def _ensure_vendor_path() -> Path:
    global _loaded
    if not _VENDOR_DIR.is_dir():
        raise DouyinVendorImportError(
            f"vendored douyin_spider directory missing: {_VENDOR_DIR}"
        )
    vendor_str = str(_VENDOR_DIR)
    if vendor_str not in sys.path:
        # Insert at position 0 so the vendored top-level packages (dy_apis,
        # builder, utils, static) resolve to the vendor copy.
        sys.path.insert(0, vendor_str)
    _loaded = True
    return _VENDOR_DIR


def _check_conflicts() -> None:
    """Fail loudly if a foreign module already claims a vendored top-level name."""
    for name in _TOP_LEVEL_PACKAGES:
        if name in sys.modules:
            module = sys.modules[name]
            origin = getattr(module, "__file__", None) or getattr(module, "__path__", None)
            origin_text = str(origin)
            if _VENDOR_DIR.as_posix() not in origin_text:
                raise DouyinVendorImportError(
                    f"top-level package '{name}' already imported from outside vendor: {origin_text}"
                )


def load_apis():
    """Import and return (DouyinAPI, DYLoginApi, DouyinAuth).

    Raises DouyinVendorImportError when a dependency is missing or a top-level
    name conflicts with an already-imported module.
    """
    _ensure_vendor_path()
    _check_conflicts()
    try:
        from dy_apis.douyin_api import DouyinAPI
        from dy_apis.login_api import DYLoginApi
        from builder.auth import DouyinAuth
    except ImportError as exc:
        raise DouyinVendorImportError(
            "failed to import vendored douyin_spider packages "
            f"(missing dependency?): {exc}"
        ) from exc
    return DouyinAPI, DYLoginApi, DouyinAuth
