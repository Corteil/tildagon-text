"""What Tab can put after the letters before the cursor. No badge imports."""
import builtins
import sys

from .highlight import KEYWORDS, _word

# Built in to MicroPython, so sys.modules doesn't list them. Importing them does nothing else.
MODULES = ("binascii", "collections", "errno", "gc", "io", "json", "machine", "math", "os", "random",
           "re", "struct", "sys", "time")


def split(before):
    """("mach", None) for "x = mach"; ("sl", ["time"]) for "time.sl"; ("a", [""]) for "f().a",
    whose owner isn't a name."""
    i = len(before)
    while i and _word(before[i - 1]):
        i -= 1
    part, owner = before[i:], None
    if i and before[i - 1] == ".":
        end = i = i - 1
        while i and (_word(before[i - 1]) or before[i - 1] == "."):
            i -= 1
        owner = before[i:end].split(".")
        if owner[0][:1].isdigit():  # a number
            return "", None
        if i and before[i - 1] in ")]}\"'" or "" in owner:
            owner = [""]
    elif part[:1].isdigit():
        part = ""
    return part, owner


def _module(name):
    found = sys.modules.get(name)
    if found is None and name in MODULES:
        try:
            found = __import__(name)
        except ImportError:
            pass
    return getattr(found, "_real", found)  # see runner.Wrapped


def _names(thing):
    """dir(), without running an object's properties, as MicroPython's does."""
    if isinstance(thing, (type, type(sys))):
        return dir(thing)
    own = getattr(thing, "__dict__", None)
    return dir(type(thing)) + (list(own) if own else [])


def _find(owner, space):
    """The thing called owner[0].owner[1]..., or None."""
    if owner[0] in space:
        thing = space[owner[0]]
        if type(thing).__name__ == "Wrapped":
            thing = thing._real
    else:
        thing = _module(owner[0])
        if thing is None:
            thing = getattr(builtins, owner[0], None)
    for name in owner[1:]:
        if thing is None:
            break
        thing = getattr(thing, name, None)
    return thing


def _in_text(found, lines, lead, part, row, start):
    """Add the words that come after `lead` and start with part, except the one at (row, start)."""
    key = lead + part
    for i, line in enumerate(lines):
        at = line.find(key)
        while at >= 0:
            begin = end = at + len(lead)
            while end < len(line) and _word(line[end]):
                end += 1
            whole = not at or not _word(line[at]) or not _word(line[at - 1])
            if whole and end > begin and not line[begin].isdigit() and (i, begin) != (row, start):
                found.add(line[begin:end])
            at = line.find(key, max(end, at + 1))


def _modules(owner, part):
    start = ".".join((owner or []) + [part])
    skip = len(start) - len(part)
    return [name[skip:].split(".")[0] for name in list(sys.modules) + list(MODULES) if name.startswith(start)]


def complete(lines, row, col, space):
    """(the letters typed, the names they could become) at (row, col), or None if there is
    nothing to go on there. space: a program's variables."""
    before = lines[row][:col]
    part, owner = split(before)
    if not part and owner is None:
        return None
    found = set()
    words = before.split()
    try:
        if words[0] in ("import", "from") and len(words) > 1 and "import" not in words[1:]:
            found.update(_modules(owner, part))
        elif words[0] == "from" and "import" in words[2:]:
            module = _module(words[1])
            if module is not None:
                found.update(_names(module))
        elif owner is None:
            found.update(KEYWORDS)
            found.update(dir(builtins))
            found.update(space)
            _in_text(found, lines, "", part, row, col - len(part))
        else:
            thing = _find(owner, space) if owner[0] else None
            if thing is not None:
                found.update(_names(thing))
            else:
                last = owner[-1]
                _in_text(found, lines, last + ".", part, row, col - len(part))
                if last == "self":
                    _in_text(found, lines, "def ", part, row, col - len(part))
                if not found:
                    _in_text(found, lines, ".", part, row, col - len(part))
    except Exception as e:  # an object can do anything when it is looked at
        print("tildatext: Tab:", repr(e))
    found.discard(part)
    return part, sorted(name for name in found if name.startswith(part)
                        and (name[0] != "_" or part[:1] == "_"))


def common(names):
    """The start they all share."""
    first, last = min(names), max(names)
    n = 0
    while n < len(first) and n < len(last) and first[n] == last[n]:
        n += 1
    return first[:n]
