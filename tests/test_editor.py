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


class UndoTest(unittest.TestCase):
    def test_random_undo_and_redo(self):
        """Undo gives each earlier text exactly, redo comes back, and the colours stay right."""
        rnd = random.Random(2)
        for path in ("a.txt", "a.py"):
            b, texts = Buffer('def f():\n    """x"""\n\n    return 1\n', path), []
            for turn in range(300):
                for n in range(rnd.randrange(1, 40)):
                    if rnd.random() < .3:
                        b.row = rnd.randrange(len(b.lines))
                        b.col = rnd.randint(0, len(b.lines[b.row]))
                    if rnd.random() < .3:
                        b.quote_at(len(b.lines) - 1)
                    before, last = list(b.lines), b.undos[-1] if b.undos else None
                    rnd.choice([lambda: b.insert(rnd.choice(["a", " ", '"""', "#"])), b.newline,
                                b.backspace, b.delete, b.untab, b.cut_line,
                                lambda: b.paste(rnd.choice([["p"], ['"""', "q"], ["", "r", ""]]))])()
                    if b.undos and b.undos[-1] is not last:
                        texts.append(before)
                texts = texts[-len(b.undos):]
                after = texts + [list(b.lines)]
                self.assertEqual(len(texts), len(b.undos))
                n = rnd.randint(0, len(b.undos))
                for i in range(n):
                    self.assertTrue(b.undo())
                    self.assertEqual(b.lines, after[-2 - i])
                    self.assertTrue(0 <= b.col <= len(b.lines[b.row]))
                if b.python:
                    self.assertEqual([b.quote_at(i) for i in range(len(b.lines))], quotes(b.lines))
                back = rnd.randint(0, n)
                for i in range(back):
                    self.assertTrue(b.redo())
                    self.assertEqual(b.lines, after[len(after) - n + i])
                    self.assertTrue(0 <= b.col <= len(b.lines[b.row]))
                if b.python:
                    self.assertEqual([b.quote_at(i) for i in range(len(b.lines))], quotes(b.lines))
                self.assertEqual(b.kept, sum(step.size for step in b.undos))
                texts = texts[:len(b.undos)]

    def test_replacing_a_selection(self):
        rnd = random.Random(5)
        for n in range(400):
            text = "".join(rnd.choice("ab \n\"") for _ in range(rnd.randrange(30)))
            b = Buffer(text, rnd.choice(("/a.py", "/a.txt")))
            b.quote_at(len(b.lines) - 1)
            places = [(r, c) for r, line in enumerate(b.lines) for c in range(len(line) + 1)]
            i, j = rnd.randrange(len(places)), rnd.randrange(len(places))
            b.anchor, (b.row, b.col) = places[i], places[j]
            i, j = min(i, j), max(i, j)
            if i != j:
                self.assertEqual("\n".join(b.selected()), text[i:j])
            else:
                self.assertIsNone(b.selection())
            new = rnd.choice(("", "x", "x\ny", "\n", '"""\n'))
            b.replace(new.split("\n"))
            after = text[:i] + new + text[j:]
            self.assertEqual("\n".join(b.lines), after)
            self.assertEqual(len("\n".join(b.lines[:b.row] + [b.lines[b.row][:b.col]])), i + len(new))
            self.assertIsNone(b.anchor)
            fresh = Buffer(after, b.path)
            last = len(b.lines) - 1
            self.assertEqual([b.quote_at(k) for k in range(last + 1)], [fresh.quote_at(k) for k in range(last + 1)])
            b.undo()
            self.assertEqual("\n".join(b.lines), text)
            b.redo()
            self.assertEqual("\n".join(b.lines), after)

    def test_enter_with_the_memory_full(self):
        class Full(list):
            def insert(self, *a):
                raise MemoryError
        for name in ("lines", "quotes"):
            b = Buffer("one two\nthree", "/a.py")
            b.insert("x")
            b.col = 4
            setattr(b, name, Full(getattr(b, name)))
            with self.assertRaises(MemoryError):
                b.newline()
            self.assertEqual((b.lines, len(b.quotes), b.row, b.col), (["xone two", "three"], 2, 0, 4))
            b.undo()
            self.assertEqual(b.lines, ["one two", "three"])

    def test_enter_after_a_colon_and_a_comment(self):
        for line, want in (("if x:  # why", "    "), ("x = 1  # so:", ""), ("# if x:", ""), ("if x:", "    ")):
            b = Buffer(line, "/a.py")
            b.end()
            b.newline()
            self.assertEqual(b.lines, [line, want])

    def test_saving_leaves_other_files_alone(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("a", "old"), ("a.new", "mine"), ("a.new2", "mine too")):
                with open(d + "/" + name, "w") as f:
                    f.write(text)
            files.write(d + "/a", ["x", "y"])
            self.assertEqual([files.read(d + "/" + n) for n in ("a", "a.new", "a.new2")],
                             [["x", "y"], ["mine"], ["mine too"]])
            self.assertEqual(files.listing(d)[1], ["a", "a.new", "a.new2"])

    def test_selecting_a_word(self):
        b = Buffer("my_name2 = caf\u00e9(x)==  1", "/a.py")
        for col, want in ((0, "my_name2"), (4, "my_name2"), (7, "my_name2"), (8, " "), (9, "="), (12, "caf\u00e9"),
                          (15, "("), (16, "x"), (18, ")=="), (21, "  "), (22, "1")):
            b.col, b.anchor = col, None
            self.assertTrue(b.select_word())
            self.assertEqual(b.selected(), [want], col)
        b.col, b.anchor = len(b.lines[0]), None
        self.assertFalse(b.select_word())
        self.assertIsNone(b.selection())

    def test_indenting_a_selection(self):
        b = Buffer("a\n\n  b\nc", "/a.py")
        b.anchor, b.row, b.col = (0, 1), 3, 0  # nothing of the last line
        b.indent()
        self.assertEqual((b.lines, b.selection()), (["    a", "", "      b", "c"], ((0, 0), (2, 7))))
        b.indent(True)
        b.indent(True)
        self.assertEqual(b.lines, ["a", "", "b", "c"])
        b.undo()
        self.assertEqual(b.lines, ["a", "", "  b", "c"])

    def test_cut_and_paste_lines(self):
        b = Buffer("a\nb\nc")
        b.row, b.col = 2, 1
        self.assertEqual((b.cut_line(), b.lines, b.row, b.col), ("c", ["a", "b"], 1, 0))
        b.paste(["x", "y"])
        self.assertEqual((b.lines, b.row), (["a", "x", "y", "b"], 3))
        b.undo()
        self.assertEqual((b.lines, b.row), (["a", "b"], 1))
        b.undo()
        self.assertEqual((b.lines, b.row, b.col), (["a", "b", "c"], 2, 1))
        b = Buffer("only")
        self.assertEqual((b.cut_line(), b.lines), ("only", [""]))

    def test_a_word_at_a_time(self):
        b = Buffer("")
        for c in "one two":
            b.insert(c)
        b.newline()
        b.insert("x")
        got = []
        while b.undo():
            got.append(("\n".join(b.lines), b.row, b.col))
        self.assertEqual(got, [("one two\n", 1, 0), ("one two", 0, 7), ("one ", 0, 4), ("", 0, 0)])

    def test_moving_away_starts_a_new_step(self):
        b = Buffer("")
        b.insert("a")
        b.insert("b")
        b.col = 0
        b.insert("c")
        b.undo()
        self.assertEqual(b.lines, ["ab"])

    def test_rubbing_out_and_typing_are_apart(self):
        b = Buffer("abcd")
        b.col = 4
        b.backspace()
        b.backspace()
        b.insert("x")
        b.undo()
        self.assertEqual(b.lines, ["ab"])
        b.undo()
        self.assertEqual((b.lines, b.col), (["abcd"], 4))

    def test_a_change_after_undo_drops_redo(self):
        b = Buffer("")
        b.insert("a")
        b.undo()
        b.insert("b")
        self.assertFalse(b.redo())
        self.assertEqual(b.lines, ["b"])

    def test_what_is_kept_is_limited(self):
        b = Buffer("")
        for n in range(500):
            b.newline()
        self.assertEqual(len(b.undos), 100)
        b = Buffer("x" * 3000)
        for n in range(60):
            b.insert("a")
            b.insert(" ")
        self.assertLessEqual(b.kept, 40000)
        self.assertGreater(len(b.undos), 5)


class BufferTest(unittest.TestCase):
    def test_find(self):
        b = Buffer("One one\ntwo\nphone")
        go = lambda text, here=False: (b.find(text, here), b.row, b.col)
        self.assertEqual(go("one", True), ("found", 0, 0))
        self.assertEqual(go("one"), ("found", 0, 4))
        self.assertEqual(go("ONE"), ("found", 2, 2))
        self.assertEqual(go("one"), ("top", 0, 0))
        self.assertEqual(go("zzz"), (None, 0, 0))
        self.assertEqual(go("two"), ("found", 1, 0))
        self.assertEqual(go("two"), ("top", 1, 0))  # the only one
        b.row, b.col = 2, 5
        self.assertEqual(go("phone"), ("top", 2, 0))  # before the cursor, on its line
        for number, row in ((0, 0), (2, 1), (99, 2)):
            b.go_to(number)
            self.assertEqual((b.row, b.col), (row, 0))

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

        def stat(p, *a, **k):
            found = real(p, *a, **k)
            return (0, 0, 0, 0, 0, 0, 1) if str(p).endswith(".new") else found
        os.stat = stat
        try:
            with self.assertRaises(OSError):
                files.write(self.path, ["something longer"])
        finally:
            os.stat = real
        self.assertEqual(self.raw(), b"old")
        self.assertEqual(os.listdir(self.dir.name), ["a.txt"])

    def test_big_files(self):
        rnd = random.Random(7)
        for eol in ("\n", "\r\n"):
            lines = ["\u00a3" * rnd.randrange(3) + "x" * rnd.randrange(90) for _ in range(9000)]
            self.raw(eol.join(lines).encode())
            b = Buffer(files.read(self.path), self.path)
            self.assertEqual((b.lines, b.eol), (lines, eol))
            files.write(self.path, b.lines, b.eol)
            self.assertEqual(self.raw(), eol.join(lines).encode())
        for text in ("", "\n", "a", "a\n", "\n\nb", "x" * 9000, "x" * 4095 + "\r\ny", "x" * 4096 + "\n"):
            self.raw(text.encode())
            self.assertEqual(files.read(self.path), text.split("\n"))

    def test_a_file_that_does_not_fit(self):
        self.raw(b"some text\n" * 20000)
        left = [1000000]

        def mem_free():
            left[0] -= 100000
            return left[0]
        files.gc.mem_free = mem_free
        try:
            with self.assertRaises(MemoryError):
                files.read(self.path)
        finally:
            del files.gc.mem_free

    def test_refuses_what_it_would_damage(self):
        for data in (b"\0abc", b"\xff\xfe", b"ok\n" * 3000 + b"\xff\n"):
            self.raw(data)
            with self.assertRaises(ValueError):
                files.read(self.path)

    def test_paths(self):
        self.assertEqual([files.parent(p) for p in ("/a/b", "/a", "/", "/a/b/")], ["/a", "/", "/", "/a"])
        self.assertEqual([files.join(p, "x") for p in ("/", "/a")], ["/x", "/a/x"])


if __name__ == "__main__":
    unittest.main()
