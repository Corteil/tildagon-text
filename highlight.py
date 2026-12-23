"""Split a line of Python into coloured pieces."""

PLAIN, KEYWORD, STRING, COMMENT, NUMBER = range(5)

KEYWORDS = frozenset(
    "False None True and as assert async await break class continue def del elif else "
    "except finally for from global if import in is lambda nonlocal not or pass raise "
    "return try while with yield".split())


def _word(c):
    return c.isalpha() or c.isdigit() or c == "_" or ord(c) > 127


def highlight(line, quote=None):
    """Returns (pieces, quote). pieces is [(column, text, kind)] without spaces;
    quote is the triple quote still open at the end of the line, to pass to the next."""
    pieces = []

    def add(start, end, kind):
        text = line[start:end]
        lead = len(text) - len(text.lstrip())
        text = text.strip()
        if not text:
            return
        start += lead
        if pieces:
            col, last, last_kind = pieces[-1]
            if last_kind == kind:  # one draw call for neighbours of the same colour
                pieces[-1] = (col, line[col:start + len(text)], kind)
                return
        pieces.append((start, text, kind))

    i, n = 0, len(line)
    if quote:
        end = line.find(quote)
        i = n if end < 0 else end + 3
        add(0, i, STRING)
        if end < 0:
            return pieces, quote
    while i < n:
        c = line[i]
        start = i
        if c == "#":
            add(i, n, COMMENT)
            break
        if c in "\"'":
            triple = line[i:i + 3]
            if triple in ('"""', "'''"):
                end = line.find(triple, i + 3)
                if end < 0:
                    add(i, n, STRING)
                    return pieces, triple
                i = end + 3
            else:
                i += 1
                while i < n and line[i] != c:
                    i += 2 if line[i] == "\\" else 1
                i = min(i + 1, n)
            add(start, i, STRING)
        elif c.isdigit():
            while i < n and (_word(line[i]) or line[i] == "."):
                i += 1
            add(start, i, NUMBER)
        elif _word(c):
            while i < n and _word(line[i]):
                i += 1
            add(start, i, KEYWORD if line[start:i] in KEYWORDS else PLAIN)
        else:
            i += 1
            add(start, i, PLAIN)
    return pieces, None
