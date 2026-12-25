"""python3 tests/test_app.py: the whole app on a pretend badge, keyboard and monitor."""
import os
import random
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_badge as fake  # noqa: E402
from fake_badge import Ctx, Screen, badge, key, typed  # noqa: E402
from tildatext import files, monitor  # noqa: E402
from tildatext.editor import Buffer  # noqa: E402
from tildatext.app import Menu, Prompt, TildaTextApp  # noqa: E402


def screen_words(app):
    ctx = Ctx()
    app.draw(ctx)
    return ctx.words


def pick(app, text):
    """Choose a menu line by how it starts."""
    for n in range(len(app.panel.items)):
        if app.panel.items[app.panel.at][0].startswith(text):
            key("ENTER")
            return
        key("DOWN")
    raise AssertionError("no %r in %r" % (text, [i[0] for i in app.panel.items]))


def settle(app):
    fake.now[0] += 1
    app.update(0)


class AppTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        fake.store.clear()
        Screen.made.clear()
        Screen.missing = False
        self.app = TildaTextApp()
        self.app.folder = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def content(self, name):
        with open(self.dir.name + "/" + name) as f:
            return f.read()

    def save_as(self, name):
        key("S", ctrl=True)
        typed(name + "\n")

    def test_type_save_and_open(self):
        app = self.app
        typed("Hello World!\nline 2")
        self.assertEqual(app.buffer.lines, ["Hello World!", "line 2"])
        self.assertTrue(app.buffer.modified)
        self.save_as("A.txt")
        self.assertEqual(self.content("A.txt"), "Hello World!\nline 2")
        self.assertFalse(app.buffer.modified)
        self.assertEqual(app.message, "Saved")
        key("N", ctrl=True)
        self.assertEqual((app.buffer.lines, app.panel), ([""], None))
        key("O", ctrl=True)
        pick(app, "A.txt")
        self.assertEqual(app.buffer.lines, ["Hello World!", "line 2"])
        settle(app)
        self.assertIn("Hello World!", screen_words(app))

    def test_unsaved_text_is_asked_about(self):
        app = self.app
        typed("precious")
        badge("CANCEL")
        self.assertEqual(app.panel.title, "Not saved")
        pick(app, "Cancel")
        self.assertEqual((app.minimised, app.buffer.lines), (0, ["precious"]))
        badge("CANCEL")
        pick(app, "Save")
        typed("p.txt\n")  # it had no name yet; then it leaves
        self.assertEqual((self.content("p.txt"), app.minimised), ("precious", 1))

    def test_replacing_a_file_is_asked_about(self):
        app = self.app
        typed("one")
        self.save_as("x.txt")
        key("W", ctrl=True)
        typed("two")
        self.save_as("x.txt")
        self.assertEqual(app.panel.title, "Replace it?")
        pick(app, "No")
        self.assertEqual(self.content("x.txt"), "one")
        typed("x.txt\n")
        pick(app, "Replace")
        self.assertEqual(self.content("x.txt"), "two")

    def test_failed_save_keeps_the_text(self):
        app = self.app
        typed("precious")
        key("S", ctrl=True)
        app.panel.text = "/no/such/folder/a.txt"
        key("ENTER")
        self.assertTrue(app.message.startswith("NOT saved"))
        self.assertEqual((app.buffer.lines, app.buffer.modified), (["precious"], True))

    def test_leaving_does_not_happen_after_a_failed_save(self):
        typed("precious")
        badge("CANCEL")
        pick(self.app, "Save")
        self.app.panel.text = "/no/such/folder/a.txt"
        key("ENTER")
        self.assertEqual(self.app.minimised, 0)

    def test_held_key_repeats_until_let_go(self):
        app = self.app
        typed("a" * 30)
        left = fake.Button("LEFT", "Keyboard", fake.TYPES["LEFT"])
        fake.emit(fake.Down(left))
        for n in range(100):
            fake.now[0] += 10
            app.update(0)
        fake.emit(fake.Up(left))
        col = app.buffer.col
        self.assertTrue(19 <= col <= 22, col)
        fake.now[0] += 1000
        app.update(0)
        self.assertEqual(app.buffer.col, col)

    def test_every_menu_draws(self):
        app = self.app
        for on in (False, True):
            for item in ("Settings", "Keys", "File", "Edit", "Save as", "Open"):
                key("ESCAPE")
                if item in ("Save as", "Open"):
                    pick(app, "File")
                pick(app, item)
                settle(app)
                screen_words(app)
                key("ESCAPE")
                app._close_panel()
            for size in range(3):
                app._settings()
                key("ENTER")
                key("ESCAPE")
                key("ESCAPE")
                settle(app)
                screen_words(app)
            app._switch_monitor()

    def test_undo_and_redo(self):
        app = self.app
        key("Z", ctrl=True)
        self.assertEqual(app.message, "Nothing to undo")
        typed("one two")
        key("Z", ctrl=True)
        self.assertEqual(app.buffer.lines, ["one "])
        key("Y", ctrl=True)
        self.assertEqual(app.buffer.lines, ["one two"])
        key("ESCAPE")
        pick(app, "Edit")
        pick(app, "Undo")
        self.assertEqual((app.buffer.lines, app.panel), (["one "], None))
        key("ESCAPE")
        pick(app, "Edit")
        pick(app, "Redo")
        self.assertEqual(app.buffer.lines, ["one two"])
        key("Y", ctrl=True)
        self.assertEqual(app.message, "Nothing to redo")

    def test_copy_cut_and_paste(self):
        app = self.app
        ctrl = lambda name: key(name, ctrl=True)
        app._edit(Buffer("a\nb\nc\nd"))
        ctrl("V")
        self.assertEqual(app.message, "Nothing to paste")
        ctrl("C")
        ctrl("C")
        self.assertEqual((app.clip, app.message, app.buffer.modified), (["a", "b"], "2 lines copied", False))
        for n in range(3):
            ctrl("C")
        self.assertEqual((app.clip, app.message), (["a", "b", "c", "d"], "No more lines"))
        key("DOWN")
        key("UP")
        ctrl("C")  # not straight away: starts again
        self.assertEqual(app.clip, ["a"])
        ctrl("X")
        ctrl("X")
        self.assertEqual((app.clip, app.buffer.lines), (["a", "b"], ["c", "d"]))
        key("DOWN")
        ctrl("V")
        ctrl("V")
        self.assertEqual(app.buffer.lines, ["c", "a", "b", "a", "b", "d"])
        ctrl("Z")
        self.assertEqual(app.buffer.lines, ["c", "a", "b", "d"])
        app._edit(Buffer("other"))
        ctrl("V")
        self.assertEqual(app.buffer.lines, ["a", "b", "other"])

    def test_cutting_past_the_end(self):
        app = self.app
        app._edit(Buffer("a\nb"))
        key("DOWN")
        key("X", ctrl=True)
        key("X", ctrl=True)
        self.assertEqual((app.buffer.lines, app.clip, app.message), (["a"], ["b"], "No more lines"))
        key("UP")
        key("X", ctrl=True)
        key("UP")
        key("X", ctrl=True)
        self.assertEqual((app.buffer.lines, app.clip, app.message), ([""], ["a"], "Nothing to cut"))

    def test_copying_from_the_menu(self):
        app = self.app
        app._edit(Buffer("a\nb\nc"))
        for text in ("Copy line", "Copy next line", "Paste"):
            key("ESCAPE")
            pick(app, "Edit")
            pick(app, text)
        self.assertEqual(app.buffer.lines, ["a", "b", "a", "b", "c"])
        for text in ("Cut line",):
            key("ESCAPE")
            pick(app, "Edit")
            pick(app, text)
        self.assertEqual(app.buffer.lines, ["a", "b", "b", "c"])

    def test_the_file_page(self):
        app = self.app
        key("ESCAPE")
        pick(app, "File")
        self.assertEqual([i[0] for i in app.panel.items], ["Save", "Save as", "Open", "New", "Close"])
        key("ESCAPE")
        self.assertEqual((app.panel.title, app.panel.items[app.panel.at][0]), ("TildaText", "File"))

    def test_the_edit_page(self):
        app = self.app
        app._edit(Buffer("a\nb\nc"))
        line = lambda: app.panel.items[app.panel.at][0]
        key("ESCAPE")
        pick(app, "Edit")
        self.assertIn("Go to line", screen_words(app))
        pick(app, "Cut line")
        key("ESCAPE")
        pick(app, "Edit")
        self.assertEqual(line(), "Cut next line")  # ready to go on
        key("ENTER")
        self.assertEqual((app.clip, app.buffer.lines), (["a", "b"], ["c"]))
        key("DOWN")
        key("ESCAPE")
        pick(app, "Edit")
        self.assertEqual(line(), "Undo")
        key("ESCAPE")
        self.assertEqual((app.panel.title, line()), ("TildaText", "Edit"))
        key("ESCAPE")
        self.assertIsNone(app.panel)

    def test_holding_ctrl_x_cuts_one_line(self):
        app = self.app
        app._edit(Buffer("a\nb\nc"))
        fake.emit(fake.Down(fake.Button("CTRL", "Keyboard")))
        fake.emit(fake.Down(fake.Button("X", "Keyboard")))
        for n in range(20):
            fake.now[0] += 200
            app.update(0)
        self.assertEqual(app.buffer.lines, ["b", "c"])

    def test_find_and_find_next(self):
        app = self.app
        app._edit(Buffer("cat\ndog\na Cat\nx y"))
        at = lambda: (app.buffer.row, app.buffer.col, app.message)
        key("ESCAPE")
        pick(app, "Edit")
        self.assertNotIn("Find next", [i[0] for i in app.panel.items])
        pick(app, "Find")
        typed("cat\n")
        self.assertEqual(at(), (0, 0, ""))
        key("G", ctrl=True)
        self.assertEqual(at(), (2, 2, ""))
        key("F", ctrl=True)
        self.assertIn("Enter: find cat", screen_words(app))
        key("ENTER")
        self.assertEqual(at(), (0, 0, "From the top"))
        app.message = ""
        key("ESCAPE")
        pick(app, "Edit")
        pick(app, "Find next")
        self.assertEqual(at(), (2, 2, ""))
        key("F", ctrl=True)
        typed(" y\n")  # the space counts
        self.assertEqual(at(), (3, 1, ""))
        key("G", ctrl=True)
        self.assertEqual(at(), (3, 1, "No other match"))
        key("F", ctrl=True)
        typed("bird\n")
        self.assertEqual(at(), (3, 1, "Not found"))
        self.assertFalse(app.buffer.modified)

    def test_find_next_with_nothing_to_find(self):
        key("G", ctrl=True)
        self.assertEqual(self.app.panel.title, "Find")
        key("ENTER")
        self.assertIsNone(self.app.panel)

    def test_go_to_line(self):
        app = self.app
        app._edit(Buffer("\n".join("line %d" % n for n in range(1, 201))))
        key("L", ctrl=True)
        self.assertIn("Line, 1 to 200", screen_words(app))
        typed("x\n")
        self.assertEqual((app.message, app.buffer.row), ("Type a number", 0))
        key("BACKSPACE")
        typed("150\n")
        self.assertEqual((app.panel, app.buffer.row), (None, 149))
        settle(app)
        self.assertIn("line 150", screen_words(app))
        key("ESCAPE")
        pick(app, "Edit")
        pick(app, "Go to line")
        typed("999\n")
        self.assertEqual(app.buffer.row, 199)

    def test_tab_finishes_words(self):
        app = self.app
        app._edit(Buffer("speed_x = 1\nspeed_y = 2\nwhi", "a.py"))
        app.buffer.last()
        key("TAB")
        self.assertEqual(app.buffer.lines[2], "while")
        typed(" ")
        key("TAB")  # after a space: indents, as before
        self.assertEqual(app.buffer.lines[2], "while   ")
        typed("sp")
        key("TAB")
        self.assertEqual(app.buffer.lines[2], "while   speed_")
        key("TAB")
        self.assertEqual([i[0] for i in app.panel.items], ["speed_x", "speed_y"])
        self.assertIn("speed_y", screen_words(app))
        key("ESCAPE")
        self.assertEqual((app.panel, app.buffer.lines[2]), (None, "while   speed_"))
        key("TAB")
        pick(app, "speed_y")
        self.assertEqual((app.panel, app.buffer.lines[2]), (None, "while   speed_y"))
        key("TAB")
        self.assertEqual((app.message, app.buffer.lines[2]), ("Nothing to add", "while   speed_y"))
        key("ESCAPE")
        pick(app, "Edit")
        self.assertIn("Complete word", [i[0] for i in app.panel.items])
        key("ESCAPE")
        key("ESCAPE")
        app._edit(Buffer("whi", "a.txt"))
        app.buffer.last()
        key("TAB")
        self.assertEqual(app.buffer.lines, ["whi "])

    def test_tab_knows_the_last_run(self):
        app = self.app
        self.write_and_run("import time\nclass A:\n    colour = 1\nmine = A()\n")
        key("ESCAPE")
        app.buffer.last()
        typed("mine.c")
        key("TAB")
        self.assertEqual(app.buffer.lines[-1], "mine.colour")
        app.buffer.newline()
        typed("time.monoto")
        key("TAB")
        self.assertTrue(app.buffer.lines[-1].startswith("time.monotonic"))

    def test_tab_in_the_console(self):
        app = self.app
        self.write_and_run("apple = 1\napricot = 2")
        key("K", ctrl=True)
        typed("ap")
        key("TAB")
        self.assertEqual([i[0] for i in app.panel.items], ["apple", "apricot"])
        pick(app, "apricot")
        self.assertIs(app.panel, app.console)
        self.assertEqual(app.panel.typed, "apricot")
        self.assertEqual(self.console("")[-3:], [">>> apricot", "2", ">>>  "])
        typed("if apple:\n")
        key("TAB")
        self.assertTrue(app.panel.typed.endswith("\n        "))

    # ---- running ---------------------------------------------------------

    def finish(self):
        """Let the program's thread get to its end or to input(). The clock here only moves
        when told to."""
        p = self.app.program
        for n in range(400):
            if not p or not p.running() or p.asking:
                break
            time.sleep(0.005)
            fake.now[0] += 5
        fake.now[0] += 300
        self.app.update(0)

    def write_and_run(self, text, name="p.py"):
        app = self.app
        app._edit(Buffer(text))
        app.buffer.modified = True
        key("R", ctrl=True)
        typed(name + "\n")
        self.finish()

    def test_run_saves_first_and_shows_the_output(self):
        app = self.app
        self.write_and_run("print('hello')\nprint(6 * 7)")
        self.assertEqual(self.content("p.py"), "print('hello')\nprint(6 * 7)")
        words = screen_words(app)
        for word in ("p.py finished", "hello", "42", "Escape: back"):
            self.assertIn(word, words)
        key("ESCAPE")
        self.assertIsNone(app.panel)
        key("ESCAPE")
        pick(app, "Output")
        self.assertIn("42", screen_words(app))

    def test_enter_goes_to_the_line_of_an_error(self):
        app = self.app
        self.write_and_run("x = 0\nif True:\n    print(1 / x)\n")
        self.assertIn("Enter: line 3", screen_words(app))
        key("ENTER")
        self.assertEqual((app.panel, app.buffer.row, app.buffer.col), (None, 2, 4))

    def test_error_in_a_file_no_longer_open(self):
        app = self.app
        self.write_and_run("1 / 0")
        key("ESCAPE")
        app._edit(Buffer("other"))
        app.show_output()
        key("ENTER")
        self.assertEqual((app.panel, app.buffer.lines, len(app.opened)), (None, ["1 / 0"], 2))

    def test_input_and_scrolling(self):
        app = self.app
        self.write_and_run("n = int(input('How many? '))\nfor i in range(n): print('row', i)")
        typed("450")
        key("BACKSPACE")
        settle(app)
        self.assertIn("How many? 45 ", screen_words(app))
        key("ENTER")
        app.program.asking = False
        self.finish()
        self.assertIn("row 44", screen_words(app))
        for n in range(20):
            key("TRIANGLE")
        words = screen_words(app)
        self.assertIn("How many? 45", words)
        self.assertNotIn("row 44", words)
        key("CROSS")
        self.assertIn("row 8", screen_words(app))

    def test_stopping(self):
        app = self.app
        self.write_and_run("input('wait')")
        self.assertTrue(app.program.running())
        app.show_output()
        key("R", ctrl=True)
        self.assertEqual(app.message, "Still running")
        key("ESCAPE")
        app.program.asking = False
        self.finish()
        self.assertEqual(app.program.state, "stopped")
        self.assertIsNotNone(app.panel)
        key("ESCAPE")
        self.assertIsNone(app.panel)

    def test_a_program_that_cannot_be_stopped(self):
        app, flag = self.app, self.dir.name + "/flag"
        app._edit(Buffer("import os\nwhile not os.path.exists(%r): pass" % flag))
        key("R", ctrl=True)
        typed("p.py\n")
        key("ESCAPE")
        self.assertIn("Stopping..", screen_words(app))
        key("ESCAPE")
        self.assertEqual((app.panel, app.message), (None, "Still running"))
        typed("x")  # the editor still works
        self.assertEqual(app.buffer.lines[0], "ximport os")
        open(flag, "w").close()
        self.finish()
        self.assertFalse(app.program.running())

    def test_only_python_runs(self):
        self.write_and_run("hello", "a.txt")
        self.assertEqual((self.app.message, self.app.program), ("Only .py files run", None))

    def test_a_held_button_does_not_go_on_to_the_next_page(self):
        app = self.app
        self.write_and_run("1 / 0")
        key("ESCAPE")
        app.program = None
        app._menu()
        down = lambda: fake.emit(fake.Down(fake.Button("C", "Frontboard", fake.TYPES["CONFIRM"])))
        down()
        self.finish()
        self.assertTrue(app.panel.full)
        for n in range(8):  # the badge repeats it
            fake.now[0] += 200
            down()
        self.assertTrue(app.panel.full)
        fake.emit(fake.Up(fake.Button("C", "Frontboard", fake.TYPES["CONFIRM"])))
        down()
        self.assertEqual((app.panel, app.buffer.row), (None, 0))

    def test_output_on_the_monitor(self):
        app = self.app
        app._switch_monitor()
        self.write_and_run("for i in range(100): print('line', i, 'x' * 100 if i == 98 else '')\n1/0")
        self.check(app)
        words = [Screen.made[-1].text(i) for i in range(30)]
        self.assertEqual(words[0], " p.py error")
        self.assertTrue(words[28].startswith("ZeroDivisionError"), words)
        self.assertEqual(words[29], " Enter: line 2")
        self.assertIn("p.py error", screen_words(app))
        key("ESCAPE")
        settle(app)
        self.check(app)

    APP = """import app
print('loading')
class Mine(app.App):
    def draw(self, ctx):
        1 / 0
__app_export__ = Mine
"""

    def test_a_badge_app_that_crashes(self):
        app = self.app
        app._switch_monitor()
        self.write_and_run(self.APP)
        mine = fake.started[-1]
        self.assertFalse(Screen.made[-1].open)  # the app's picture goes there
        with self.assertRaises(ZeroDivisionError):  # the badge must see it too
            mine.draw(None)
        fake.emit(fake.Stop(mine))  # as the badge does
        self.assertTrue(Screen.made[-1].open)
        self.assertEqual((app.program.state, app.program.line), ("error", 5))
        key("ENTER")
        self.assertEqual(app.buffer.row, 4)

    def test_leaving_a_badge_app_stops_it(self):
        app = self.app
        self.write_and_run(self.APP.replace("print('loading')", ""))
        mine = fake.started[-1]
        mine.minimise()
        self.assertEqual((app.program.state, app.program.app, app.panel, app.message),
                         ("finished", None, None, "App closed"))
        key("R", ctrl=True)
        self.assertIsNot(fake.started[-1], mine)

    def test_a_badge_app_that_does_not_start(self):
        app = self.app
        before = len(fake.started)
        self.write_and_run("import app\n1 / 0\n__app_export__ = 1")
        self.assertEqual((len(fake.started), app.program.line, app.program.state), (before, 2, "error"))
        self.assertIn("Enter: line 2", screen_words(app))

    def console(self, *texts):
        """Type lines, each with Enter. Returns the text of the screen's lines."""
        for text in texts:
            typed(text + "\n")
            self.finish()
        self.app.changed = True
        return [t for t, _ in self.app.panel.rows(80, 28)[0]]

    def test_console_after_a_run(self):
        app = self.app
        self.write_and_run("total = 42\nprint('ran')")
        key("K", ctrl=True)
        self.assertEqual(self.console("total + 1"), ["ran", ">>> total + 1", "43", ">>>  "])
        self.assertIn("Console: p.py", screen_words(app))
        key("ESCAPE")
        self.assertIsNone(app.panel)
        key("ESCAPE")
        pick(app, "Console")
        self.assertEqual(self.console("_"), ["ran", ">>> total + 1", "43", ">>> _", "43", ">>>  "])
        key("R", ctrl=True)
        self.finish()
        key("K", ctrl=True)
        self.assertIn("NameError", " ".join(self.console("_")))

    def test_console_blocks_and_indents(self):
        app = self.app
        key("K", ctrl=True)
        self.assertEqual(app.panel.title(), "Console")
        typed("for i in (1, 2):\n")
        self.assertEqual(app.panel.typed, "for i in (1, 2):\n    ")
        typed("if i > 1:\nprint(i * 5)\n")
        self.assertTrue(app.panel.typed.endswith("print(i * 5)\n        "))
        key("BACKSPACE")
        self.assertTrue(app.panel.typed.endswith("print(i * 5)\n    "))
        self.assertEqual(self.console(""), [">>> for i in (1, 2):", "...     if i > 1:", "...         print(i * 5)",
                                            "10", ">>>  "])
        self.assertEqual(self.console("sum((1,", "2))")[-4:], [">>> sum((1,", "... 2))", "3", ">>>  "])

    def test_console_history_and_moving(self):
        app = self.app
        key("K", ctrl=True)
        page = app.panel
        self.console("a = 1", "if a:", "a = 2", "")
        typed("dra")
        key("UP")
        self.assertEqual(page.typed, "if a:\n    a = 2")  # the whole block
        key("UP")
        self.assertEqual((page.typed, page.at), ("if a:\n    a = 2", 5))  # within it first
        key("UP")
        self.assertEqual(page.typed, "a = 1")
        key("UP")
        self.assertEqual(page.typed, "a = 1")
        for n in range(2):
            key("DOWN")
        self.assertEqual(page.typed, "dra")
        for n in range(9):
            key("LEFT")
        typed("x")
        key("RIGHT")
        key("BACKSPACE", shift=True)
        self.assertEqual(page.typed, "xda")
        key("RIGHT", shift=True)
        key("BACKSPACE")
        self.assertEqual(page.typed, "xd")
        settle(app)
        self.assertEqual(page.rows(20, 8)[1][1], 6)

    def test_console_shows_the_cursor_in_a_long_entry(self):
        app = self.app
        key("K", ctrl=True)
        page = app.panel
        page._type("x" * 400)
        self.assertEqual(page.rows(20, 8)[1], (7, 4))
        page.at = 0
        shown, cursor = page.rows(20, 8)
        self.assertEqual((shown[cursor[0]][0][:5], cursor[1]), (">>> x", 4))
        for size in (15, 20, 26, 80):
            for n in range(0, 100):
                page._type("y" * n)
                shown, cursor = page.rows(size, 6)
                self.assertTrue(cursor and cursor[1] <= len(shown[cursor[0]][0]) - 1, (size, n))

    def test_console_with_a_badge_apps_classes(self):
        app = self.app
        self.write_and_run(self.APP)
        fake.started[-1].minimise()
        key("K", ctrl=True)
        words = self.console("Mine.__name__")
        self.assertEqual(words, ["loading", ">>> Mine.__name__", "'Mine'", ">>>  "])

    def test_clearing_the_console(self):
        app = self.app
        self.write_and_run("x = 1")
        key("ESCAPE")
        app._menu()
        pick(app, "Clear console")
        self.assertEqual((app.program, app.message), (None, "Console cleared"))
        app._menu()
        self.assertFalse([i for i in app.panel.items if i[0] in ("Clear console", "Output")])

    def test_ctrl_letters_are_not_typed_in_a_prompt(self):
        key("L", ctrl=True)
        key("C", ctrl=True)
        self.assertEqual(self.app.panel.text, "")

    def test_cursor_in_a_prompt(self):
        app = self.app
        key("DIAMOND", shift=True)
        typed("/ab.py")
        page = app.panel
        for _ in range(3):
            key("LEFT")
        self.assertEqual((page.text, page.at), ("/ab.py", 3))  # it moves, and deletes nothing
        typed("c")
        self.assertEqual(page.text, "/abc.py")
        key("BACKSPACE")
        key("BACKSPACE")
        self.assertEqual((page.text, page.at), ("/a.py", 2))
        key("BACKSPACE", shift=True)  # forwards
        self.assertEqual((page.text, page.at), ("/apy", 2))
        key("LEFT", shift=True)
        key("LEFT")
        key("BACKSPACE")
        self.assertEqual((page.text, page.at), ("/apy", 0))
        key("RIGHT", shift=True)
        key("RIGHT")
        key("BACKSPACE", shift=True)
        self.assertEqual((page.text, page.at), ("/apy", 4))

    def test_long_line_in_a_prompt(self):
        page = Prompt("Save as", "0123456789abcdef", None)
        self.assertEqual(page.shown(4, 9)[::2], (["89abcdef", "", "Enter: OK", "Escape: back"], 8))
        for _ in range(8):
            page.key("LEFT")
        self.assertEqual((page.shown(4, 9)[0][0], page.shown(4, 9)[2]), ("89abcdef", 0))
        page.key("LEFT")
        self.assertEqual((page.shown(4, 9)[0][0], page.shown(4, 9)[2]), ("789abcde", 0))
        self.assertEqual((page.shown(4, 40)[0][0], page.shown(4, 40)[2]), ("0123456789abcdef", 7))
        self.assertEqual(page.shown(4, 9)[2], 0)  # the other screen left this one alone
        page.key("END")
        self.assertEqual(page.shown(4, 9)[2], 8)

    def test_shape_keys(self):
        app = self.app
        self.write_and_run("print('ran')\ncat = 1")
        key("SQUARE")  # the page's own key goes back
        self.assertIsNone(app.panel)
        key("CIRCLE")
        self.assertEqual(self.console("cat")[-3:], [">>> cat", "1", ">>>  "])
        key("SQUARE", shift=True)
        self.assertIn("p.py finished", screen_words(app))
        key("CIRCLE")
        self.assertIs(app.panel, app.console)
        old = app.program
        key("SQUARE")
        self.finish()
        self.assertIsNot(app.program, old)
        self.assertEqual(app.panel.title(), "p.py finished")
        key("SQUARE", shift=True)
        self.assertIsNone(app.panel)
        key("CIRCLE")
        key("CIRCLE")
        self.assertIsNone(app.panel)
        key("DIAMOND")  # nothing to find yet
        typed("cat\n")
        self.assertEqual(app.buffer.row, 1)
        key("DIAMOND")
        self.assertEqual(app.message, "No other match")
        key("DIAMOND", shift=True)
        self.assertEqual(app.panel.title, "Find")
        key("SQUARE")  # not in a prompt
        self.assertEqual((app.panel.title, app.panel.text), ("Find", ""))
        key("ESCAPE")
        key("TRIANGLE", shift=True)
        self.assertEqual(app.buffer.row, 0)
        key("CROSS", shift=True)
        self.assertEqual((app.buffer.row, app.buffer.col), (1, 7))
        typed("0")
        key("CLOUD")
        self.assertEqual(self.content("p.py"), "print('ran')\ncat = 10")
        key("CLOUD", shift=True)
        self.assertFalse(app.panel.full)
        self.assertIn("p.py", [i[0] for i in app.panel.items])

    def test_fn_with_a_shape_only_sets_the_lights(self):
        app = self.app
        app._edit(Buffer("\n".join("abcdefghijklmnopq")))
        app.buffer.path = self.dir.name + "/x.py"
        fake.emit(fake.Down(fake.Button("FN", "Keyboard")))
        for name in ("SQUARE", "CIRCLE", "CLOUD", "DIAMOND", "CROSS"):
            key(name)
        self.assertEqual((app.panel, app.program, app.buffer.row, app.message), (None, None, 0, ""))
        fake.emit(fake.Up(fake.Button("FN", "Keyboard")))
        key("CIRCLE")
        self.assertIsNotNone(app.panel)

    def test_fn_keys_that_set_the_lights_do_nothing_here(self):
        app = self.app
        app._edit(Buffer("ab\ncd"))
        fake.emit(fake.Down(fake.Button("FN", "Keyboard")))
        for name in ("SPACE", "ESCAPE", "RIGHT", "DOWN", "SOLDERPARTY"):
            key(name)
        self.assertEqual((app.panel, app.buffer.lines, app.buffer.row, app.buffer.col), (None, ["ab", "cd"], 0, 0))
        fake.emit(fake.Up(fake.Button("FN", "Keyboard")))
        key("SPACE")
        self.assertEqual(app.buffer.lines[0], " ab")

    def test_usb_keyboard_keys(self):
        app = self.app
        app._edit(Buffer("abc\n" * 40))
        key("END")
        self.assertEqual(app.buffer.col, 3)
        key("HOME")
        key("DELETE")
        self.assertEqual(app.buffer.lines[0], "bc")
        key("PAGEDOWN")
        row = app.buffer.row
        self.assertGreater(row, 3)
        fake.emit(fake.Down(fake.Button("PAGEUP", "Keyboard")))
        self.assertEqual((app.buffer.row, app.held[0]), (0, "TRIANGLE"))
        fake.emit(fake.Up(fake.Button("PAGEUP", "Keyboard")))
        self.assertIsNone(app.held)

    def pointing(self, row, col):
        """Move the mouse to a character of the monitor."""
        app = self.app
        fake.emit(fake.Mouse(-5000, -5000))
        fake.emit(fake.Mouse(col * 16 + 5, row * 32 + 5))
        settle(app)
        self.assertEqual(app.monitor.pointed, (row, col))

    def seen(self):
        """The cells on the monitor that aren't the text, its bars and its menus."""
        app, screen = self.app, Screen.made[-1]
        while app.monitor.pump():
            pass
        found = []
        for i in range(30):
            want = monitor.build(app.monitor.want[i])
            found += [(i, c) for c in range(80) if screen.grid[i][c * 2:c * 2 + 2] != want[c * 2:c * 2 + 2]]
            self.assertEqual(screen.grid[i][::2], want[::2])  # only the colour differs
        return found

    def test_no_pointer_on_the_badge(self):
        app = self.app
        fake.emit(fake.Mouse(50, 50))
        settle(app)
        self.assertIsNone(app.mouse_x)
        app._edit(Buffer("abc\n" * 40))
        fake.click()
        self.assertEqual((app.buffer.row, app.panel), (0, None))

    def test_pointer_on_the_monitor(self):
        app = self.app
        app._edit(Buffer("".join("line %d of it\n" % n for n in range(200))))
        app._switch_monitor()
        settle(app)
        self.assertEqual(self.seen(), [])
        screen = Screen.made[-1]
        self.pointing(5, 10)
        self.assertEqual(self.seen(), [(5, 10)])
        before = screen.sent
        fake.emit(fake.Mouse(16, 0))
        settle(app)
        self.assertEqual((self.seen(), screen.sent - before), ([(5, 11)], 4))
        for dx, dy, at in ((-9999, -9999, (0, 0)), (9999, 9999, (29, 79))):
            fake.emit(fake.Mouse(dx, dy))
            settle(app)
            self.assertEqual(self.seen(), [at])
        self.pointing(12, 6)
        rnd = random.Random(2)
        for n in range(300):  # the text scrolls and changes under it
            app._do_key(rnd.choice(("DOWN", "DOWN", "UP", "CROSS", "TRIANGLE", "x", "ENTER", "BACKSPACE")))
            settle(app)
            fake.emit(fake.Mouse(rnd.randrange(-40, 41), rnd.randrange(-40, 41)))
            settle(app)
            self.assertEqual(self.seen(), [app.monitor.pointer])
        key("X")
        settle(app)
        self.assertEqual(self.seen(), [])  # typing hides it
        fake.emit(fake.Mouse(1, 0))
        settle(app)
        self.assertEqual(len(self.seen()), 1)
        self.assertNotEqual(screen.moves, 0)

    def test_click_in_the_text(self):
        app = self.app
        app._edit(Buffer("one two\nthree\n\nx", "/a.py"))
        app._switch_monitor()
        settle(app)
        b, g = app.buffer, app.gutter
        for row, col, want in ((1, g + 4, (0, 4)), (2, g + 30, (1, 5)), (2, 0, (1, 0)), (3, g + 9, (2, 0)),
                               (20, 40, (3, 1))):
            self.pointing(row, col)
            fake.click()
            self.assertEqual((b.row, b.col), want)
            settle(app)
        self.pointing(0, 5)
        fake.click()  # the title: nothing
        self.assertEqual((b.row, app.panel), (3, None))
        self.pointing(29, 5)
        fake.click()
        self.assertIsNotNone(app.panel)  # "Escape: menu"

    def test_click_in_wrapped_and_long_lines(self):
        app = self.app
        app._edit(Buffer("word " * 40, "/a.txt"))
        app._switch_monitor()
        settle(app)
        for row in (1, 2, 3):
            for col in (0, 30, 79):
                self.pointing(row, col)
                fake.click()
                settle(app)
                at = Screen.made[-1].at
                self.assertEqual(at[0], row)
                self.assertTrue(at[1] == col or at[1] < col and col == 79 or row == 3, (at, row, col))
        app._edit(Buffer("y" * 300, "/a.py"))
        settle(app)
        key("END")
        settle(app)
        left = app.view.left
        self.pointing(1, app.gutter + 3)
        fake.click()
        self.assertEqual(app.buffer.col, left + 3)

    def drag(self, *places):
        """Press at the first (row, column) of the monitor and let go at the last."""
        app = self.app
        self.pointing(*places[0])
        fake.hold(True)
        for (row, col), (to, x) in zip(places, places[1:]):
            fake.emit(fake.Mouse((x - col) * 16, (to - row) * 32, 1))
            settle(app)
        fake.emit(fake.Mouse())
        fake.hold(False)
        settle(app)

    def start(self, text, path="/a.py"):
        app = self.app
        app._edit(Buffer(text, path))
        app._switch_monitor()
        settle(app)
        return app.buffer, app.gutter

    def picked_out(self):
        """The characters shown as selected, row by row."""
        while self.app.monitor.pump():
            pass
        self.app.monitor._lift()
        out = []
        for row in Screen.made[-1].grid[1:29]:
            text = "".join(chr(row[c]) for c in range(0, 160, 2) if row[c + 1] == monitor.SELECTED)
            if text:
                out.append(text)
        return out

    def test_drag_selects(self):
        app = self.app
        b, g = self.start("one two\n\nthree four\nfive")
        self.drag((1, g + 4), (1, g + 6))
        self.assertEqual((b.selected(), self.picked_out()), (["tw"], ["tw"]))
        self.assertIn("2 characters selected", Screen.made[-1].text(29))
        self.drag((3, g + 5), (2, g + 1), (1, g + 4))  # backwards
        self.assertEqual((b.selected(), (b.row, b.col)), (["two", "", "three"], (0, 4)))
        self.assertEqual(self.picked_out(), ["two ", " ", "three"])  # the ends of lines show
        self.assertIn("Lines 1 to 3 selected", Screen.made[-1].text(29))
        self.assertIsNone(app.drag)
        fake.emit(fake.Mouse(100, 100))  # let go: moving on selects no more
        settle(app)
        self.assertEqual(b.selected(), ["two", "", "three"])
        self.pointing(4, g + 1)
        fake.click()
        settle(app)
        self.assertEqual((b.selection(), self.picked_out()), (None, []))

    def test_double_click_selects_a_word(self):
        app = self.app
        b, g = self.start("one two_2(x)\n\nthree")

        def clicks(row, col, wait=100, move=0, then=None):
            fake.now[0] += 1000
            self.pointing(row, col)
            fake.click()
            if then:
                then()
            fake.now[0] += wait
            fake.emit(fake.Mouse(move, 0))
            fake.hold(True)
            fake.emit(fake.Mouse(20, 0, 1))  # it moves a little while down
            fake.emit(fake.Mouse())
            fake.hold(False)
            settle(app)
            return b.selection() and b.selected()
        self.assertEqual(clicks(1, g + 5), ["two_2"])
        self.assertEqual(self.picked_out(), ["two_2"])
        self.assertEqual(clicks(1, g + 5, move=16), ["two_2"])
        self.assertNotEqual(clicks(1, g + 5, wait=600), ["two_2"])      # too slow
        self.assertNotEqual(clicks(1, g + 1, move=80), ["two_2"])       # somewhere else
        self.assertNotEqual(clicks(1, g + 5, then=lambda: key("LEFT")), ["two_2"])
        self.assertIsNone(clicks(2, g + 3))   # an empty line
        self.assertIsNone(clicks(1, g + 40))  # past the end
        self.assertEqual(clicks(3, g + 2), ["three"])
        fake.click()  # a third is a click
        self.assertIsNone(b.selection())
        clicks(3, g + 2)
        key("x")
        self.assertEqual(b.lines[2], "x")

    def test_a_click_that_hardly_moves_selects_nothing(self):
        app = self.app
        b, g = self.start("one two")
        self.pointing(1, g + 2)
        fake.hold(True)
        fake.emit(fake.Mouse(1, 0, 1))
        fake.hold(False)
        key("RIGHT")
        key("RIGHT")
        self.assertIsNone(b.selection())

    def test_keys_with_a_selection(self):
        for name, shift, lines, at in (("x", False, ["ox", "  hree"], (0, 2)), ("BACKSPACE", False, None, (0, 1)),
                                       ("DELETE", False, None, (0, 1)), ("LEFT", False, 0, (0, 1)),
                                       ("RIGHT", False, 0, (1, 3)), ("HOME", False, 0, (1, 2)),
                                       ("ENTER", False, ["o", "hree"], (1, 0)),
                                       ("TAB", False, ["    one", "      three"], (1, 11)),
                                       ("TAB", True, ["one", "three"], (1, 5))):
            b, g = self.start("one\n  three")
            self.drag((1, g + 1), (2, g + 3))
            key(name.upper(), shift=shift)
            if name == "x":
                lines = ["oxhree"]
            elif lines is None:
                lines = ["ohree"]
            self.assertEqual((b.lines, (b.row, b.col)), (lines or ["one", "  three"], at), name)
            if name != "TAB":
                self.assertIsNone(b.selection(), name)
            if lines != 0:
                key("Z", ctrl=True)
                self.assertEqual(b.lines, ["one", "  three"])
            self.app._switch_monitor()

    def test_copy_cut_and_paste_a_selection(self):
        app = self.app
        b, g = self.start("one two\nthree")
        self.drag((1, g), (1, g + 3))
        key("C", ctrl=True)
        self.assertEqual((app.message, b.selected()), ("3 characters copied", ["one"]))
        key("END")
        key("V", ctrl=True)
        self.assertEqual((b.lines, app.message), (["one twoone", "three"], "3 characters pasted"))
        self.drag((1, g + 3), (2, g + 2))
        key("X", ctrl=True)
        self.assertEqual((b.lines, app.message), (["oneree"], "2 lines cut"))
        key("V", ctrl=True)
        self.assertEqual(b.lines, ["one twoone", "three"])
        self.drag((1, g), (1, g + 3))
        key("V", ctrl=True)  # in place of what is selected
        self.assertEqual(b.lines, [" twoone", "th twoone", "three"])
        key("C", ctrl=True)  # none selected: whole lines, as before
        self.assertEqual((app.clip, app.message), (["th twoone"], "1 line copied"))
        self.drag((1, g), (1, g + 4))
        key("V", ctrl=True)
        self.assertEqual(b.lines, ["th twoone", "one", "th twoone", "three"])
        self.drag((1, g), (1, g + 2))
        app._menu()
        pick(app, "Edit")
        pick(app, "Cut selection")
        self.assertEqual((b.lines[0], app.clip), (" twoone", ["th"]))

    def test_dragging_past_the_edge_scrolls(self):
        app = self.app
        b, g = self.start("".join("line %d\n" % n for n in range(100)))
        self.pointing(10, g + 2)
        fake.hold(True)
        fake.emit(fake.Mouse(0, 5000, 1))
        for _ in range(200):
            fake.now[0] += 80
            settle(app)
            if b.row == 100:
                break
        self.assertEqual((b.selection(), len(self.picked_out())), (((9, 2), (100, 0)), 27))
        self.check(app, pointer=True)
        fake.emit(fake.Mouse(0, -5000, 1))
        for _ in range(200):
            fake.now[0] += 80
            settle(app)
            if b.row == 0:
                break
        self.assertEqual(b.selection(), ((0, 2), (9, 2)))
        fake.hold(False)
        app._edit(Buffer("z" * 300, "/a.py"))
        settle(app)
        self.pointing(1, 20)
        fake.hold(True)
        fake.emit(fake.Mouse(5000, 0, 1))
        for _ in range(200):
            fake.now[0] += 80
            settle(app)
        self.assertEqual(b is not app.buffer and app.buffer.col, 300)
        fake.emit(fake.Mouse(-5000, 0, 1))
        for _ in range(200):
            fake.now[0] += 80
            settle(app)
        self.assertEqual((app.buffer.col, app.view.left), (0, 0))
        fake.hold(False)

    def test_selecting_wrapped_text(self):
        b, g = self.start("word " * 40, "/a.txt")
        self.drag((1, 75), (2, 9))
        self.assertEqual(b.selected(), ["word " + "word word"])
        self.assertEqual("".join(self.picked_out()), "word word word")

    def test_random_selecting_shows_right(self):
        rnd = random.Random(6)
        app = self.app
        for path in ("/a.py", "/a.txt"):
            self.start("\n".join("word " * rnd.randrange(30) + "end" for _ in range(60)), path)
            for n in range(150):
                self.drag(*[(rnd.randrange(1, 29), rnd.randrange(80)) for _ in range(3)])
                if rnd.random() < 0.7:
                    app._do_key(rnd.choice(("x", "BACKSPACE", "TAB", "ENTER", "DOWN", "UP", "CROSS", "TRIANGLE")))
                    settle(app)
                b, view = app.buffer, app.view
                shown = view.shown()[0]
                selection = b.selection()
                want = []
                for line, start, end in shown:
                    text = b.lines[line] + " "
                    row = "".join(c for i, c in enumerate(text) if selection and start <= i < start + view.cols
                                  and (i < end or end >= len(text) - 1) and selection[0] <= (line, i) < selection[1])
                    if row:
                        want.append(row)
                self.assertEqual(self.picked_out(), want)
                self.check(app, pointer=True)
            app._switch_monitor()

    def test_leaving_the_monitor_keeps_the_selection(self):
        app = self.app
        b, g = self.start("one two")
        self.drag((1, g), (1, g + 3))
        app._switch_monitor()
        self.assertEqual(b.selected(), ["one"])
        self.assertIn("3 characters", screen_words(app))

    def test_shift_and_arrows_select(self):
        app = self.app
        for on_monitor in (False, True):
            app._edit(Buffer("  one two\nab\nthree four", "/a.py"))
            if on_monitor:
                app._switch_monitor()
            b = app.buffer
            for name, at, picked in (("RIGHT", (0, 1), [" "]), ("RIGHT", (0, 2), ["  "]), ("LEFT", (0, 1), [" "]),
                                     ("LEFT", (0, 0), None), ("END", (0, 9), ["  one two"]),
                                     ("DOWN", (1, 2), ["  one two", "ab"]),
                                     ("DOWN", (2, 9), ["  one two", "ab", "three fou"]),  # keeps its column
                                     ("UP", (1, 2), ["  one two", "ab"]), ("RIGHT", (2, 0), ["  one two", "ab", ""])):
                key(name, shift=True)
                settle(app)
                self.assertEqual((b.row, b.col), at, name)
                self.assertEqual(b.selected() if picked else b.selection(), picked, name)
                screen_words(app)
            self.assertEqual(app._status(), "Lines 1 to 2 selected")
            if on_monitor:
                self.assertEqual(self.picked_out(), ["  one two ", "ab "])
            key("RIGHT")
            self.assertEqual((b.selection(), (b.row, b.col)), (None, (2, 0)))
            key("RIGHT")
            key("RIGHT")
            key("LEFT", shift=True)  # backwards
            key("LEFT", shift=True)
            key("x")
            self.assertEqual(b.lines[2], "xree four")

    def test_shift_and_a_held_arrow_goes_on(self):
        app = self.app
        app._edit(Buffer("abcdefgh"))
        kbd = lambda n: fake.Button(n, "Keyboard", fake.TYPES.get(fake.PARENTS.get(n)))
        for n in ("LSHIFT", "SHIFT", "RIGHT"):
            fake.emit(fake.Down(kbd(n)))
        for _ in range(3):
            fake.now[0] += 500
            app.update(0)
        self.assertEqual(app.buffer.selected(), ["abcd"])
        for n in ("RIGHT", "SHIFT", "LSHIFT"):
            fake.emit(fake.Up(kbd(n)))

    def test_logo_and_shift_select_to_the_ends_of_the_line(self):
        app = self.app
        app._edit(Buffer("one two"))
        logo = fake.Button("SOLDERPARTY", "Keyboard")
        fake.emit(fake.Down(logo))
        key("RIGHT", shift=True)
        self.assertEqual(app.buffer.selected(), ["one two"])
        key("RIGHT")
        self.assertIsNone(app.buffer.selection())
        fake.emit(fake.Up(logo))

    def test_click_in_a_menu(self):
        app = self.app
        app._edit(Buffer("abc"))
        app._switch_monitor()
        got = []
        menu = Menu("Pick", [("item %d" % n, lambda n=n: got.append(n)) for n in range(30)], None, 25)
        app.panel = menu
        app.changed = True
        settle(app)
        top, left, wide, lines = app.monitor.box
        self.assertEqual(lines, 20)
        self.pointing(top + 3, left + 4)
        self.assertIn("item %d" % (menu.top + 3), Screen.made[-1].text(top + 3))
        first = menu.top + 3
        fake.click()
        self.assertEqual(got, [first])
        fake.click()  # before the screen shows what the first did
        self.assertEqual(got, [first])
        settle(app)
        self.assertEqual(self.seen(), [(top + 3, left + 4)])  # on the picked line too
        self.pointing(top - 2, left + 4)
        fake.click()  # its title
        self.assertIs(app.panel, menu)
        self.pointing(top, left - 2)
        fake.click()
        self.assertIsNone(app.panel)

    def test_a_file_too_big_for_the_memory(self):
        app = self.app
        real, tries = files.read, []

        def read(path):
            tries.append(app.buffer.path)
            if len(tries) <= fails:
                raise MemoryError
            return real(path)
        for name in ("a", "b"):
            with open(self.dir.name + "/" + name, "w") as f:
                f.write(name)
        files.read = read
        try:
            fails = 1
            for lines, says in (([""], "Too big for the memory"), (["a"], "No room: close a file")):
                del tries[:]
                app._edit(Buffer("\n".join(lines)))
                app._load(self.dir.name + "/b")
                self.assertEqual((app.message, app.buffer.lines, len(app.opened)), (says, lines, 1))
            app._load(self.dir.name + "/b")  # there is room now
            self.assertEqual((app.buffer.lines, len(app.opened)), (["b"], 2))
        finally:
            files.read = real

    def three(self):
        """Three files open, c.txt in front."""
        for name in "abc":
            with open("%s/%s.txt" % (self.dir.name, name), "w") as f:
                f.write("\n".join(name + str(i) for i in range(50)))
            self.app._load("%s/%s.txt" % (self.dir.name, name))
        return self.app

    def names(self):
        return [view.buffer.name() for view in self.app.opened]

    def test_several_files(self):
        app = self.three()
        self.assertEqual((self.names(), app._title()), (["a.txt", "b.txt", "c.txt"], "3/3 c.txt"))
        key("TAB", ctrl=True)  # round to the first
        typed("new ")
        for _ in range(20):
            key("DOWN")
        key("RIGHT", shift=True)
        settle(app)
        top, place = app.view.top, (app.buffer.row, app.buffer.col, app.buffer.anchor)
        self.assertTrue(top[0])
        key("TAB", ctrl=True)
        self.assertEqual((app._title(), app.buffer.row), ("2/3 b.txt", 0))
        key("Z", ctrl=True)
        self.assertEqual(app.message, "Nothing to undo")  # each has its own
        fake.emit(fake.Down(fake.Button("SOLDERPARTY", "Keyboard")))  # the logo key, as well as Ctrl
        key("TAB", shift=True)
        fake.emit(fake.Up(fake.Button("SOLDERPARTY", "Keyboard")))
        settle(app)
        self.assertEqual((app._title(), app.view.top), ("1/3 a.txt*", top))
        self.assertEqual((app.buffer.row, app.buffer.col, app.buffer.anchor), place)
        key("Z", ctrl=True)
        self.assertEqual((app.buffer.lines[0], app.buffer.modified), ("a0", True))
        app._load(self.dir.name + "/c.txt")  # open already
        self.assertEqual((app._title(), len(app.opened)), ("3/3 c.txt", 3))
        key("N", ctrl=True)
        key("N", ctrl=True)  # an untouched new file is enough
        self.assertEqual(self.names(), ["a.txt", "b.txt", "c.txt", "new file"])

    def test_copying_between_files(self):
        app = self.three()
        key("C", ctrl=True)
        key("TAB", ctrl=True)
        key("V", ctrl=True)
        self.assertEqual((app.buffer.name(), app.buffer.lines[:2]), ("a.txt", ["c0", "a0"]))

    def test_the_list_of_open_files(self):
        app = self.three()
        typed("x")
        os.mkdir(self.dir.name + "/d")
        with open(self.dir.name + "/d/a.txt", "w") as f:
            f.write("the other")
        app._load(self.dir.name + "/d/a.txt")
        key("ESCAPE")
        pick(app, "File")
        pick(app, "Open files: 4")
        d = self.dir.name
        self.assertEqual([item[0] for item in app.panel.items],
                         ["a.txt  " + d, "b.txt", "c.txt*", "a.txt  " + d + "/d"])
        self.assertEqual(app.panel.at, 3)
        pick(app, "b.txt")
        self.assertEqual((app.panel, app._title()), (None, "2/4 b.txt"))

    def test_closing_files(self):
        app = self.three()
        key("TAB", ctrl=True)
        key("W", ctrl=True)
        self.assertEqual((self.names(), app._title()), (["b.txt", "c.txt"], "1/2 b.txt"))
        typed("x")
        key("W", ctrl=True)
        self.assertEqual(app.panel.title, "Save b.txt?")
        pick(app, "Cancel")
        self.assertEqual(self.names(), ["b.txt", "c.txt"])
        key("W", ctrl=True)
        pick(app, "Save")
        self.assertEqual((self.names(), self.content("b.txt")[:3], app._title()), (["c.txt"], "xb0", "c.txt"))
        key("W", ctrl=True)
        self.assertEqual((self.names(), app.buffer.lines), (["new file"], [""]))
        key("TAB", ctrl=True)
        self.assertEqual(app.message, "No other file open")

    def test_leaving_asks_about_every_file(self):
        app = self.three()
        typed("x")
        key("TAB", ctrl=True)
        typed("y")
        badge("CANCEL")
        self.assertEqual(app.panel.title, "Save a.txt?")
        pick(app, "Don't save")
        self.assertEqual((app.panel.title, app.minimised), ("Save c.txt?", 0))
        pick(app, "Cancel")
        self.assertEqual((app.minimised, app.buffer.name()), (0, "c.txt"))
        badge("CANCEL")
        self.assertEqual(app.panel.title, "Save c.txt?")
        pick(app, "Save")
        self.assertEqual((app.panel.title, self.content("c.txt")[:3]), ("Save a.txt?", "xc0"))
        pick(app, "Don't save")
        self.assertEqual((app.minimised, app.buffer.name(), self.content("a.txt")[:2]), (1, "c.txt", "a0"))
        self.assertTrue(app.opened[0].buffer.modified)  # still there on coming back

    def test_two_texts_never_share_a_file(self):
        app = self.three()
        key("ESCAPE")
        pick(app, "File")
        pick(app, "Save as")
        app.panel.text = self.dir.name + "/a.txt"
        key("ENTER")
        self.assertEqual((app.message, app.buffer.name(), self.content("a.txt")[:2]), ("That file is open", "c.txt", "a0"))

    def test_the_monitor_with_several_files(self):
        app = self.three()
        app._switch_monitor()
        settle(app)
        for _ in range(4):
            key("TAB", ctrl=True)
            settle(app)
            while app.monitor.pump():
                pass
            name = app.buffer.name()
            row = "".join(chr(c) for c in Screen.made[-1].grid[0][::2])
            first = "".join(chr(c) for c in Screen.made[-1].grid[1][::2])
            self.assertIn("/3 " + name, row)
            self.assertIn(name[0] + "0", first)
        self.assertEqual(len(app.opened), 3)

    def output(self, text):
        """Run a program with the monitor on, and look at its output."""
        app = self.app
        app._edit(Buffer(text, self.dir.name + "/o.py"))
        app._switch_monitor()
        key("R", ctrl=True)
        self.finish()
        app.changed = True
        settle(app)
        return app.panel

    def test_selecting_in_the_output(self):
        app = self.app
        page = self.output("print('one two')\nprint()\nprint('w' * 100)\nprint('end')")
        self.drag((1, 4), (3, 5))
        self.assertEqual(page.selected(), ["two", "", "wwwww"])
        self.assertEqual(self.picked_out(), ["two ", " ", "wwwww"])
        self.assertEqual(page.chosen(), "3 lines selected")
        key("C", ctrl=True)
        self.assertEqual((app.message, app.clip), ("3 lines copied", ["two", "", "wwwww"]))
        self.drag((4, 3), (3, 78))  # back over a line that takes two rows
        self.assertEqual(page.selected(), ["w" * 5])
        fake.now[0] += 1000
        self.pointing(1, 5)
        fake.click()
        self.assertEqual(page.selected(), [])
        fake.click()
        self.assertEqual((page.selected(), page.chosen()), (["two"], "3 characters selected"))
        self.pointing(29, 5)
        fake.click()  # the bottom line: first only lets the selection go
        self.assertEqual((page.selected(), app.panel), ([], page))
        key("C", ctrl=True)
        self.assertEqual(app.message, "Nothing selected")

    def test_the_selection_stays_on_its_text(self):
        page = self.output("for i in range(60): print('line', i)")
        self.drag((20, 0), (20, 7))
        self.assertEqual(page.selected(), ["line 51"])
        out = page.program.out
        for more in (5, 400):  # the first scrolls it; the second drops it
            for i in range(more):
                out.write("more\n")
            fake.now[0] += 300
            settle(self.app)
            self.assertEqual(page.selected(), ["line 51"] if more == 5 else [])
        self.assertIsNone(page.chosen())
        self.assertEqual(self.picked_out(), [])

    def test_selecting_pauses_the_output(self):
        app = self.app
        page = self.output("for i in range(60): print('line', i)\ninput()")
        out, n = page.program.out, [0]
        page.program.asking = False  # as if it were still printing

        def more():
            for _ in range(7):
                out.write("more %d\n" % n[0])
                n[0] += 1
            fake.now[0] += 1000
            settle(app)
            return page.rows(80, 28)[0][0][0], page.rows(80, 28)[0][-1][0]
        self.assertEqual(more()[1], "more 6")
        self.pointing(10, 0)
        fake.click()  # a click alone doesn't pause
        self.assertEqual(more()[1], "more 13")
        for how in ("copy", "escape", "click"):
            top = page.rows(80, 28)[0][0][0]
            self.pointing(10, 0)
            fake.hold(True)
            self.assertEqual(more()[0], top)  # from the button going down
            fake.emit(fake.Mouse(16 * 3, 0, 1))
            fake.emit(fake.Mouse())
            fake.hold(False)
            self.assertEqual([more()[0], more()[0]], [top, top])
            self.assertEqual(page.chosen(), "3 characters selected, paused")
            if how == "copy":
                key("C", ctrl=True)
            elif how == "escape":
                key("ESCAPE")
                self.assertFalse(page.program.stopping)  # only the selection
            else:
                self.pointing(10, 0)
                fake.click()
            self.assertEqual(more()[1], "more %d" % (n[0] - 1))  # on to the end again
        key("TRIANGLE")
        top = page.rows(80, 28)[0][0][0]
        self.pointing(10, 0)
        fake.click()
        fake.click()
        key("C", ctrl=True)
        self.assertEqual(more()[0], top)  # scrolled back by hand: it stays
        page.program.stop()

    def test_dragging_past_the_output(self):
        page = self.output("for i in range(60): print('line', i)")
        self.pointing(1, 0)
        fake.hold(True)
        fake.emit(fake.Mouse(0, -32, 1))
        for _ in range(5):
            fake.now[0] += 100
            self.app.update(0)
        fake.emit(fake.Mouse())
        fake.hold(False)
        self.assertGreater(page.up, 3)
        got = page.selected()
        self.assertEqual((got[-1], len(got)), ("", page.up + 1))
        self.assertEqual(got[-2], "line 31")

    def test_pasting_in_the_console(self):
        app = self.app
        app._edit(Buffer("class A:\n    def f():\n        return 6 * 7\n\n    f()\n", "/a.py"))
        app.clip, app.clip_part = ["    def f():", "        return 6 * 7"], False
        key("K", ctrl=True)
        page = app.panel
        key("V", ctrl=True)
        self.assertEqual((page.typed, app.message), ("def f():\n    return 6 * 7", "2 lines pasted"))
        self.assertFalse(app.program.running())
        typed("\n\n")
        self.finish()
        app.clip, app.clip_part = ["f()"], True
        typed("1 + ")
        key("V", ctrl=True)
        self.assertEqual(page.typed, "1 + f()")
        typed("\n")
        self.finish()
        self.assertIn("43", [text for text, kind in app.program.out.lines])
        app.clip = ["x" * 3000]
        key("V", ctrl=True)
        self.assertEqual((page.typed, app.message), ("", "Too long to paste"))

    def test_pasting_an_answer(self):
        app = self.app
        page = self.output("print('<' + input() + '>')")
        app.clip = ["a", "b"]
        key("V", ctrl=True)
        self.assertEqual(page.typed, "a b")
        typed("\n")
        while app.program.running():
            time.sleep(0.005)
            fake.now[0] += 5
        self.assertIn("<a b>", [text for text, kind in app.program.out.lines])
        key("V", ctrl=True)
        self.assertEqual(app.message, "Can't paste here")

    def test_from_the_output_to_another_file(self):
        app = self.three()
        page = self.output("print('answer')")
        self.pointing(1, 2)
        fake.click()
        fake.click()
        self.assertEqual(page.selected(), ["answer"])
        key("C", ctrl=True)
        key("TAB", ctrl=True)
        self.assertEqual((app.panel, app.buffer.name()), (None, "a.txt"))
        key("V", ctrl=True)
        self.assertEqual(app.buffer.lines[0], "answera0")

    def test_escape_from_the_words_changes_nothing(self):
        app = self.app
        app._edit(Buffer("prin_a = 1\nprin_b = 2\nprin_", "/a.py"))
        b = app.buffer
        b.last()
        key("TAB")
        self.assertEqual(app.panel.title, "prin_..")
        key("ESCAPE")
        self.assertEqual((app.panel, b.modified, b.undos, b.lines[2]), (None, False, [], "prin_"))

    def test_an_app_that_exits_as_it_starts(self):
        self.write_and_run("raise SystemExit\n__app_export__ = 1\n")
        self.assertEqual(self.app.program.state, "error")

    def test_two_answers_typed_quickly(self):
        app = self.app
        app._edit(Buffer("a = input()\nb = input()\nprint(a + '|' + b)", self.dir.name + "/q.py"))
        key("R", ctrl=True)
        p = app.program
        end = time.time() + 5
        while not p.asking and time.time() < end:
            time.sleep(0.001)
        typed("one\ntwo\n")  # the program hasn't seen the first yet
        while p.running() and time.time() < end:
            time.sleep(0.005)
            fake.now[0] += 5
        settle(app)
        self.assertIn("one|two", [text for text, kind in p.out.lines])

    def test_the_wheel_scrolls_the_console(self):
        app = self.app
        self.write_and_run("for i in range(60): print(i)")
        key("K", ctrl=True)
        app.entered.append("old")
        page = app.panel
        settle(app)
        page.rows(20, 8)
        for name, parent, up in (("WHEELUP", "UP", 3), ("WHEELUP", "UP", 6), ("WHEELDOWN", "DOWN", 3),
                                 ("WHEELDOWN", "DOWN", 0), ("WHEELDOWN", "DOWN", 0)):
            fake.click(name, parent)
            self.assertEqual((page.up, page.typed), (up, ""))

    def test_clicks_on_the_output(self):
        app = self.app
        app._edit(Buffer("x = 1\n1 / 0\n", self.dir.name + "/e.py"))
        app._switch_monitor()
        key("R", ctrl=True)
        self.finish()
        self.assertEqual(app.program.state, "error")
        app.changed = True
        settle(app)
        self.pointing(10, 10)
        fake.click()
        self.assertTrue(app.panel.full)
        self.pointing(29, 3)  # "Enter: line 2"
        fake.click()
        self.assertEqual((app.panel, app.buffer.row), (None, 1))

    def test_mouse(self):
        app = self.app
        app._edit(Buffer("abc\n" * 40))

        def mouse(name, parent):
            button = fake.Button(name, "Mouse", fake.TYPES[parent])
            fake.emit(fake.Down(button))
            fake.emit(fake.Up(button))

        mouse("WHEELDOWN", "DOWN")
        self.assertEqual(app.buffer.row, 3)
        mouse("WHEELUP", "UP")
        mouse("CLICK", "CONFIRM")
        self.assertEqual((app.buffer.row, app.panel), (0, None))
        mouse("RCLICK", "CANCEL")  # the menu, not leaving
        self.assertIsNotNone(app.panel)
        at = app.panel.at
        mouse("WHEELDOWN", "DOWN")
        self.assertEqual(app.panel.at, at + 1)
        mouse("RCLICK", "CANCEL")
        self.assertIsNone(app.panel)

    def test_logo_with_the_arrows(self):
        app = self.app
        app._edit(Buffer("\n".join("line %d" % n for n in range(100))))
        settle(app)
        at = lambda: (app.buffer.row, app.buffer.col)
        logo = fake.Button("SOLDERPARTY", "Keyboard")
        key("SOLDERPARTY")  # nothing by itself
        self.assertEqual((at(), app.buffer.modified), ((0, 0), False))
        fake.emit(fake.Down(logo))
        key("RIGHT")
        self.assertEqual(at(), (0, 6))
        key("LEFT")
        self.assertEqual(at(), (0, 0))
        key("DOWN", shift=True)
        self.assertEqual(at(), (99, 7))
        key("UP", shift=True)
        self.assertEqual(at(), (0, 0))
        key("X")  # not typed
        self.assertFalse(app.buffer.modified)
        down = fake.Button("DOWN", "Keyboard", fake.TYPES["DOWN"])
        page = app.view.rows - 1
        fake.emit(fake.Down(down))
        self.assertEqual(app.buffer.row, page)
        fake.now[0] += 1000
        app.update(0)  # it repeats while held
        self.assertEqual(app.buffer.row, 2 * page)
        fake.emit(fake.Up(down))
        fake.now[0] += 1000
        app.update(0)
        self.assertEqual(app.buffer.row, 2 * page)
        fake.emit(fake.Up(logo))
        key("DOWN")
        self.assertEqual(app.buffer.row, 2 * page + 1)

    def test_logo_in_the_console(self):
        app = self.app
        key("CIRCLE")
        typed("abc")
        fake.emit(fake.Down(fake.Button("SOLDERPARTY", "Keyboard")))
        key("LEFT")
        self.assertEqual(app.panel.at, 0)
        key("RIGHT")
        self.assertEqual(app.panel.at, 3)
        app._back_in_front()  # its release went to another app
        key("LEFT")
        self.assertEqual(app.panel.at, 2)

    def test_shift_does_not_lose_the_place(self):
        app = self.app
        self.write_and_run("for i in range(60): print('row', i)")
        key("CIRCLE")
        app.panel.rows(20, 8)
        key("UP", shift=True)
        app.panel.rows(20, 8)
        self.assertEqual(app.panel.up, 7)
        key("UP", shift=True)
        self.assertEqual(app.panel.up, 14)

    def test_shape_keys_before_any_run(self):
        app = self.app
        key("SQUARE", shift=True)
        self.assertEqual((app.message, app.panel), ("Nothing run yet", None))
        key("CIRCLE", shift=True)
        self.assertEqual((app.message, app.panel), ("Nothing to clear", None))
        key("CIRCLE")
        self.console("x = 5")
        key("CIRCLE", shift=True)
        self.assertEqual((app.message, app.panel), ("Console cleared", app.console))
        self.assertIn("NameError", " ".join(self.console("x")))
        key("CIRCLE")
        key("SQUARE", shift=True)
        self.assertEqual(app.message, "Nothing run yet")

    def test_shape_keys_leave_a_program_running(self):
        app = self.app
        self.write_and_run("input('wait')")
        key("SQUARE")
        self.assertEqual((app.panel, app.message, app.program.running()), (None, "Still running", True))
        p = app.program
        key("CIRCLE", shift=True)
        self.assertEqual((app.program, app.message), (p, "Still running"))  # not forgotten
        key("SQUARE")
        self.assertTrue(app.panel.full)
        self.assertIs(app.program, p)
        key("CIRCLE")
        self.assertEqual((app.message, app.panel.title()), ("Still running", "p.py running"))
        key("ESCAPE")
        p.asking = False
        self.finish()
        self.assertEqual(p.state, "stopped")

    # ---- the monitor -----------------------------------------------------

    def test_monitor_is_off_until_asked_for(self):
        self.assertEqual(Screen.made, [])
        key("ESCAPE")
        pick(self.app, "Monitor: OFF")
        self.assertEqual((len(Screen.made), fake.store["tildatext.monitor"]), (1, "ON"))
        self.assertEqual(self.app.panel.items[self.app.panel.at][0], "Monitor: ON")
        key("ENTER")
        self.assertFalse(Screen.made[0].open)
        self.assertEqual(fake.store["tildatext.monitor"], "OFF")

    def test_no_monitor(self):
        Screen.missing = True
        self.app._switch_monitor()
        self.assertEqual((self.app.monitor, self.app.message), (None, "No text monitor"))
        self.assertNotIn("tildatext.monitor", fake.store)

    def test_leaving_gives_the_monitor_back_and_opening_takes_it(self):
        self.app._switch_monitor()
        badge("CANCEL")
        self.assertFalse(Screen.made[0].open)
        fake.emit(fake.Push(app=self.app))
        self.assertTrue(Screen.made[1].open)

    def test_unplugged_monitor_keeps_the_text(self):
        app = self.app
        app._switch_monitor()
        typed("precious")
        settle(app)
        Screen.made[0].unplugged = True
        typed("!")
        settle(app)
        self.assertEqual((app.monitor, app.message, app.buffer.lines), (None, "Monitor lost", ["precious!"]))
        settle(app)
        self.assertIn("precious!", screen_words(app))

    def check(self, app, pointer=False):
        """The monitor shows just what drawing all of it afresh would."""
        while app.monitor.pump():
            pass
        screen = Screen.made[-1]
        if pointer:
            app.monitor._lift()
        for i in range(30):
            self.assertEqual(screen.grid[i], monitor.build(app.monitor.want[i]), i)
        if app.panel is None:
            row, col = screen.at
            b = app.buffer
            under = chr(screen.grid[row][col * 2])
            line = b.lines[b.row]
            if b.python and "\t" not in line:
                self.assertEqual(under, line[b.col] if b.col < len(line) else " ")

    def test_monitor_matches_after_random_editing(self):
        rnd = random.Random(4)
        app = self.app
        for name in ("t.py", "t.txt"):
            with open(self.dir.name + "/" + name, "w") as f:
                for n in range(60):
                    f.write(rnd.choice(["", "def f(x):", "    return 1  # " + "x" * rnd.randrange(120),
                                        '"""doc', '"""', "a = 'text'"]) + "\n")
            app.buffer.modified = False
            app._load(self.dir.name + "/" + name)
            if not app.monitor:
                app._switch_monitor()
            for n in range(1500):
                k = rnd.choice(["A", "SPACE", '"', "ENTER", "ENTER", "BACKSPACE", "UP", "DOWN", "DOWN",
                                "LEFT", "RIGHT", "TRIANGLE", "CROSS", "TAB"])
                key(k, shift=rnd.random() < 0.15)
                if rnd.random() < 0.01:
                    key("ESCAPE")
                if app.panel and rnd.random() < 0.7:
                    app._close_panel()
                settle(app)
                self.check(app)
        self.assertGreater(Screen.made[0].moves, 100)

    def test_badge_screen_waits_for_a_pause(self):
        app = self.app
        app._switch_monitor()
        typed("abc")
        self.assertFalse(app.update(0))
        fake.now[0] += 400
        self.assertTrue(app.update(0))
        self.assertFalse(app.update(0))

    def test_letters_the_monitor_does_not_have(self):
        cells = monitor.build(("text", "", ((0, "a\u00e9\t\u4e2d~" + "x" * 90, 0),), 0))
        self.assertEqual((len(cells), bytes(cells[:10:2])), (160, b"a?>?~"))

    def test_little_is_sent_for_a_key(self):
        app = self.app
        with open(self.dir.name + "/a.py", "w") as f:
            f.write("print('some text')\nx = [1, 2]\n" * 50)
        app._load(self.dir.name + "/a.py")
        app._switch_monitor()
        settle(app)
        screen = Screen.made[0]
        sent = {}
        key("X")
        settle(app)
        for name in ("X", "ENTER", "DOWN"):
            before = screen.sent
            key(name)
            settle(app)
            sent[name] = screen.sent - before
        self.assertLess(sent["X"], 80, sent)
        self.assertLess(sent["ENTER"], 500, sent)
        self.assertLess(sent["DOWN"], 20, sent)
        for n in range(40):
            key("DOWN")
            settle(app)
        before = screen.sent
        key("DOWN")
        settle(app)
        self.assertLess(screen.sent - before, 120)
        self.check(app)


if __name__ == "__main__":
    unittest.main()
