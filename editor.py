"""The text being edited, and how it is laid out in rows. No badge imports."""
from .highlight import COMMENT, PLAIN, _word, highlight

INDENT = 4
STEPS = 100      # changes that can be undone
KEEP = 40000     # characters kept for them, at most
WRAPPED = ("txt", "md", "")  # prose: these wrap at words, everything else scrolls sideways


def _extension(path):
    name = (path or "").rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[1].lower() if "." in name else ""


def _kind(char):
    """What a double click takes together: 0 words and names, 1 spaces, 2 signs."""
    if char.isspace():
        return 1
    return 0 if _word(char) else 2


def word_at(line, col):
    """(start, end) of the word at a column, or of the run of spaces or of signs. None past the end."""
    if col >= len(line):
        return None
    kind, a, b = _kind(line[col]), col, col + 1
    while a and _kind(line[a - 1]) == kind:
        a -= 1
    while b < len(line) and _kind(line[b]) == kind:
        b += 1
    return a, b


class _Step:
    """A change: these lines were at row, where there are now `count` lines."""

    def __init__(self, kind, row, lines, count, before):
        self.kind, self.row, self.lines, self.count = kind, row, lines, count
        self.before = self.after = before  # the cursor
        self.char = ""                     # the last one typed or rubbed out
        self.size = sum(len(line) for line in lines)


class Buffer:
    """Lines of text with a cursor at (row, col)."""

    def __init__(self, text="", path=None):
        """text: a string, or a list of lines, which then belongs to the buffer."""
        self.eol = "\n"
        lines = text.split("\n") if isinstance(text, str) else text
        last = len(lines) - 1
        if last and all(lines[i].endswith("\r") for i in range(last)):
            self.eol = "\r\n"
            for i in range(last):  # one at a time: a big file may not fit in the memory twice
                lines[i] = lines[i][:-1]
        self.lines = lines
        self.row = self.col = 0
        self.anchor = None  # (row, col): the text from there to the cursor is selected
        self.modified = False
        self.undos, self.redos = [], []  # _Steps, the latest last
        self.kept = 0
        self.set_path(path)

    def set_path(self, path):
        self.path = path
        extension = _extension(path)
        self.python = extension == "py"
        self.wrap = extension in WRAPPED
        # The triple quote each line starts inside, or None. The first `known` are up to date.
        self.quotes = [None] * len(self.lines)
        self.known = 1
        self._pieces = {}
        self.cuts = {}  # the monitor's: rows as last worked out

    def name(self):
        return self.path.rsplit("/", 1)[-1] if self.path else "new file"

    # ---- colours ---------------------------------------------------------

    def _end_quote(self, line, quote):
        if (quote not in line) if quote else ('"""' not in line and "'''" not in line):
            return quote  # nearly every line
        return highlight(line, quote)[1]

    def quote_at(self, i):
        """The triple quote line i starts inside."""
        if not self.python:
            return None
        while self.known <= i:
            k = self.known
            self.quotes[k] = self._end_quote(self.lines[k - 1], self.quotes[k - 1])
            self.known += 1
        return self.quotes[i]

    def pieces(self, line, quote):
        """[(column, text, kind)] for a line, remembered while it stays on the screen."""
        if not self.python:
            return [(0, line, PLAIN)] if line else []
        key = (line, quote)
        found = self._pieces.get(key)
        if found is None:
            if len(self._pieces) >= 80:
                self._pieces.clear()
            found = self._pieces[key] = highlight(line, quote)[0]
        return found

    def _touched(self, first, count=1):
        """These lines changed: later lines keep their colours unless a triple quote did."""
        self.modified = True
        if not self.python:
            return
        self.quote_at(first)
        for i in range(first, first + count):
            after = i + 1
            if after >= len(self.lines):
                self.known = min(self.known, len(self.lines))
                return
            end = self._end_quote(self.lines[i], self.quotes[i])
            if i == first + count - 1 and after < self.known and self.quotes[after] == end:
                return
            self.quotes[after] = end
            self.known = after + 1 if i == first + count - 1 else max(self.known, after + 1)

    # ---- undo ------------------------------------------------------------

    def _about_to(self, kind, row, old, new, char=""):
        """`old` lines at row are about to become `new` lines. Typing, and rubbing out, go on
        as one step until the next word starts. Changes with no char stand alone."""
        at = (self.row, self.col)
        self.anchor = None  # its place may not be there any more
        self.redos = []
        last = self.undos[-1] if self.undos else None
        if (char and last and last.char and last.kind == kind and last.row == row and last.after == at
                and not (last.char.isspace() and not char.isspace())):
            last.char = char
            return
        step = _Step(kind, row, self.lines[row:row + old], new, at)
        step.char = char
        self.undos.append(step)
        self.kept += step.size
        while len(self.undos) > 1 and (len(self.undos) > STEPS or self.kept > KEEP):
            self.kept -= self.undos.pop(0).size

    def _done(self):
        self.undos[-1].after = (self.row, self.col)

    def _swap(self, step):
        """Put a step's lines back. Returns the step that reverses that."""
        self.anchor = None
        old = self.lines[step.row:step.row + step.count]
        back = _Step(step.kind, step.row, old, len(step.lines), step.before)
        back.after = step.after
        self._replace(step.row, step.count, step.lines)
        return back

    def _replace(self, row, count, lines):
        self.lines[row:row + count] = lines
        # the colours from here on are worked out again when they are next shown
        self.known = min(self.known, row + 1, len(self.lines))
        self.quotes = self.quotes[:self.known] + [None] * (len(self.lines) - self.known)
        self.modified = True

    def undo(self):
        """False if there is nothing to undo."""
        if not self.undos:
            return False
        step = self.undos.pop()
        self.kept -= step.size
        self.redos.append(self._swap(step))
        self.row, self.col = step.before
        return True

    def redo(self):
        if not self.redos:
            return False
        step = self._swap(self.redos.pop())
        self.undos.append(step)
        self.kept += step.size
        self.row, self.col = step.after
        return True

    # ---- the selection ---------------------------------------------------

    def selection(self):
        """((row, col), (row, col)), the first place first, or None."""
        at = (self.row, self.col)
        if self.anchor is None or self.anchor == at:
            return None
        return min(self.anchor, at), max(self.anchor, at)

    def selected(self):
        """The selected text as a list of lines, the first and last perhaps only in part."""
        (row, col), (last, end) = self.selection()
        if row == last:
            return [self.lines[row][col:end]]
        return [self.lines[row][col:]] + self.lines[row + 1:last] + [self.lines[last][:end]]

    def select_word(self):
        """Select the word at the cursor, or the run of spaces or of signs. False at a line's end."""
        found = word_at(self.lines[self.row], self.col)
        if not found:
            return False
        self.anchor, self.col = (self.row, found[0]), found[1]
        return True

    def replace(self, lines):
        """Put lines, as selected() gives them, in place of the selection, or in at the cursor."""
        at = (self.row, self.col)
        (row, col), (last, end) = self.selection() or (at, at)
        new = list(lines)
        new[0] = self.lines[row][:col] + new[0]
        cursor = len(new[-1])
        new[-1] += self.lines[last][end:]
        self._about_to("replace", row, last - row + 1, len(new))
        self._replace(row, last - row + 1, new)
        self.row, self.col = row + len(new) - 1, cursor
        self._done()

    def indent(self, out=False):
        """Move the selected lines a step in, or out, and select them whole."""
        (row, _), (last, end) = self.selection()
        if last > row and not end:
            last -= 1  # none of that line is selected
        new = []
        for line in self.lines[row:last + 1]:
            if out:
                line = line[min(INDENT, len(line) - len(line.lstrip(" "))):]
            elif line:
                line = " " * INDENT + line
            new.append(line)
        if new != self.lines[row:last + 1]:
            self._about_to("indent", row, len(new), len(new))
            self._replace(row, len(new), new)
            self.row, self.col = last, len(new[-1])
            self._done()
            self.anchor = (row, 0)

    # ---- changes ---------------------------------------------------------

    def insert(self, text):
        self._about_to("type", self.row, 1, 1, text[-1:])
        line = self.lines[self.row]
        self.lines[self.row] = line[:self.col] + text + line[self.col:]
        self.col += len(text)
        self._done()
        self._touched(self.row)

    def newline(self):
        self._about_to("line", self.row, 1, 2)
        row, line = self.row, self.lines[self.row]
        self.quote_at(row)
        before, after = line[:self.col], line[self.col:]
        indent = before[:len(before) - len(before.lstrip())]
        if self.python:
            pieces = [p for p in highlight(before, self.quotes[row])[0] if p[2] != COMMENT]
            if pieces and pieces[-1][2] == PLAIN and pieces[-1][1].endswith(":"):
                indent += " " * INDENT
            if not line.strip():
                before = after = ""  # leave no spaces behind on an empty line
        try:  # if the memory is full, all stays as it was
            new = indent + after
            self.quotes.insert(row + 1, None)
            try:
                self.lines.insert(row + 1, new)
            except MemoryError:
                self.quotes.pop(row + 1)
                raise
        except MemoryError:
            self.undos.pop()
            raise
        self.lines[row] = before
        if row + 1 < self.known:
            self.known += 1
        self.row, self.col = row + 1, len(indent)
        self._done()
        self._touched(row, 2)

    def _join(self, row):
        """Put line row + 1 on the end of line row."""
        self.quote_at(row)
        self.lines[row] += self.lines.pop(row + 1)
        self.quotes.pop(row + 1)
        if row + 1 < self.known:
            self.known -= 1
        self._touched(row)

    def backspace(self):
        line = self.lines[self.row]
        if self.col:
            n = 1
            before = line[:self.col]
            if self.python and before == " " * self.col:
                n = (self.col - 1) % INDENT + 1  # back one step of indent
            self._about_to("back", self.row, 1, 1, line[self.col - n])
            self.lines[self.row] = line[:self.col - n] + line[self.col:]
            self.col -= n
            self._done()
            self._touched(self.row)
        elif self.row:
            self._about_to("join", self.row - 1, 2, 1)
            self.row -= 1
            self.col = len(self.lines[self.row])
            self._done()
            self._join(self.row)

    def delete(self):
        line = self.lines[self.row]
        if self.col < len(line):
            self._about_to("delete", self.row, 1, 1, line[self.col])
            self.lines[self.row] = line[:self.col] + line[self.col + 1:]
            self._touched(self.row)
        elif self.row + 1 < len(self.lines):
            self._about_to("join", self.row, 2, 1)
            self._join(self.row)

    def tab(self):
        self.insert(" " * (INDENT - self.col % INDENT))

    def untab(self):
        line = self.lines[self.row]
        n = min(INDENT, len(line) - len(line.lstrip(" ")))
        if n:
            self._about_to("untab", self.row, 1, 1)
            self.lines[self.row] = line[n:]
            self.col = max(0, self.col - n)
            self._done()
            self._touched(self.row)

    def cut_line(self):
        """Take out the cursor's line and return it."""
        row, line = self.row, self.lines[self.row]
        new = [] if len(self.lines) > 1 else [""]
        self._about_to("cut", row, 1, len(new))
        self._replace(row, 1, new)
        self.row, self.col = min(row, len(self.lines) - 1), 0
        self._done()
        return line

    def paste(self, lines):
        """Put lines in above the cursor's, which stays on its line."""
        self._about_to("paste", self.row, 0, len(lines))
        self._replace(self.row, 0, lines)
        self.row += len(lines)
        self._done()

    # ---- moving ----------------------------------------------------------

    def left(self):
        if self.col:
            self.col -= 1
        elif self.row:
            self.row -= 1
            self.col = len(self.lines[self.row])

    def right(self):
        if self.col < len(self.lines[self.row]):
            self.col += 1
        elif self.row + 1 < len(self.lines):
            self.row += 1
            self.col = 0

    def home(self):
        """The start of the words on the line, then the start of the line."""
        line = self.lines[self.row]
        words = len(line) - len(line.lstrip())
        self.col = words if self.col != words else 0

    def end(self):
        self.col = len(self.lines[self.row])

    def first(self):
        self.row = self.col = 0

    def last(self):
        self.row = len(self.lines) - 1
        self.end()

    def go_to(self, number):
        """To the start of a line, counted from 1, or the nearest there is."""
        self.row, self.col = max(1, min(number, len(self.lines))) - 1, 0

    def find(self, text, here=False):
        """Go to the next match after the cursor (`here`: or at it), then on from the top.
        Capitals don't matter. "found", "top" if it went round, or None."""
        text = text.lower()
        lines, count = self.lines, len(self.lines)
        for n in range(count + 1):  # the cursor's line comes twice: after it, then before it
            row = (self.row + n) % count
            col = lines[row].lower().find(text, 0 if n else self.col + (0 if here else 1))
            if col >= 0:
                went_round = self.row + n >= count
                self.row, self.col = row, col
                return "top" if went_round else "found"
        return None


class View:
    """A window of cols x rows characters on a Buffer, which follows the cursor."""

    def __init__(self, buffer, cols, rows):
        self.buffer = buffer
        self.cols, self.rows = cols, rows
        self.top = (0, 0)  # line, and which of its rows if it is wrapped
        self.left = 0
        self.want = None   # the column up and down try to keep

    def starts(self, line):
        """The column each row of a line starts at."""
        cols = self.cols
        if not self.buffer.wrap or len(line) <= cols:
            return (0,)
        found, start = [0], 0
        while len(line) - start > cols:
            space = line.rfind(" ", start, start + cols + 1)
            start = space + 1 if space > start else start + cols
            if start >= len(line):
                break
            found.append(start)
        return found

    def _where(self, row, col):
        """(which row of the line, column in it) of a place in the text."""
        starts = self.starts(self.buffer.lines[row])
        sub = len(starts) - 1
        while starts[sub] > col:
            sub -= 1
        return sub, col - starts[sub]

    def _step(self, line, sub, n):
        """n rows down (up if negative) from a row, stopping at the ends."""
        lines = self.buffer.lines
        while n > 0:
            left = len(self.starts(lines[line])) - 1 - sub
            if n <= left:
                return line, sub + n
            if line + 1 >= len(lines):
                return line, sub + left
            n -= left + 1
            line, sub = line + 1, 0
        while n < 0:
            if -n <= sub:
                return line, sub + n
            if not line:
                return 0, 0
            n += sub + 1
            line -= 1
            sub = len(self.starts(lines[line])) - 1
        return line, sub

    def move(self, n):
        """The cursor n rows down, or up if negative."""
        b = self.buffer
        sub, x = self._where(b.row, b.col)
        if self.want is None:
            self.want = x
        line, sub = self._step(b.row, sub, n)
        starts = self.starts(b.lines[line])
        end = starts[sub + 1] - 1 if sub + 1 < len(starts) else len(b.lines[line])
        b.row, b.col = line, min(starts[sub] + self.want, end)

    def follow(self):
        """Scroll as little as needed to show the cursor."""
        b = self.buffer
        sub, x = self._where(b.row, b.col)
        at = (b.row, sub)
        if self.top[0] >= len(b.lines):
            self.top = at
        last = len(self.starts(b.lines[self.top[0]])) - 1
        if self.top[1] > last:
            self.top = (self.top[0], last)
        if at < self.top:
            self.top = at
        elif at > self._step(self.top[0], self.top[1], self.rows - 1):
            self.top = self._step(b.row, sub, 1 - self.rows)
        if b.wrap:
            self.left = 0
        elif x < self.left:
            self.left = max(0, x - self.cols // 4)
        elif x >= self.left + self.cols:
            self.left = x - self.cols + 1 + self.cols // 4

    def click(self, row, col, past=False):
        """The cursor to a place on the screen, or the nearest there is in the text. past: the
        row above the screen (-1), the one below, and the columns beside it count too."""
        b = self.buffer
        shown = self.shown()[0]
        self.want = None
        if 0 <= row < len(shown):
            line, start, _ = shown[row]
        elif past and (row < 0 or len(shown) == self.rows):
            line, sub = self._step(self.top[0], self.top[1], row)
            start = self.starts(b.lines[line])[sub] if b.wrap else self.left
        else:
            b.last()
            return
        if not past or b.wrap:
            col = max(0, col)
        end = len(b.lines[line])
        for s in self.starts(b.lines[line]):
            if s > start:
                end = s - 1  # the row's last place: the next belongs to the row below
                break
        b.row, b.col = line, min(max(0, start + col), end)

    def shown(self):
        """[(line, start, end)] for the rows on the screen, fewer at the end of the text,
        and the cursor's (row, column) there."""
        b = self.buffer
        out, cursor = [], None
        line, sub = self.top
        here, x = self._where(b.row, b.col)
        while len(out) < self.rows and line < len(b.lines):
            starts = self.starts(b.lines[line])
            while sub < len(starts) and len(out) < self.rows:
                if line == b.row and sub == here:
                    cursor = (len(out), min(x - self.left, self.cols - 1))
                start = starts[sub] + self.left
                end = start + self.cols
                if sub + 1 < len(starts):
                    end = min(end, starts[sub + 1])  # the rest is on the next row
                out.append((line, start, end))
                sub += 1
            line, sub = line + 1, 0
        return out, cursor


def cut(pieces, start, end):
    """The parts of pieces between two columns, with columns counted from start."""
    out = []
    for col, text, kind in pieces:
        if col >= end:
            break
        if col + len(text) > start:
            skip = max(0, start - col)
            out.append((max(0, col - start), text[skip:end - col], kind))
    return out


def picked_part(selection, line, start, end, length, cols):
    """The columns selected in a row that shows start to end of a line, or None. The end of
    a line counts as a character, so an empty line shows that it is selected."""
    (first, a), (last, b) = selection
    if not first <= line <= last:
        return None
    a = max(a if line == first else 0, start)
    b = min(b if line == last else length + 1, end if end < length else start + cols)
    return (a - start, b - start) if a < b else None
