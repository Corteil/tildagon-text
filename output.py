"""The pages that show what a program prints, over the whole screen: its output, and a console."""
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
        elif p.asking:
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

    def _takes_arrows(self):
        return False

    def _idle_key(self, name):
        if name == "ENTER" and self.program.line:
            self.jump()

    # ---- typing ----------------------------------------------------------

    def _type(self, text):
        self.typed, self.at = text, len(text)

    def _insert(self, text):
        if len(self.typed) + len(text) <= MOST_TYPED:
            self.typed = self.typed[:self.at] + text + self.typed[self.at:]
            self.at += len(text)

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

    def rows(self, cols, rows):
        """([(text, kind)], cursor or None) for a screen of cols x rows."""
        self.cols, self.page = cols, rows
        out = self.program.out
        count, lines = out.count, out.lines[:]
        entry, at = self._entry(lines)
        if self.up:  # keep the same text in view as more is printed
            new = min(count - self.seen, len(lines))
            self.up += sum(self._count(text) for text, _ in lines[len(lines) - new:]) if new > 0 else 0
        self.seen = count
        if at:
            if at[1] == len(entry[at[0]]):
                entry[at[0]] += " "  # room for the cursor
            lines += [(text, PLAIN) for text in entry]
            at = len(lines) - len(entry) + at[0], at[1]
        need, got = self.up + rows, []  # rows from the end, last first
        cursor = None
        for i in range(len(lines) - 1, -1, -1):
            text, kind = lines[i]
            for n in range(self._count(text) - 1, -1, -1):
                if at and i == at[0] and n == at[1] // cols:
                    cursor = len(got)
                got.append((text[n * cols:(n + 1) * cols], kind))
            if len(got) >= need and (not at or i <= at[0]):
                break
        self.up = max(0, min(self.up, len(got) - rows))
        up = self.up
        if cursor is not None and not up:
            up = max(0, cursor - rows + 1)  # a long entry: show the cursor's part
        shown = got[up:up + rows]
        shown.reverse()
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
