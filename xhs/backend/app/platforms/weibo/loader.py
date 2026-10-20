from __future__ import annotations


class WeiboVendorImportError(RuntimeError):
    """Raised when the vendored WeiboApis package cannot be imported."""


def load_apis():
    """Import and return (WeiboApis, WeiboCreaterApis).

    Raises WeiboVendorImportError when a dependency is missing.
    """
    try:
        from backend.vendor.weibo_apis import WeiboApis, WeiboCreaterApis
    except ImportError as exc:
        raise WeiboVendorImportError(
            f"failed to import vendored weibo_apis package (missing dependency?): {exc}"
        ) from exc
    return WeiboApis, WeiboCreaterApis
