"""Share automatic clip approvals between the reviewer and uploader."""

import json
import tempfile
from pathlib import Path


SELECTION_NAME = "CLIP_SELECTION.json"


def file_revision(stat):
    return {"size": stat.st_size, "modified_ns": stat.st_mtime_ns}


def write_selection(folder, ready, *, reviewing=False, skipped=()):
    folder = Path(folder)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump({"reviewing": reviewing, "ready": ready, "skipped": list(skipped)},
                      stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(folder / SELECTION_NAME)
    finally:
        temporary.unlink(missing_ok=True)
