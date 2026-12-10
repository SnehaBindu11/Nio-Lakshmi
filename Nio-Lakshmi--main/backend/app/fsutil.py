"""Small filesystem helpers shared by the snapshot and the BM25 index."""
import os
import tempfile
from pathlib import Path


def atomic_write_text(path: Path, text: str) -> None:
    """Write `text` to `path` atomically: temp file in the same directory, fsync, then os.replace.

    On any failure the previous file is left untouched and the temp file is removed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        # Clean up the temp file, then re-raise: the original error must not be hidden.
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
