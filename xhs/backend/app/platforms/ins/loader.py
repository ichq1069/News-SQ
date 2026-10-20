from __future__ import annotations


class InsVendorImportError(RuntimeError):
    """Raised when the vendored InstagramApis package cannot be imported."""


def load_apis():
    """Import and return the vendored INS_Apis class."""
    try:
        from backend.vendor.ins_apis import INS_Apis
    except ImportError as exc:
        raise InsVendorImportError(
            f"failed to import vendored ins_apis package (missing dependency?): {exc}"
        ) from exc
    return INS_Apis
