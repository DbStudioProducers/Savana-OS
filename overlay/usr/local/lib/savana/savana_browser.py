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
        raw = str(uri or "")
        if not raw or raw != raw.strip() or any(ord(char) < 0x20 or ord(char) == 0x7f for char in raw):
            return "blocked"
        if "\\" in raw:
            return "blocked"
        parsed = urlsplit(raw)
        scheme = parsed.scheme.lower()
        if scheme in ("http", "https") and parsed.hostname:
            if parsed.username is not None or parsed.password is not None:
                return "blocked"
            if any(char.isspace() for char in parsed.hostname):
                return "blocked"
            port = parsed.port  # Access validates malformed and out-of-range ports.
            if port is not None and not 1 <= port <= 65535:
                return "blocked"
            return "web"
        if scheme in ("mailto", "tel") and parsed.path:
            return "external"
    except (TypeError, ValueError):
        pass
    return "blocked"
