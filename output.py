"""The page that shows what a program prints, over the whole screen."""
from .runner import PLAIN


class OutputPage:
    """Takes the place of a menu in the app: key() and back, and rows() to draw."""
    full = True

    def __init__(self, program, jump, back):
        self.program, self.jump, self.back = program, jump, back
        self.typed = ""
        self.up = 0        # rows scrolled back from the end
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
        if name in ("UP", "DOWN", "TRIANGLE", "CROSS"):
            by = 1 if name in ("UP", "DOWN") else max(1, self.page - 1)
            self.up = max(0, self.up + (by if name in ("UP", "TRIANGLE") else -by))
        elif p.asking:
            self.up = 0
            if name == "ENTER":
                text, self.typed = self.typed, ""
                p.out.write(text + "\n")
                p.answer = text
            elif name in ("BACKSPACE", "LEFT"):
                self.typed = self.typed[:-1]
            elif len(name) == 1:
                self.typed += name
        elif name == "ENTER" and p.line and not p.running():
            self.jump()

    def _count(self, text):
        return max(1, -(-len(text) // self.cols))

    def rows(self, cols, rows):
        """([(text, kind)], cursor or None) for a screen of cols x rows."""
        self.cols, self.page = cols, rows
        out = self.program.out
        count, lines = out.count, out.lines[:]
        asking = self.program.asking
        if asking:
            lines[-1] = (lines[-1][0] + self.typed + " ", lines[-1][1])  # room for the cursor
        elif not lines[-1][0] and len(lines) > 1:
            lines.pop()  # the line after the last print's newline
        if self.up:  # keep the same text in view as more is printed
            new = min(count - self.seen, len(lines))
            self.up += sum(self._count(text) for text, _ in lines[len(lines) - new:]) if new > 0 else 0
        self.seen = count
        need, got = self.up + rows, []  # rows from the end, last first
        for text, kind in reversed(lines):
            for n in range(self._count(text) - 1, -1, -1):
                got.append((text[n * cols:(n + 1) * cols], kind))
            if len(got) >= need:
                break
        self.up = max(0, min(self.up, len(got) - rows))
        shown = got[self.up:self.up + rows]
        shown.reverse()
        cursor = (len(shown) - 1, len(shown[-1][0]) - 1) if asking and not self.up else None
        return shown or [("", PLAIN)], cursor
