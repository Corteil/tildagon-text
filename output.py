"""The pages that show what a program prints, over the whole screen: its output, and a console."""
from .editor import picked_part, word_at
from .runner import PLAIN, scan, unfinished

INDENT = 4
MOST_TYPED = 2000


class OutputPage:
    """Takes the place of a menu in the app: key() and back, and rows() to draw."""
    full = True

    def __init__(self, program, jump, back):
        self.program, self.jump, self.back = program, jump, back
        self.typed, self.at = "", 0  # what is being typed, and the cursor in it
        self.up = 0                  # rows scrolled back from the end
        self.cols = self.page = 20
        self.seen = program.out.count
        self.places = []             # of each row shown: (line, the column it starts at, the line's length)
        self.paused = False  # held still for the selection; it goes back to the end afterwards
        self.anchor = self.end = None  # (line, column) the selection goes between. Lines are
        # counted from the start of the output, so more of it doesn't move the selection

    def title(self):
        name = self.program.path.rsplit("/", 1)[-1]
        return name + {"running": " running", "finished": " finished", "stopped": " stopped",
                       "error": " error"}[self.program.state]

    def status(self):
        p = self.program
        if p.asking:
            return "Type, then Enter"
        if p.running():
            return "Stopping.." if p.stopping else "Escape: stop"
        return "Enter: line %d" % p.line if p.line else "Escape: back"

    def key(self, name):
        p = self.program
        if name in ("TRIANGLE", "CROSS") or name in ("UP", "DOWN") and not self._takes_arrows():
            by = 1 if name in ("UP", "DOWN") else max(1, self.page - 1)
            self.scroll(by if name in ("UP", "TRIANGLE") else -by)
            return
        self.anchor = None
        if p.asking:
            self.up = 0
            if name == "ENTER":
                text = self.typed
                self._type("")
                p.out.write(text + "\n")
                p.answers.append(text)
            else:
                self._edit(name)
        elif not p.running():
            self._idle_key(name)

    def scroll(self, rows):
        """Back by this many rows, or on if negative."""
        self.up = max(0, self.up + rows)
        self.paused = False

    def _takes_arrows(self):
        return False

    def _idle_key(self, name):
        if name == "ENTER" and self.program.line:
            self.jump()

    # ---- the selection ---------------------------------------------------

    def selection(self):
        """((line, column), (line, column)), the first place first, or None. Only what is still
        kept: a program that prints a lot pushes it out."""
        if self.anchor is None or self.anchor == self.end:
            return None
        first, last = min(self.anchor, self.end), max(self.anchor, self.end)
        kept = (self.program.out.kept[0], 0)
        return (max(first, kept), last) if last > kept else None

    def _place(self, row, col):
        line, start, length = self.places[max(0, min(row, len(self.places) - 1))]
        if row >= len(self.places):
            return line, length
        return line, min(start + max(0, col), length)

    def click(self, row, col, word=False):
        """The button went down there. word: select what is there. False if it isn't a word."""
        at = self.anchor = self.end = self._place(row, col)
        if word:
            first, lines = self._everything()[:2]
            found = word_at(lines[at[0] - first][0], at[1]) if 0 <= at[0] - first < len(lines) else None
            if not found:
                return False
            self.anchor, self.end = (at[0], found[0]), (at[0], found[1])
        return True

    def drag(self, start, row, col, rows):
        """Select from start to there; above or below the page, scroll a row first."""
        if not 0 <= row < rows:
            self.scroll(1 if row < 0 else -1)
            self.rows(self.cols, rows)
        self.anchor, self.end = start, self._place(row, col)

    def let_go(self):
        """The mouse button came up: a click alone selects nothing."""
        if self.anchor == self.end:
            self.anchor = None

    def _hold(self):
        """Keep the text still if something is selected, or the button is down to do so."""
        hold = self.anchor is not None and (self.anchor == self.end or self.selection() is not None)
        if hold and not self.up:
            self.paused = True
        elif self.paused and not hold:
            self.up, self.paused = 0, False
        return hold

    def selected(self):
        """The selected text as a list of lines; [] if there is none."""
        found = self.selection()
        if not found:
            return []
        first, lines = self._everything()[:2]
        (a, col), (b, end) = found
        out = []
        for n in range(max(a, first), min(b, first + len(lines) - 1) + 1):
            text = lines[n - first][0]
            out.append(text[col if n == a else 0:end if n == b else len(text)])
        return out

    def chosen(self):
        """What is selected, in words, or None."""
        found = self.selection()
        if not found:
            return None
        (a, col), (b, end) = found
        n, kind = (end - col, "character") if a == b else (b - a + (1 if end else 0), "line")
        return "%d %s%s selected%s" % (n, kind, "" if n == 1 else "s",
                                       ", paused" if self.paused and self.program.running() else "")

    def marks(self):
        """For each row shown, the columns selected in it, or None."""
        found = self.selection()
        return [found and picked_part(found, line, start, min(start + self.cols, length), length, self.cols)
                for line, start, length in self.places]

    # ---- typing ----------------------------------------------------------

    def _type(self, text):
        self.typed, self.at = text, len(text)

    def _insert(self, text):
        if len(self.typed) + len(text) <= MOST_TYPED:
            self.typed = self.typed[:self.at] + text + self.typed[self.at:]
            self.at += len(text)

    def paste(self, lines):
        """Put copied lines in what is being typed. Returns what went wrong, or None. They wait
        for Enter: nothing runs by itself."""
        asking = self.program.asking
        if not asking and self.program.running() or not asking and not self._takes_arrows():
            return "Can't paste here"
        lines = [line.replace("\t", " " * INDENT) for line in lines]
        if not asking and not self.typed:  # lines from inside a block: back to the edge
            indents = [len(line) - len(line.lstrip()) for line in lines if line.strip()]
            lines = [line[min(indents):] for line in lines] if indents else lines
        text = (" " if asking else "\n").join(lines)  # input() takes one line
        if len(self.typed) + len(text) > MOST_TYPED:
            return "Too long to paste"
        self.anchor, self.up = None, 0
        self._insert(text)

    def _line(self):
        """The part of the cursor's line before the cursor."""
        return self.typed[:self.at].rsplit("\n", 1)[-1]

    def _edit(self, name):
        if len(name) == 1:
            self._insert(name)
        elif name == "TAB":
            self._insert(" " * (INDENT - len(self._line()) % INDENT))
        elif name == "BACKSPACE" and self.at:
            line, n = self._line(), 1
            if line and not line.strip():
                n = (len(line) - 1) % INDENT + 1  # back one step of indent
            self.typed = self.typed[:self.at - n] + self.typed[self.at:]
            self.at -= n
        elif name == "DELETE":
            self.typed = self.typed[:self.at] + self.typed[self.at + 1:]
        elif name == "LEFT":
            self.at = max(0, self.at - 1)
        elif name == "RIGHT":
            self.at = min(len(self.typed), self.at + 1)
        elif name == "HOME":
            self.at -= len(self._line())
        elif name == "END":
            end = self.typed.find("\n", self.at)
            self.at = end if end >= 0 else len(self.typed)

    def _entry(self, lines):
        """The lines being typed on, with what is before them, taking off `lines` what they go on
        from; and the cursor in them. ([], None) if nothing can be typed."""
        if self.program.asking:
            return self._with([lines.pop()[0]])
        if not lines[-1][0] and len(lines) > 1:
            lines.pop()  # the line after the last print's newline
        return [], None

    def _with(self, before):
        """The typed lines after before[0], and the others after before[-1]."""
        typed = self.typed.split("\n")
        shown = [(before[0] if i == 0 else before[-1]) + text for i, text in enumerate(typed)]
        row = self.typed[:self.at].count("\n")
        return shown, (row, len(shown[row]) - len(typed[row]) + len(self._line()))

    # ---- showing ---------------------------------------------------------

    def _count(self, text):
        return max(1, -(-len(text) // self.cols))

    def _everything(self):
        """(the first line's number, the lines with what is being typed, how many come before
        that, the cursor in them or None)"""
        first, lines = self.program.out.kept
        lines = lines[:]
        entry, at = self._entry(lines)
        before = len(lines)
        lines += [(text, PLAIN) for text in entry]
        return first, lines, before, (before + at[0], at[1]) if at else None

    def rows(self, cols, rows):
        """([(text, kind)], cursor or None) for a screen of cols x rows."""
        self.cols, self.page = cols, rows
        count = self.program.out.count
        first, lines, before, at = self._everything()
        if self._hold() or self.up:  # keep the same text in view as more is printed
            new = min(count - self.seen, before)
            self.up += sum(self._count(text) for text, _ in lines[before - new:before]) if new > 0 else 0
        self.seen = count
        need, got, places = self.up + rows, [], []  # rows from the end, last first
        cursor = None
        for i in range(len(lines) - 1, -1, -1):
            text, kind = lines[i]
            length = len(text)
            if at and i == at[0] and at[1] == length:
                text += " "  # room for the cursor
            for n in range(self._count(text) - 1, -1, -1):
                if at and i == at[0] and n == at[1] // cols:
                    cursor = len(got)
                got.append((text[n * cols:(n + 1) * cols], kind))
                places.append((first + i, n * cols, length))
            if len(got) >= need and (not at or i <= at[0]):
                break
        self.up = max(0, min(self.up, len(got) - rows))
        up = self.up
        if cursor is not None and not up:
            up = max(0, cursor - rows + 1)  # a long entry: show the cursor's part
        shown = got[up:up + rows]
        shown.reverse()
        self.places = places[up:up + rows]
        self.places.reverse()
        if cursor is not None and 0 <= cursor - up < len(shown):
            return shown, (len(shown) - 1 - (cursor - up), at[1] % cols)
        return shown or [("", PLAIN)], None


class ConsolePage(OutputPage):
    """A >>> prompt after a program's output, with its variables."""

    def __init__(self, program, back, history):
        super().__init__(program, None, back)
        self.history = history       # what was entered, the latest last
        self.recalled = len(history)  # which of them is shown; the length: none
        self.draft = ""              # what was typed before looking back

    def title(self):
        name = self.program.path.rsplit("/", 1)[-1]
        return "Console: " + name if name else "Console"

    def status(self):
        if self.program.asking or self.program.running():
            return super().status()
        return "Escape: back"

    def _takes_arrows(self):
        return not self.program.running()

    def _entry(self, lines):
        if self.program.running():
            return super()._entry(lines)
        if not lines[-1][0]:
            lines.pop()
        return self._with([">>> ", "... "])

    def _idle_key(self, name):
        self.up = 0
        if name == "ENTER":
            self._enter()
        elif name == "UP" and "\n" not in self.typed[:self.at]:
            self._recall(-1)
        elif name == "DOWN" and "\n" not in self.typed[self.at:]:
            self._recall(1)
        elif name in ("UP", "DOWN"):  # within a block
            lines = self.typed.split("\n")
            row = self.typed[:self.at].count("\n") + (1 if name == "DOWN" else -1)
            col = min(len(self._line()), len(lines[row]))
            self.at = sum(len(line) + 1 for line in lines[:row]) + col
        else:
            self._edit(name)

    def _recall(self, by):
        to = self.recalled + by
        if not 0 <= to <= len(self.history):
            return
        if self.recalled == len(self.history):
            self.draft = self.typed
        self.recalled = to
        self._type(self.history[to] if to < len(self.history) else self.draft)

    def _enter(self):
        text = self.typed
        if not text.strip():
            self._type("")
            return
        if unfinished(text) or "\n" in text[self.at:]:
            line, indent = self._line(), ""
            quote, depth = scan(text[:self.at])[:2]
            if not quote:
                indent = line[:len(line) - len(line.lstrip())]
                if line.rstrip().endswith(":") and not depth:
                    indent += " " * INDENT
            self._insert("\n" + indent)
            return
        text = text.rstrip()
        out = self.program.out
        out.fresh_line()
        out.write(">>> " + text.replace("\n", "\n... ") + "\n")
        if not self.history or self.history[-1] != text:
            self.history.append(text)
            del self.history[:-50]
        self.recalled = len(self.history)
        self._type("")
        self.draft = ""
        self.program.enter(text)
