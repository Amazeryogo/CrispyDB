import json
import os
import shutil


class CorruptDataError(Exception):
    """A data file exists but does not contain valid JSON."""


def read_json(path):
    with open(path, "r") as f:
        try:
            return json.load(f)
        except ValueError as e:
            raise CorruptDataError(
                f"{path} is not valid JSON ({e}). The file was left untouched: "
                "repair it, restore it from a backup, or delete it to start empty."
            ) from e


def write_json(path, data):
    """Swap in a fully written file, so a crash leaves the old or the new data, never half of it."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            if os.path.exists(path):
                shutil.copymode(path, tmp)
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
