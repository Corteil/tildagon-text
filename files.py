"""Folders, and reading and writing text files without losing any."""
import os

PIECE = 4096   # bytes written at a time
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
    if hasattr(os, "ilistdir"):  # the badge: far quicker than asking about each one
        for entry in os.ilistdir(folder):
            (folders if entry[1] == 0x4000 else names).append(entry[0])
    else:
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
    spare, n = path + ".new", 2
    while exists(spare):  # someone's file, or all that is left after a power cut
        spare, n = "%s.new%d" % (path, n), n + 1
    size, eol, waiting = 0, eol.encode(), bytearray()
    try:
        with open(spare, "wb") as f:
            for i, line in enumerate(lines):
                if i:
                    waiting.extend(eol)
                waiting.extend(line.encode())
                if len(waiting) >= PIECE:
                    f.write(waiting)
                    size += len(waiting)
                    waiting = bytearray()
            f.write(waiting)
            size += len(waiting)
        if os.stat(spare)[6] != size:
            raise OSError("not all of it was written")
    except (OSError, MemoryError):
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
