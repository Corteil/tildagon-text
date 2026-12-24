"""python3 tests/test_app.py: the whole app on a pretend badge, keyboard and monitor."""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_badge as fake  # noqa: E402
from fake_badge import Ctx, Screen, badge, key, typed  # noqa: E402
from tildatext import monitor  # noqa: E402
from tildatext.app import TildaTextApp  # noqa: E402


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
        key("N", ctrl=True)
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
            for item in ("Settings", "Keys", "Save as", "Open"):
                key("ESCAPE")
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

    def check(self, app):
        """The monitor shows just what drawing all of it afresh would."""
        while app.monitor.pump():
            pass
        screen = Screen.made[-1]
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
