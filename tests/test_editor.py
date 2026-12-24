"""python3 tests/test_editor.py: the text, its layout and its files."""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_badge  # noqa: E402,F401
from tildatext import files  # noqa: E402
from tildatext.editor import Buffer, View, cut  # noqa: E402
from tildatext.highlight import highlight  # noqa: E402


def quotes(lines):
    out, quote = [], None
    for line in lines:
        out.append(quote)
        quote = highlight(line, quote)[1]
    return out


class BufferTest(unittest.TestCase):
    def test_random_editing(self):
        """The same as editing one long string, and every colour as if worked out afresh."""
        rnd = random.Random(1)
        for path in ("a.txt", "a.py"):
            b, text, at = Buffer("", path), "", 0
            for n in range(6000):
                what = rnd.randrange(12)
                if what < 5:
                    s = rnd.choice(["a", " ", '"""', "'''", "#", '"', "(", "word"])
                    b.insert(s)
                    text, at = text[:at] + s + text[at:], at + len(s)
                elif what == 5 and path == "a.txt":  # Python indents too: tested below
                    before = text[:at].rsplit("\n", 1)[-1]
                    s = "\n" + before[:len(before) - len(before.lstrip())]
                    b.newline()
                    text, at = text[:at] + s + text[at:], at + len(s)
                elif what == 6 and at and path == "a.txt":
                    b.backspace()
                    text, at = text[:at - 1] + text[at:], at - 1
                elif what == 7:
                    b.delete()
                    text = text[:at] + text[at + 1:]
                elif what == 8 and at:
                    b.left()
                    at -= 1
                elif what == 9 and at < len(text):
                    b.right()
                    at += 1
                else:
                    if path == "a.py" and what in (5, 6):
                        (b.newline if what == 5 else b.backspace)()
                        text = "\n".join(b.lines)
                    b.row = rnd.randrange(len(b.lines))
                    b.col = rnd.randrange(len(b.lines[b.row]) + 1)
                    at = sum(len(line) + 1 for line in b.lines[:b.row]) + b.col
                self.assertEqual("\n".join(b.lines), text)
                self.assertEqual(sum(len(line) + 1 for line in b.lines[:b.row]) + b.col, at)
                if path == "a.py":
                    self.assertEqual(len(b.quotes), len(b.lines))
                    self.assertLessEqual(b.known, len(b.lines))
                    right = quotes(b.lines)
                    self.assertEqual(b.quotes[:b.known], right[:b.known])
                    if n % 5 == 0:
                        i = rnd.randrange(len(b.lines))
                        self.assertEqual(b.quote_at(i), right[i])

    def test_python_indent(self):
        b = Buffer("", "a.py")
        for text in ("if x:", "y = 1  # not this:", "for i in z:", "pass"):
            b.insert(text)
            b.newline()
        self.assertEqual(b.lines, ["if x:", "    y = 1  # not this:", "    for i in z:", "        pass", "        "])
        b.newline()
        self.assertEqual(b.lines[-2:], ["", "        "])  # no spaces left behind
        b.backspace()
        self.assertEqual((b.lines[-1], b.col), ("    ", 4))
        b.tab()
        b.insert("a")
        b.untab()
        self.assertEqual((b.lines[-1], b.col), ("    a", 5))

    def test_plain_text_is_not_indented_as_python(self):
        b = Buffer("", "a.txt")
        b.insert("  note:")
        b.newline()
        self.assertEqual(b.lines, ["  note:", "  "])


class ViewTest(unittest.TestCase):
    def test_wrapping_keeps_every_character(self):
        rnd = random.Random(2)
        for n in range(500):
            line = "".join(rnd.choice("ab  c") for _ in range(rnd.randrange(70)))
            starts = View(Buffer(line, "a.txt"), 11, 5).starts(line)
            self.assertEqual(starts[0], 0)
            for a, b in zip(starts, starts[1:]):
                self.assertLess(a, b)
                self.assertLessEqual(len(line[a:b].rstrip()), 11)
            self.assertLessEqual(len(line[starts[-1]:].rstrip()), 11)

    def test_wrapped_rows_show_everything_once(self):
        rnd = random.Random(5)
        for n in range(300):
            line = "".join(rnd.choice("ab  c") for _ in range(rnd.randrange(70)))
            shown = View(Buffer(line, "a.txt"), 11, 99).shown()[0]
            words = " ".join(line[start:end] for _, start, end in shown)
            self.assertEqual(words.replace(" ", ""), line.replace(" ", ""))

    def test_cursor_stays_on_the_screen(self):
        rnd = random.Random(3)
        for path in ("a.txt", "a.py"):
            lines = ["".join(rnd.choice("ab  c") for _ in range(rnd.randrange(60))) for _ in range(40)]
            b = Buffer("\n".join(lines), path)
            view = View(b, 13, 6)
            for n in range(5000):
                what = rnd.randrange(8)
                if what < 4:
                    view.move((1, -1, 5, -5)[what])
                else:
                    view.want = None
                    (b.left, b.right, b.home, b.end)[what - 4]()
                view.follow()
                shown, cursor = view.shown()
                self.assertLessEqual(len(shown), 6)
                row, x = cursor
                line, start, end = shown[row]
                self.assertEqual(line, b.row)
                self.assertTrue(0 <= x < 13)
                self.assertTrue(start + x == b.col or (x == 12 and b.col >= start + 12), (start, x, b.col))

    def test_down_then_up_returns(self):
        b = Buffer("one two three four five six\nshort\n" + "x" * 30, "a.txt")
        view = View(b, 10, 5)
        b.col = 7
        for n in range(4):
            view.move(1)
        for n in range(4):
            view.move(-1)
        self.assertEqual((b.row, b.col), (0, 7))

    def test_cut(self):
        self.assertEqual(cut([(0, "for", 1), (4, "item", 0)], 2, 6), [(0, "r", 1), (2, "it", 0)])


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = self.dir.name + "/a.txt"

    def tearDown(self):
        self.dir.cleanup()

    def raw(self, data=None):
        if data is None:
            with open(self.path, "rb") as f:
                return f.read()
        with open(self.path, "wb") as f:
            f.write(data)

    def test_unchanged_text_is_written_back_the_same(self):
        for data in (b"", b"a", b"a\n", b"a\r\nb\r\n", b"a\r\nb\n", b"\n\n", "caf\u00e9\t\n".encode(), b"a\rb",
                     b"some words\n" * 2000):
            self.raw(data)
            b = Buffer(files.read(self.path), self.path)
            files.write(self.path, b.lines, b.eol)
            self.assertEqual(self.raw(), data)
        self.assertEqual(os.listdir(self.dir.name), ["a.txt"])

    def test_card_that_cannot_rename_over_a_file(self):
        self.raw(b"old")
        real = os.rename

        def rename(a, b):
            if os.path.exists(b):
                raise OSError(17)
            real(a, b)
        os.rename = rename
        try:
            files.write(self.path, ["new"])
        finally:
            os.rename = real
        self.assertEqual(self.raw(), b"new")
        self.assertEqual(os.listdir(self.dir.name), ["a.txt"])

    def test_full_card_keeps_the_old_file(self):
        self.raw(b"old")
        real = os.stat
        os.stat = lambda p, *a, **k: (0, 0, 0, 0, 0, 0, 1) if str(p).endswith(".new") else real(p, *a, **k)
        try:
            with self.assertRaises(OSError):
                files.write(self.path, ["something longer"])
        finally:
            os.stat = real
        self.assertEqual(self.raw(), b"old")
        self.assertEqual(os.listdir(self.dir.name), ["a.txt"])

    def test_refuses_what_it_would_damage(self):
        for data in (b"\0abc", b"\xff\xfe", b"x" * (files.MOST + 1)):
            self.raw(data)
            with self.assertRaises(ValueError):
                files.read(self.path)

    def test_paths(self):
        self.assertEqual([files.parent(p) for p in ("/a/b", "/a", "/", "/a/b/")], ["/a", "/", "/", "/a"])
        self.assertEqual([files.join(p, "x") for p in ("/", "/a")], ["/x", "/a/x"])


if __name__ == "__main__":
    unittest.main()
