"""Exercise POSIX launcher tests via the same Python entry points on Windows."""
from pathlib import Path
import runpy
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
ALIASES = {"check": "verify", "map-groups": "map_groups", "review-batch": "collection", "run": "audit"}
original_run = subprocess.run


def run(args, *pos, **kwargs):
    if isinstance(args, (tuple, list)) and args:
        wrapper = Path(args[0])
        if not wrapper.suffix and wrapper.parent.resolve() == SCRIPTS and wrapper.is_file():
            script = SCRIPTS / (ALIASES.get(wrapper.name, wrapper.name) + ".py")
            args = [sys.executable, "-X", "utf8", "-B", script, *args[1:]]
    return original_run(args, *pos, **kwargs)


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Run the tests directly on POSIX.")
    target = Path(sys.argv[1]).resolve()
    if target.parent != Path(__file__).resolve().parent or target.suffix != ".py":
        raise SystemExit("Expected a packaged regression test.")
    sys.argv = sys.argv[1:]
    subprocess.run = run
    try:
        runpy.run_path(str(target), run_name="__main__")
    finally:
        subprocess.run = original_run
