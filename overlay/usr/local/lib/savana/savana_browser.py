#!/usr/bin/env python3
"""Small, testable security helpers for Savana's WebKit browser."""
import os
import re
from urllib.parse import urlsplit


def safe_download_path(directory, suggested_name):
    """Return a unique path inside directory; never trust a server-provided filename."""
    raw = str(suggested_name or "download").replace("\\", "/")
    name = re.sub(r"[\x00-\x1f\x7f/]+", "_", raw).strip(" .")
    name = name[:240] or "download"
    stem, suffix = os.path.splitext(name)
    candidate = name
    index = 2
    while os.path.lexists(os.path.join(directory, candidate)):
        candidate = "%s (%d)%s" % (stem or "download", index, suffix)
        index += 1
    return os.path.join(directory, candidate)


def navigation_action(uri):
    """Classify a navigation URI as web, external-handler, or blocked."""
    try:
        parsed = urlsplit(str(uri or ""))
        scheme = parsed.scheme.lower()
        if scheme in ("http", "https") and parsed.hostname:
            return "web"
        if scheme in ("mailto", "tel"):
            return "external"
    except (TypeError, ValueError):
        pass
    return "blocked"
