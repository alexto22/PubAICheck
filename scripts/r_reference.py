"""Stream fixed statistical reference draws without a POSIX device on Windows."""
import contextlib
from pathlib import Path
import shutil
import subprocess
import tempfile


@contextlib.contextmanager
def blocks(helper, count, width, batch, workdir, *, portable):
    """Yield batches of little-endian doubles from consecutive R initializers.

    Reference scripts receive numeric limits only, plus an isolated output path
    on systems without /dev/stdout. A batch never contains study measurements.
    """
    command = ["Rscript", "--vanilla", str(helper)]
    if portable:
        # Bound temporary space to at most 128 MiB. The last batch may be short.
        group = max(batch, (128 * 1024**2 // (batch * width * 8)) * batch)
        if shutil.disk_usage(workdir).free < min(group, count)*width*8:
            raise OSError("Insufficient temporary space for R reference stream")

        def chunks():
            with tempfile.TemporaryDirectory(dir=workdir) as name:
                for offset in range(0, count, group):
                    n = min(count-offset, group)
                    path = Path(name) / "stream.bin"
                    try:
                        job = subprocess.run(command + [str(n), str(path), str(offset)],
                                             capture_output=True, timeout=300)
                    except subprocess.TimeoutExpired as exc:
                        raise OSError("R reference batch timed out") from exc
                    if job.returncode or not path.is_file() or path.stat().st_size != n*width*8:
                        raise OSError("R reference batch incomplete")
                    with path.open("rb") as f:
                        for i in range(0, n, batch):
                            length = min(batch, n-i)
                            data = f.read(length*width*8)
                            if len(data) != length*width*8:
                                raise OSError("Short R reference batch")
                            yield offset+i, length, data
                    path.unlink()

        with contextlib.closing(chunks()) as stream:
            yield stream
    else:
        proc = subprocess.Popen(command + [str(count)], stdout=subprocess.PIPE)
        try:
            def chunks():
                for i in range(0, count, batch):
                    n = min(batch, count-i)
                    data = proc.stdout.read(n*width*8)
                    if len(data) != n*width*8:
                        raise OSError("R reference stream incomplete")
                    yield i, n, data
            yield chunks()
            try:
                if proc.wait(timeout=300):
                    raise OSError("R reference process failed")
            except subprocess.TimeoutExpired as exc:
                raise OSError("R reference process timed out") from exc
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
