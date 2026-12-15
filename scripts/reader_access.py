"""Prevent private scans from entering reader deliverables. Access still needs source verification."""
from pathlib import Path
from urllib.parse import urlsplit

NATIVE = {".prism", ".prismbackup", ".pzfx", ".pzf", ".pzt", ".pzm", ".pzc"}


def require_reader(scan, issues=None):
    if scan.get("args", {}).get("internal"):
        raise ValueError("Internal scan excluded. Recheck the reader-accessible files in a new run.")
    files = list(scan.get("inputs", {}))
    for issue in (issues or {}).get("issues", []):
        for source in issue.get("sources", {}).values():
            if source.get("access") in ("private", "internal", "restricted"):
                raise ValueError("Internal evidence excluded from reader reports.")
            files.extend([source.get("local", ""), source.get("record", "")])
    for name in files:
        path = str(name).split("::", 1)[0]
        if path.startswith(("http://", "https://")):
            path = urlsplit(path).path
        if Path(path).suffix.lower() in NATIVE:
            raise ValueError("Prism evidence excluded from reader reports.")
