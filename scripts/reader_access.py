"""Reject known ineligible evidence. A reviewer must still verify public access."""

from pathlib import Path
from urllib.parse import unquote, urlsplit

NATIVE = {".prism", ".prismbackup", ".pzfx", ".pzf", ".pzt", ".pzm", ".pzc"}
EXCLUDED = {"internal", "private", "restricted", "confidential", "embargoed"}


def require_source(name, access=""):
    """Apply the same exclusions to scans, linked records and additional exhibits."""
    if str(access).strip().casefold() in EXCLUDED:
        raise ValueError(
            "Internal evidence excluded. Select reader-visible files only."
        )
    text = str(name).strip()
    if text.lower().startswith(("http://", "https://")):
        text = unquote(urlsplit(text).path)
    # A legacy locator may include the archive member after a double colon.
    path = text.split("::", 1)[0].rstrip("/ ")
    if Path(path).suffix.lower() in NATIVE:
        raise ValueError(
            "Reader access excludes Prism files. Select reader-visible files only."
        )


def require_reader(scan, issues=None):
    if scan.get("args", {}).get("internal"):
        raise ValueError(
            "Internal scan excluded. Recheck the reader-accessible files in a new run."
        )
    for name, meta in scan.get("inputs", {}).items():
        require_source(name, meta.get("access", "") if isinstance(meta, dict) else "")
    for issue in (issues or {}).get("issues", []):
        for source in issue.get("sources", {}).values():
            for key in ("local", "record"):
                require_source(source.get(key, ""), source.get("access", ""))
