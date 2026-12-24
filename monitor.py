"""TildaText's screen on a monitor: 80 x 30 characters through the HDMI hexpansion.

Rows are described by tuples; only rows that changed are built, and only the characters
in them that changed are sent.
"""
import time

from .editor import cut
from .textmode import COLS, FULL, MONO, ROWS, TextMode

INK, BAR, DIM, PICKED = 0x0F, 0x1F, 0x08, 0x70
KINDS = (0x0F, 0x06, 0x0A, 0x08, 0x0B)  # plain, keyword, string, comment, number
POINTER, ON_PICKED = 0x70, 0x0F         # the mouse pointer: a block, dark on a picked line
SELECTED = 0x1F
CELL_W, CELL_H = 8, 16                  # pixels
TEXT_ROWS = ROWS - 2                    # between the bars at the top and bottom


try:
    from micropython import viper
except ImportError:  # on a computer, for the tests
    def viper(f):
        return f
    ptr8 = memoryview


@viper
def _put(cells, at: int, text, n: int, colour: int):
    to, chars = ptr8(cells), ptr8(text)
    i = 0
    while i < n:
        c = chars[i]
        if c == 9:
            c = 62  # a tab shows as >
        elif c < 32 or c > 126:
            c = 63  # not in the font: ?
        to[at] = c
        to[at + 1] = colour
        at += 2
        i += 1


def _fill(cells, at, text, colour):
    text = text[:COLS - at // 2]
    data = text.encode()
    if len(data) != len(text):  # letters that take more than one byte
        data = bytes([min(ord(c), 127) for c in text])
    _put(cells, at, data, len(data), colour)


def bar(text, colour=BAR):
    return ("bar", text, colour)


def build(row):
    """The 160 bytes for ("bar", text, colour), ("text", number, pieces, gutter[, selected]), or either
    of them in ("box", row, column, text, colour)."""
    kind = row[0]
    if kind == "bar":
        cells = bytearray(bytes((32, row[2])) * COLS)
        _fill(cells, 0, row[1], row[2])
    elif kind == "text":
        cells = bytearray(bytes((32, INK)) * COLS)
        _, number, pieces, gutter = row[:4]
        _fill(cells, 0, number, DIM)
        for col, text, colour in pieces:
            _fill(cells, (gutter + col) * 2, text, KINDS[colour])
        if len(row) > 4:  # (from, to): the columns selected
            for i in range((gutter + row[4][0]) * 2 + 1, (gutter + row[4][1]) * 2, 2):
                cells[i] = SELECTED
    else:
        cells = build(row[1])
        _fill(cells, row[2] * 2, row[3], row[4])
    return cells


def _same(a, b):
    """Is it the same text, whatever its line number?"""
    return a is not None and b is not None and a[0] == b[0] == "text" and a[2] == b[2] and a[4:] == b[4:]


class Monitor:
    def __init__(self, style=FULL):
        self.screen = TextMode()
        self.screen.clear(INK)
        self.screen.style(style, False, MONO)
        self.have = [bytearray(bytes((32, INK)) * COLS) for _ in range(ROWS)]
        self.drawn = [None] * ROWS
        self.want = [None] * ROWS
        self.at = None
        self.moved = True
        self.pointer = None  # (row, column) to show the mouse pointer at
        self.pointed = None  # where it is on the screen: over the text, and not in `have`
        self.box = None      # the menu shown: (row, column, width, lines), from its first line

    def _point(self):
        """Put the pointer where it should be: two characters to send, whatever the text."""
        if self.pointer == self.pointed:
            return
        self._lift()
        if self.pointer:
            row, col = self.pointer
            char, colour = self.have[row][col * 2:col * 2 + 2]
            self.screen.cells(col, row, bytes((char, ON_PICKED if colour >> 4 == POINTER >> 4 else POINTER)))
            self.pointed = self.pointer

    def _lift(self):
        """Take the pointer off the screen: show what is under it."""
        if self.pointed:
            row, col = self.pointed
            self.screen.cells(col, row, self.have[row][col * 2:col * 2 + 2])
            self.pointed = None

    def style(self, style):
        self.screen.style(style, False, MONO)

    def show(self, rows, cursor):
        """rows: 30 row tuples. cursor: (row, column) or None."""
        self._scroll(rows)
        self.want = rows
        if cursor != self.at:
            self.at, self.moved = cursor, True

    def _scroll(self, rows):
        """If most of what changed only moved a line up or down, move it on the screen."""
        old = self.drawn
        changed = [i for i in range(1, ROWS - 1) if old[i] != rows[i] and not _same(old[i], rows[i])]
        if len(changed) < 4:
            return
        first, last = changed[0], changed[-1]
        best = None
        for top in (first, first + 1):
            for by in (1, -1):
                hits = sum(1 for i in range(top, last + 1)
                           if top <= i + by <= last and _same(old[i + by], rows[i]))
                if hits * 2 > last - top and (best is None or hits > best[0]):
                    best = (hits, top, by)
        if best is None:
            return
        _, top, by = best
        self._lift()  # or it would move with the text
        self.screen.scroll(by, top, last, INK)
        blank = bytearray(bytes((32, INK)) * COLS)
        for rows_ in (self.have, self.drawn):
            new = blank if rows_ is self.have else None
            if by > 0:
                rows_[top:last + 1] = rows_[top + 1:last + 1] + [new]
            else:
                rows_[top:last + 1] = [new] + rows_[top:last]

    def pump(self, ms=30):
        """Send changes for up to about ms, the cursor's row first. True if more is left."""
        start = time.ticks_ms()
        self._point()
        order = range(ROWS)
        if self.at:
            order = [self.at[0]] + [i for i in order if i != self.at[0]]
        for i in order:
            want = self.want[i]
            if want is None or want == self.drawn[i]:
                continue
            if time.ticks_diff(time.ticks_ms(), start) >= ms:
                return True
            new, old = build(want), self.have[i]
            if new != old:
                a, b = 0, COLS * 2
                while new[a] == old[a] and new[a + 1] == old[a + 1]:
                    a += 2
                while new[b - 2] == old[b - 2] and new[b - 1] == old[b - 1]:
                    b -= 2
                self.screen.cells(a // 2, i, new[a:b])
                if self.pointed and self.pointed[0] == i and a <= self.pointed[1] * 2 < b:
                    self.pointed = None  # written over
                self.have[i] = new
            self.drawn[i] = want
        self._point()
        if self.moved:
            row, col = self.at or (0, 0)
            self.screen.cursor(col, row, self.at is not None)
            self.moved = False
        return False

    def close(self):
        self.screen.close()


def _selected(selection, line, start, end, length, cols):
    """The columns selected in a row that shows start to end of a line, or None. The end of
    a line counts as a character, so an empty line shows that it is selected."""
    (first, a), (last, b) = selection
    if not first <= line <= last:
        return None
    a = max(a if line == first else 0, start)
    b = min(b if line == last else length + 1, end if end < length else start + cols)
    return (a - start, b - start) if a < b else None


def layout(buffer, view, gutter, title, status, panel=None):
    """The 30 rows for the editor, the cursor, and where the panel's lines are: (row, column,
    width, how many). panel: (title, lines, picked, cursor)."""
    shown, cursor = view.shown()
    selection = buffer.selection()
    rows = [bar(title)]
    for n in range(TEXT_ROWS):
        if n >= len(shown):
            rows.append(("text", "", (), gutter))
            continue
        line, start, end = shown[n]
        number = ""
        if gutter and (not buffer.wrap or start == 0):
            number = str(line + 1)
            number = " " * (gutter - 1 - len(number)) + number
        text, quote = buffer.lines[line], buffer.quote_at(line)
        key = (text, quote, start, end)
        pieces = buffer.cuts.get(key)
        if pieces is None:
            if len(buffer.cuts) >= 80:
                buffer.cuts.clear()
            pieces = buffer.cuts[key] = tuple(cut(buffer.pieces(text, quote), start, end))
        part = selection and _selected(selection, line, start, end, len(text), view.cols)
        rows.append(("text", number, pieces, gutter, part) if part else ("text", number, pieces, gutter))
    rows.append(bar(status))
    cursor = (cursor[0] + 1, cursor[1] + gutter) if cursor else None
    box = None
    if panel:
        head, lines, picked, typed = panel
        wide = min(COLS - 4, max([len(head)] + [len(line) for line in lines]) + 4)
        wide = max(wide, 30)
        left, top = (COLS - wide) // 2, max(2, (ROWS - len(lines) - 2) // 2)
        cursor = None
        box = (top + 2, left, wide, len(lines))
        for n, text in enumerate([head, ""] + list(lines)):
            text = "  " + text[:wide - 4]
            text += " " * (wide - len(text))
            colour = PICKED if picked is not None and n == picked + 2 else BAR
            rows[top + n] = ("box", rows[top + n], left, text, colour)
        if typed is not None:
            cursor = (top + 2, left + 2 + min(typed, wide - 5))
    return rows, cursor, box
