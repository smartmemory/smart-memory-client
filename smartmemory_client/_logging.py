"""Safe URL diagnostics that never alter transport configuration."""

from urllib.parse import urlsplit, urlunsplit


def url_for_log(url: str) -> str:
    """Remove URL userinfo, query and fragment, failing closed on invalid URLs."""
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            return "[invalid URL]"
        return urlunsplit(
            (parts.scheme, parts.netloc.rsplit("@", 1)[-1], parts.path, "", "")
        )
    except ValueError:
        return "[invalid URL]"
