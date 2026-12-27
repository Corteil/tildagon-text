"""Folders, and reading and writing text files without losing any."""
import gc
import os

PIECE = 4096    # bytes written at a time
LEAST = 60000   # bytes of memory to leave when opening a file, for the editor to work in
ROOM = 200000   # with less than this left, say so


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


def sd_cards():
    """Where the SD cards are mounted, by any driver: /sdcard, /sdcard_1, /sdcard_6_2 ..."""
    try:
        import vfs
        return sorted(m[1] for m in vfs.mount() if m[1].startswith("/sdcard"))
    except (ImportError, OSError):
        return []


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


def free():
    """Bytes of memory left, with what the badge can still add; None on a computer."""
    if not hasattr(gc, "mem_free"):
        return None
    if gc.mem_free() < ROOM:
        gc.collect()
    return gc.mem_free()


def read(path):
    """The lines of a file, read a piece at a time so that it is only in the memory once.
    ValueError if it can't be edited safely, MemoryError if it doesn't fit."""
    lines, rest, n = [], b"", 0
    try:
        with open(path, "rb") as f:
            while True:
                piece = f.read(PIECE)
                if not piece:
                    break
                if b"\0" in piece:
                    raise ValueError("not a text file")
                parts = (rest + piece).split(b"\n")
                rest = parts.pop()
                for part in parts:
                    lines.append(part.decode())
                n += 1
                if n % 8 == 0:  # not for every piece: it takes a while
                    gc.collect()  # what is left of the pieces would break up the free memory
                    left = free()
                    if left is not None and left < LEAST:
                        raise MemoryError("file too big")
        lines.append(rest.decode())
    except UnicodeError:
        raise ValueError("not a text file")
    return lines


def check_room(count):
    """MemoryError unless a file of so many lines can be edited: its two lists of lines
    need space in one piece to grow into, beside where they are."""
    spare = [None] * (count * 2), [None] * (count * 2)
    del spare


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
