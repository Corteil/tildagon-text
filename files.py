"""Folders, and reading and writing text files without losing any."""
import os

MOST = 100000  # bytes; bigger files are refused rather than filling the memory


def exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def is_dir(path):
    try:
        return bool(os.stat(path)[0] & 0x4000)
    except OSError:
        return False


def join(folder, name):
    return folder.rstrip("/") + "/" + name


def parent(path):
    return path.rstrip("/").rsplit("/", 1)[0] or "/"


def listing(folder):
    """(folders, files) in a folder, by name."""
    folders, names = [], []
    for name in os.listdir(folder):
        (folders if is_dir(join(folder, name)) else names).append(name)
    return sorted(folders), sorted(names)


def read(path):
    """The text of a file. ValueError if it can't be edited safely."""
    if os.stat(path)[6] > MOST:
        raise ValueError("file too big")
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data:
        raise ValueError("not a text file")
    try:
        return data.decode()
    except UnicodeError:
        raise ValueError("not a text file")


def write(path, lines, eol="\n"):
    """Write beside the old file first and only then replace it, so that a full or
    removed card can't lose what was there."""
    spare = path + ".new"
    size, eol = 0, eol.encode()
    try:
        with open(spare, "wb") as f:
            for i, line in enumerate(lines):
                data = (eol if i else b"") + line.encode()
                f.write(data)
                size += len(data)
        if os.stat(spare)[6] != size:
            raise OSError("not all of it was written")
    except OSError:
        try:
            os.remove(spare)
        except OSError:
            pass
        raise
    try:
        os.rename(spare, path)
    except OSError:  # SD cards don't rename over a file
        if not exists(path):
            raise
        os.remove(path)
        os.rename(spare, path)
    if hasattr(os, "sync"):
        os.sync()
