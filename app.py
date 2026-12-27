"""TildaText: a text and Python editor for the Tildagon, typed on the Keebdexpansion.

Shows on the badge, or on a monitor through the HDMI hexpansion's text mode.
"""
import asyncio
import gc
import time

import app
from events.input import BUTTON_TYPES, ButtonDownEvent, ButtonUpEvent
try:
    from events.mouse import MouseEvent
except ImportError:  # the badge's own firmware
    MouseEvent = None
from system.eventbus import eventbus
from system.scheduler.events import (RequestForegroundPopEvent, RequestForegroundPushEvent,
                                     RequestStopAppEvent)

from . import files
from .editor import Buffer, View, cut, picked_part

COLOURS = ((0.9, 0.9, 0.9), (1.0, 0.6, 0.2), (0.4, 1.0, 0.4), (0.55, 0.55, 0.55),
           (0.4, 0.8, 1.0))  # plain, keyword, string, comment, number
DIM, BRIGHT, HEAD = (0.45, 0.45, 0.5), (1, 1, 1), (1.0, 0.95, 0.4)
SIZES = {"SMALL": (26, 10, 14.4), "MEDIUM": (20, 8, 18), "LARGE": (15, 6, 24)}  # cols, rows, step
LEFT, WIDTH = -92, 184
STYLES = ("COLOUR", "GREEN", "AMBER", "WHITE")
DEFAULTS = {"size": "MEDIUM", "numbers": "ON", "monitor": "OFF", "style": "COLOUR"}
BLINK_MS, MESSAGE_MS = 500, 4000
PAUSE_MS = 300  # with a monitor, the badge's own screen waits for a pause in the typing
REPEAT = ("UP", "DOWN", "LEFT", "RIGHT", "BACKSPACE", "DELETE", "TRIANGLE", "CROSS")
PAGES = {"PAGEUP": "TRIANGLE", "PAGEDOWN": "CROSS"}  # a USB keyboard has keys for them
WHEEL_LINES = 3
DOUBLE_MS = 400  # two clicks closer than this are a double click
DRAG_MS = 80     # dragging at the edge of the text scrolls this often
MOUSE_STEPS = 2  # of the mouse to a pixel of the monitor: across it in 1280
REPEAT_AFTER, REPEAT_EVERY = 450, 70
PANEL_ROWS, PANEL_COLS = 8, 21
OUTPUT_MS = 200  # a printing program is shown this often
HELD_MS = 600    # the badge repeats a held button about every 200 ms
FONT = "Cousine Regular"
_font = {}  # kept for the whole badge session: ctx holds a pointer to the data

SHIFTED = {"UP": "TRIANGLE", "DOWN": "CROSS", "LEFT": "HOME", "RIGHT": "END",
           "BACKSPACE": "DELETE", "TAB": "UNTAB"}
SELECTS = ("UP", "DOWN", "LEFT", "RIGHT", "HOME", "END")  # with Shift, in the text
LOGO = {"UP": "TRIANGLE", "DOWN": "CROSS", "LEFT": "HOME", "RIGHT": "END"}  # with the logo key held
# The keyboard's driver sets its lights with Fn and these, and sends them to us as well.
LIGHTS = ("SQUARE", "TRIANGLE", "CROSS", "CIRCLE", "CLOUD", "DIAMOND", "SOLDERPARTY", "ESCAPE", "SPACE",
          "RIGHT", "DOWN")
SHAPES = ("SQUARE", "CIRCLE", "CLOUD", "DIAMOND")
KEYS = ("Escape: menu", "Shift+arrows: select",
        "Shift+Backspace:", " delete forwards", "Tab: finish a word", "Tab, Shift+Tab:", " indent", "Square: run", " Shift: output",
        "Circle: console", " Shift: clear it", "Cloud: save", " Shift: open",
        "Diamond: find next", " Shift: find", "Triangle/Cross:", " page up/down", " Shift: top/end",
        "Logo+Left/Right:", " start/end of line", "Logo+Up/Down:", " page up/down", " Shift: top/end",
        "Logo+Shift+", " Left/Right: select", " to the line's ends", "Ctrl+R run",
        "Ctrl+K console", "Ctrl+S save", "Ctrl+O open", "Ctrl+N new", "Ctrl+W close",
        "Ctrl+Tab: next file", "Logo+Tab: next file", "Ctrl+Z undo",
        "Ctrl+Y redo", "Ctrl+C copy line", "Ctrl+X cut line",
        " (again: next too)", "Ctrl+V paste above",
        "Ctrl+F find", "Ctrl+G find next", "Ctrl+L go to line", "Ctrl+Up/Down:", " top/end of file", "Badge F: exit")


def mono_ratio(ctx):
    """Choose the monospaced font; its width for each unit of size."""
    if "ratio" not in _font:
        _font["ratio"] = 0.6
        try:
            with open(__file__.rsplit("/", 1)[0] + "/fonts/cousine.ctxf", "rb") as f:
                data = f.read()
            ctx.load_font_ctx(FONT, data)
            _font["data"] = data
            ctx.font = FONT
            ctx.font_size = 100
            _font["ratio"] = ctx.text_width("M") / 100 or 0.6
        except Exception as e:
            print("tildatext: no mono font:", e)
    if "data" in _font:
        ctx.font = FONT
    return _font["ratio"]


class Menu:
    """A list to pick from. items: [(text, what to do)]"""
    full = False  # it doesn't take the whole screen

    def __init__(self, title, items, back=None, at=0):
        self.title, self.items, self.back = title, items, back
        self.at = min(at, max(0, len(items) - 1))
        self.top = 0

    def key(self, name):
        n = len(self.items)
        if name in ("UP", "DOWN") and n:
            self.at = (self.at + (1 if name == "DOWN" else -1)) % n
        elif name in ("TRIANGLE", "CROSS") and n:
            self.at = max(0, min(n - 1, self.at + (PANEL_ROWS if name == "CROSS" else -PANEL_ROWS)))
        elif name == "ENTER" and n:
            self.items[self.at][1]()

    def shown(self, rows):
        """(lines, which is picked, text cursor)"""
        self.top = max(self.at - rows + 1, min(self.top, self.at))
        self.top = max(0, min(self.top, len(self.items) - rows))
        return ([item[0] for item in self.items[self.top:self.top + rows]], self.at - self.top, None)


class Prompt:
    """A line to type. done(text) is called on Enter."""
    full = False

    def __init__(self, title, text, done, back=None, strip=True, empty="OK"):
        self.title, self.text, self.done, self.back = title, text, done, back
        self.strip = strip
        self.empty = empty  # what Enter does while nothing is typed
        self.at = len(text)  # the cursor
        self.left = {}  # the first character shown, for each width: the screens differ

    def key(self, name):
        at = self.at
        if name == "ENTER":
            self.done(self.text.strip() if self.strip else self.text)
        elif name == "BACKSPACE":
            if at:
                self.text = self.text[:at - 1] + self.text[at:]
                self.at -= 1
        elif name == "DELETE":
            self.text = self.text[:at] + self.text[at + 1:]
        elif name == "LEFT":
            self.at = max(0, at - 1)
        elif name == "RIGHT":
            self.at = min(len(self.text), at + 1)
        elif name == "HOME":
            self.at = 0
        elif name == "END":
            self.at = len(self.text)
        elif len(name) == 1 and len(self.text) < 100:
            self.text = self.text[:at] + name + self.text[at:]
            self.at += 1

    def shown(self, rows, cols=PANEL_COLS):
        wide = cols - 1  # leaves a place for the cursor after the end
        left = min(self.left.get(cols, 0), self.at, max(0, len(self.text) - wide))
        left = self.left[cols] = max(left, self.at - wide)
        return ([self.text[left:left + wide], "", "Enter: " + ("OK" if self.text else self.empty),
                 "Escape: back"][:rows], None, self.at - left)


class TildaTextApp(app.App):
    def __init__(self):
        super().__init__()
        self.options = dict(DEFAULTS)
        self._load_options()
        self.panel = None
        self.monitor = None
        self.message, self.message_at = "", 0
        cards = files.sd_cards()
        self.folder = cards[0] if len(cards) == 1 else "/"  # with two or more, "/" lists them
        self.shift = self.ctrl = self.fn = self.logo = False
        self.held = None        # (key, shift, ctrl) being held, to repeat it
        self.held_name = None   # what the keyboard calls it
        self.repeat_at = 0
        self.changed = True     # something to show is different
        self.blink_from = time.ticks_ms()
        self.blink = False
        self.clip = []          # the lines copied or cut
        self.clip_part = False  # they were a selection, so not whole lines
        self.drag = None        # (row, col) where the mouse button went down in the text, while it is
        self.clicked = None     # (when, row, col) of the last click in the text, for a double click
        self.drag_in = None     # the output or console page it is in, or None: the text
        self.drag_at = 0        # when dragging at the edge last scrolled
        self.taking = None      # how the last copy or cut left things, while it can go on
        self.sought = ""        # what was last looked for
        self.stale = False      # the badge's screen is behind the monitor
        self.program = None     # the last one run
        self.console = None     # the console's page, while it is about that program
        self.entered = []       # what was typed in it, for Up
        self.shown = None       # what of its output is on the screen
        self.shown_at = 0
        self.mouse_x = self.mouse_y = None  # the pointer, in half pixels; None until a mouse moves
        self.pressed = {}       # badge button: when it last came, while it is held
        self.opened = []        # a View of each open file
        self.view = None        # the one shown; self.buffer is its text
        self._edit(Buffer())
        eventbus.on(ButtonDownEvent, self._down, self)
        eventbus.on(ButtonUpEvent, self._up, self)
        if MouseEvent:
            eventbus.on(MouseEvent, self._mouse_moved, self)
        eventbus.on(RequestForegroundPopEvent, self._popped, self)
        eventbus.on(RequestForegroundPushEvent, self._pushed, self)
        eventbus.on(RequestStopAppEvent, self._app_stopped, self)
        if self.options["monitor"] == "ON":
            self._open_monitor()

    # ---- options ---------------------------------------------------------

    def _load_options(self):
        try:
            import settings
            for name in DEFAULTS:
                value = settings.get("tildatext." + name)
                if value is not None:
                    self.options[name] = value
        except Exception as e:
            print("tildatext: settings:", repr(e))
        if self.options["size"] not in SIZES:
            self.options["size"] = DEFAULTS["size"]
        if self.options["style"] not in STYLES:
            self.options["style"] = DEFAULTS["style"]

    def _set_option(self, name, value):
        self.options[name] = value
        try:
            import settings
            settings.set("tildatext." + name, value)
            settings.save()
        except Exception as e:
            print("tildatext: settings:", repr(e))
        self.changed = True

    # ---- the monitor -----------------------------------------------------

    def _open_monitor(self):
        """True if the monitor now shows text."""
        if self.monitor:
            return True
        try:
            from .monitor import Monitor
            self.monitor = Monitor(STYLES.index(self.options["style"]))
        except Exception as e:  # no hexpansion, or older firmware on it
            print("tildatext: monitor:", repr(e))
            self._say("No text monitor")
            return False
        self._new_view()
        return True

    def _close_monitor(self):
        if self.monitor:
            monitor, self.monitor = self.monitor, None
            try:
                monitor.close()
            except Exception as e:
                print("tildatext: monitor:", repr(e))
            self._new_view()

    def _lost_monitor(self, e):
        print("tildatext: monitor:", repr(e))
        self._close_monitor()
        self._say("Monitor lost")

    def _switch_monitor(self):
        if self.monitor:
            self._close_monitor()
            self._set_option("monitor", "OFF")
        elif self._open_monitor():
            self._set_option("monitor", "ON")

    def _popped(self, event):
        if self._is_running_app(event.app):  # left with F: stop it, so Run starts it afresh
            eventbus.emit(RequestStopAppEvent(event.app))
        elif event.app is self:
            self.held = None
            self.shift = self.ctrl = self.fn = self.logo = False
            self.drag = None
            self._close_monitor()

    def _pushed(self, event):
        if event.app is self:
            self._back_in_front()

    def _back_in_front(self):
        self.held = None
        self.shift = self.ctrl = self.fn = self.logo = False
        self.drag = None
        self.pressed.clear()
        self.changed = True
        if self.options["monitor"] == "ON":
            self._open_monitor()

    # ---- the text --------------------------------------------------------

    def _edit(self, buffer):
        """Show a buffer in place of the one shown."""
        self.buffer = buffer
        self._new_view()

    def _add(self, buffer):
        """Show another buffer, beside those open. An untouched new file makes way for it."""
        b = self.buffer
        if b.path or b.modified or b.lines != [""]:
            self._put_away()
            self.view = None
        self._edit(buffer)

    def _put_away(self):
        """The text shown is about to go behind another: drop what can be worked out again."""
        self.buffer._pieces, self.buffer.cuts = {}, {}
        self.drag = self.clicked = self.taking = None

    def _show(self, view):
        """Go to another open file, where it was left."""
        if view is not self.view:
            self._put_away()
            self.view, self.buffer = view, view.buffer
            self._fit()
        self.changed = True

    def _opened_as(self, path):
        """The view of an open file, or None."""
        for view in self.opened:
            if path and view.buffer.path == path:
                return view
        return None

    def next_file(self, back=False):
        n = len(self.opened)
        if n < 2:
            self._say("No other file open")
            return
        if self.panel:
            self._close_panel()
            if self.program.running():
                self._say("Still running")
        self._show(self.opened[(self.opened.index(self.view) + (-1 if back else 1)) % n])

    def close(self):
        def done():
            self._close_panel()
            at = self.opened.index(self.view)
            if len(self.opened) == 1:
                self._edit(Buffer())
            else:
                gone = self.view
                self._show(self.opened[at + 1 if at + 1 < len(self.opened) else at - 1])
                self.opened.remove(gone)
            gc.collect()
            self.taking = None
            self._say("Closed")
        self._saved_first(done)

    def _new_view(self):
        old, self.view = self.view, View(self.buffer, 20, 8)
        if old in self.opened:
            self.opened[self.opened.index(old)] = self.view
        else:
            self.opened.append(self.view)
        self.drag = None
        if self.panel and self.panel.full:
            self.panel.anchor = None
        self._fit()
        self.changed = True

    def _fit(self):
        """Set the view's size: line numbers take more room as the text grows."""
        b = self.buffer
        if self.monitor:
            from .monitor import COLS, TEXT_ROWS
            cols, rows, numbers = COLS, TEXT_ROWS, not b.wrap
        else:
            cols, rows, _ = SIZES[self.options["size"]]
            numbers = self.options["numbers"] == "ON" and not b.wrap
        self.gutter = len(str(len(b.lines))) + 1 if numbers else 0
        self.view.cols, self.view.rows = cols - self.gutter, rows

    def _say(self, text):
        self.message, self.message_at = text, time.ticks_ms()
        self.changed = True

    def _saved_first(self, then, without=None):
        """Do then(), after asking about changes that aren't saved. without: what to do instead
        if they needn't be."""
        if not self.buffer.modified:
            then()
            return
        title = "Not saved" if len(self.opened) == 1 else "Save %s?" % self.buffer.name()
        self.panel = Menu(title, [("Save", lambda: self.save(then)), ("Don't save", without or then),
                                  ("Cancel", self._close_panel)])

    def new(self):
        self._add(Buffer())
        self._close_panel()

    def open(self):
        self._browse(self.folder)

    def _browse(self, folder):
        try:
            folders, names = files.listing(folder)
        except OSError as e:
            self._say("Can't read %s: %s" % (folder, e))
            if folder == "/":
                self._close_panel()
            else:
                self._browse("/")
            return
        items = [("..", lambda: self._browse(files.parent(folder)))] if folder != "/" else []
        for name in folders:
            items.append((name + "/", lambda n=name: self._browse(files.join(folder, n))))
        for name in names:
            items.append((name, lambda n=name: self._load(files.join(folder, n))))
        self.folder = folder
        self.panel = Menu(folder, items or [("(empty)", self._close_panel)])

    def _load(self, path):
        """Open a file, or go to it if it is open. True if it is now shown."""
        view = self._opened_as(path)
        if view:
            self._show(view)
            self._close_panel()
            return True
        try:
            buffer = Buffer(files.read(path), path)
            files.check_room(len(buffer.lines))
        except (OSError, ValueError) as e:
            self._say("Can't open: %s" % e)
            return False
        except MemoryError:
            buffer = None
            gc.collect()
            alone = len(self.opened) == 1 and self.buffer.lines == [""]
            self._say("Too big for the memory" if alone else "No room: close a file")
            return False
        self._add(buffer)
        self._close_panel()
        left = files.free()
        if left is not None and left < files.ROOM:
            self._say("Memory nearly full")
        return True

    def save(self, then=None):
        if self.buffer.path:
            self._write(self.buffer.path, then)
        else:
            self.save_as(then)

    def save_as(self, then=None):
        start = self.buffer.path or files.join(self.folder, "")

        def named(path):
            if not path.startswith("/"):
                path = files.join(self.folder, path)
            if path.endswith("/") or files.is_dir(path):
                self._say("Type a file name")
            elif self._opened_as(path) not in (None, self.view):
                self._say("That file is open")  # two texts for one file: one would be lost
            elif path != self.buffer.path and files.exists(path):
                self.panel = Menu("Replace it?", [("No", again), ("Replace", lambda: self._write(path, then))],
                                  again)
            else:
                self._write(path, then)

        def again():
            self.panel = Prompt("Save as", start, named)
        again()

    def _write(self, path, then=None):
        b = self.buffer
        try:
            files.write(path, b.lines, b.eol)
        except (OSError, MemoryError) as e:
            self._close_panel()
            self._say("NOT saved: %s" % e)
            return
        b.modified = False
        if path != b.path:
            b.set_path(path)
            self._new_view()
        self.folder = files.parent(path)
        self._close_panel()
        self._say("Saved")
        if then:
            then()

    def undo(self, redo=False):
        self._close_panel()
        b = self.buffer
        if not (b.redo() if redo else b.undo()):
            self._say("Nothing to " + ("redo" if redo else "undo"))
        self.view.want = None

    def _place(self, kind):
        b = self.buffer
        return kind, b, b.row, b.col, b.undos[-1] if b.undos else None

    def _goes_on(self, kind):
        """The last thing done was the same: another line joins the ones taken."""
        return self.taking is not None and self.taking == self._place(kind)

    def _take_selection(self, what):
        """Copy the selected text. False if there isn't any."""
        if not self.buffer.selection():
            return False
        self.clip, self.clip_part, self.taking = self.buffer.selected(), True, None
        self._say_clip(what)
        return True

    def copy(self):
        self._close_panel()
        b = self.buffer
        if self._take_selection("copied"):
            return
        more = self._goes_on("copy")
        at = b.row + (len(self.clip) if more else 0)
        if at >= len(b.lines):
            self._say("No more lines")
            return
        # a new list: an undo step may still hold the old one
        self.clip, self.clip_part = (self.clip if more else []) + [b.lines[at]], False
        self.taking = self._place("copy")
        self._say_clip("copied")

    def cut(self):
        self._close_panel()
        b = self.buffer
        if self._take_selection("cut"):
            b.replace([""])
            self.view.want = None
            return
        more = self._goes_on("cut")
        if (more and self.at_end) or b.lines == [""]:
            self._say("No more lines" if more else "Nothing to cut")
            return
        self.at_end = b.row == len(b.lines) - 1  # the cursor goes to the line above
        self.clip, self.clip_part = (self.clip if more else []) + [b.cut_line()], False
        self.taking = self._place("cut")
        self.view.want = None
        self._say_clip("cut")

    def paste(self):
        self._close_panel()
        if not self.clip:
            self._say("Nothing to paste")
            return
        if self.clip_part:
            self.buffer.replace(self.clip)
        elif self.buffer.selection():
            self.buffer.replace(self.clip + [""])
        else:
            self.buffer.paste(self.clip)
        self.view.want = None
        self._say_clip("pasted")

    def find(self):
        def done(text):
            if text and text != self.sought:
                self.sought = text
                self._find(True)  # a match at the cursor counts
            else:
                self.find_next()
        self.panel = Prompt("Find", "", done, strip=False,
                            empty="find " + self.sought if self.sought else "back")

    def find_next(self):
        if self.sought:
            self._find()
        elif self.panel:
            self._close_panel()
        else:
            self.find()

    def _find(self, here=False):
        self._close_panel()
        b = self.buffer
        before = b.row, b.col
        b.anchor = None
        found = b.find(self.sought, here)
        if not found:
            self._say("Not found")
        elif before == (b.row, b.col) and not here:
            self._say("No other match")
        elif found == "top":
            self._say("From the top")
        self.taking = self.view.want = None

    def go_to_line(self):
        def done(text):
            if text and not text.isdigit():
                self._say("Type a number")
                return
            self._close_panel()
            if text:
                self.buffer.anchor = None
                self.buffer.go_to(int(text))
                self.taking = self.view.want = None
        self.panel = Prompt("Line, 1 to %d" % len(self.buffer.lines), "", done, empty="back")

    def _say_clip(self, what):
        n, kind = len(self.clip), "line"
        if self.clip_part and n == 1:
            n, kind = len(self.clip[0]), "character"
        self._say("%d %s%s %s" % (n, kind, "" if n == 1 else "s", what))

    def complete(self):
        """Finish the word before the cursor. False if there isn't one."""
        b, p = self.buffer, self.program
        if not b.python:
            return False
        space = p.space if p and p.path == b.path and not p.running() else {}
        return self._offer(b.lines, b.row, b.col, space, b.insert)

    def _complete_from_menu(self):
        self._close_panel()
        if not self.complete():
            self._say("Nothing to add")

    def _complete_console(self):
        page = self.console
        if page.program.running():
            return False
        lines = page.typed.split("\n")
        row = page.typed[:page.at].count("\n")
        return self._offer(lines, row, len(page._line()), page.program.space, page._insert)

    def _offer(self, lines, row, col, space, insert):
        from .complete import common, complete
        found = complete(lines, row, col, space)
        if not found:
            return False
        part, names = found
        page = self.panel  # the console, or None
        if page:
            page.anchor = None

        def put(name):
            self.panel = page
            if name != part:  # Escape: leave the text and its undo steps alone
                insert(name[len(part):])
        if not names:
            self._say("Nothing to add")
        elif len(names) == 1 or len(common(names)) > len(part):
            put(common(names))
        else:
            self.panel = Menu(part + "..", [(name, lambda name=name: put(name)) for name in names],
                              lambda: put(part))
        return True

    # ---- running it ------------------------------------------------------

    def run_file(self):
        """Save, then run. The save matters: a program can freeze the badge."""
        if self.program and self.program.running():
            self.show_output()
            self._say("Still running")
        elif self.buffer.modified or not self.buffer.path:
            self.save(self._start)
        else:
            self._start()

    def _start(self):
        from . import runner
        b = self.buffer
        if not b.python:
            self._say("Only .py files run")
            return
        self.message = ""
        self.panel = None
        self._forget()  # gives its memory back first
        text = "\n".join(b.lines)
        if runner.is_app(text):
            self._close_monitor()  # the app's own picture goes there
        self.program = runner.start(b.path, text)
        if isinstance(self.program, runner.BadgeApp) and self.program.state == "error":
            self._back_in_front()  # it never opened
        self.show_output()

    def show_output(self):
        from .output import OutputPage
        self.panel = OutputPage(self.program, self._to_error, self._leave_output)
        self.changed = True

    def show_console(self):
        """A >>> prompt with the last program's variables."""
        from . import runner
        from .output import ConsolePage
        if self.program and self.program.running():
            if not self.console or self.panel is not self.console:
                self.show_output()
            self._say("Still running")
            return
        if not self.console:
            self.program = runner.console(self.program, self.folder)
            self.console = ConsolePage(self.program, self._leave_output, self.entered)
        self.panel = self.console
        self.changed = True

    def _forget(self):
        if self.program:  # a module it imported may still point to it
            self.program.space = {}
        self.program = self.console = None

    def clear_console(self):
        if not self.program:
            self._say("Nothing to clear")
            return
        if self.program.running():
            self._say("Still running")
            return
        again = self.panel is self.console
        self._close_panel()
        self._forget()
        gc.collect()
        if again:
            self.show_console()
        self._say("Console cleared")

    def _leave_output(self):
        p = self.program
        if p.running() and not p.stopping:
            p.stop()
            return
        self._close_panel()
        if p.running():
            self._say("Still running")  # it never prints or sleeps

    def _to_error(self):
        p, b = self.program, self.buffer
        if b.path != p.path:
            if not self._load(p.path):
                return
            b = self.buffer
        self._close_panel()
        b.anchor = None
        b.row = min(p.line, len(b.lines)) - 1
        b.col = 0
        b.home()
        self.view.want = None

    def _is_running_app(self, app):
        return app is not None and app is getattr(self.program, "app", None)

    def _app_stopped(self, event):
        """The app being tried out was left, ended or crashed."""
        if self._is_running_app(event.app):
            p = self.program
            p.ended()
            self._back_in_front()
            if p.state != "error" and p.out.count == 1 and not p.out.lines[0][0]:
                self._close_panel()  # it said nothing
                self._say("App closed")

    def leave(self):
        """Ask about each file that isn't saved, the one shown first."""
        start, let_go = self.buffer, []

        def ask():
            at = self.opened.index(self.view)
            for view in self.opened[at:] + self.opened[:at]:
                if view.buffer.modified and view.buffer not in let_go:
                    self._show(view)
                    self._saved_first(ask, lambda: (let_go.append(view.buffer), ask()))
                    return
            for view in self.opened:  # by its text: saving under a new name makes a new view
                if view.buffer is start:
                    self._show(view)
            self._close_panel()
            self._close_monitor()
            self.minimise()
        ask()

    # ---- menus -----------------------------------------------------------

    def _close_panel(self):
        self.panel = None
        self.changed = True

    def _menu(self, at=""):
        """at: how the line to start on begins"""
        def switch():
            self._switch_monitor()
            self._menu("Monitor")
        items = [
            ("File", self._file_menu), ("Edit", self._edit_menu),
            ("Settings", self._settings), ("Monitor: " + ("ON" if self.monitor else "OFF"), switch),
            ("Keys", lambda: self._list_keys()), ("Exit", self.leave)]
        if self.program:
            items.insert(0, ("Clear console", self.clear_console))
        items.insert(0, ("Console", self.show_console))
        if self.program and self.program.path:
            items.insert(0, ("Output", self.show_output))
        if self.buffer.python or not self.buffer.path:
            items.insert(0, ("Run", self.run_file))
        n = [i for i, item in enumerate(items) if item[0].startswith(at)]
        self.panel = Menu("TildaText", items, at=n[0])

    def _file_menu(self):
        items = [("Save", self.save), ("Save as", self.save_as), ("Open", self.open), ("New", self.new),
                 ("Close", self.close)]
        if len(self.opened) > 1:
            items.append(("Open files: %d" % len(self.opened), self._open_files))
        self.panel = Menu("File", items, lambda: self._menu("File"))

    def _open_files(self):
        def go(view):
            self._close_panel()
            self._show(view)
        names = [view.buffer.name() for view in self.opened]
        items = []
        for view, name in zip(self.opened, names):
            b = view.buffer
            text = name + ("*" if b.modified else "")
            if b.path and names.count(name) > 1:
                text += "  " + files.parent(b.path)
            items.append((text, lambda view=view: go(view)))
        self.panel = Menu("Open files", items, self._file_menu, self.opened.index(self.view))

    def _edit_menu(self):
        b = self.buffer
        items = []
        if b.undos:
            items.append(("Undo", self.undo))
        if b.redos:
            items.append(("Redo", lambda: self.undo(True)))
        at = len(items)  # to go on copying or cutting: that line
        copying, cutting = self._goes_on("copy"), self._goes_on("cut")
        if b.selection():
            items += [("Copy selection", self.copy), ("Cut selection", self.cut)]
        else:
            items.append(("Copy next line" if copying else "Copy line", self.copy))
            items.append(("Cut next line" if cutting else "Cut line", self.cut))
        if self.clip:
            items.append(("Paste", self.paste))
        if b.python and b.lines[b.row][:b.col][-1:].strip():  # for a keyboard without Tab
            items.append(("Complete word", self._complete_from_menu))
        items.append(("Find", self.find))
        if self.sought:
            items.append(("Find next", self.find_next))
        items.append(("Go to line", self.go_to_line))
        self.panel = Menu("Edit", items, lambda: self._menu("Edit"),
                          at if copying else at + 1 if cutting else 0)

    def _list_keys(self):
        self.panel = Menu("Keys", [(text, lambda: None) for text in KEYS], lambda: self._menu("Keys"))

    def _settings(self, at=0):
        choices = (("Text size", "size", tuple(SIZES)), ("Line numbers", "numbers", ("ON", "OFF")),
                   ("Monitor", "style", STYLES))

        def step(at, name, values):
            value = values[(values.index(self.options[name]) + 1) % len(values)]
            self._set_option(name, value)
            if name == "style" and self.monitor:
                self.monitor.style(STYLES.index(value))
            self._settings(at)
        sizes = [("%s: %s" % (label, self.options[name]), lambda i=i, n=name, v=values: step(i, n, v))
                 for i, (label, name, values) in enumerate(choices)]
        self.panel = Menu("Settings", sizes, lambda: self._menu("Settings"), at)

    # ---- keys ------------------------------------------------------------

    def _up(self, event):
        name = event.button.name
        if name == "CLICK":
            self._drop()
        for kind in ("CONFIRM", "CANCEL"):
            if BUTTON_TYPES[kind] in event.button:
                self.pressed.pop(kind, None)
        if name == "SHIFT":
            self.shift = False
        elif name in ("CTRL", "LCTRL"):
            self.ctrl = False
        elif name == "FN":
            self.fn = False
        elif name == "SOLDERPARTY":
            self.logo = False
        elif self.held and self.held_name == PAGES.get(name, name):
            self.held = None

    def _down(self, event):
        button = event.button
        self.held = None
        if button.find_parent_in_group("Mouse") is not None:
            self._mouse(button)
            return
        if button.find_parent_in_group("Keyboard") is None:
            self._badge_button(button)
            return
        if self.monitor:
            self.drag = self.clicked = None
            self.monitor.pointer = None  # out of the way of the typing, until the mouse moves
        name = PAGES.get(button.name, button.name)
        if name == "SHIFT":  # sent just before the key it goes with
            self.shift = True
            return
        if name in ("CTRL", "LCTRL"):
            self.ctrl = True
            return
        if name == "FN":
            self.fn = True
            return
        if name in ("LSHIFT", "RSHIFT"):  # held; the SHIFT above is what counts
            return
        if self.fn and name in LIGHTS:
            return  # sets the keyboard's lights
        if name == "SOLDERPARTY":
            self.logo = True
            return
        shift, self.shift = self.shift, False
        ctrl, self.held_name = self.ctrl, name
        if self.logo:
            name, ctrl = ("TAB", True) if name == "TAB" else (LOGO.get(name), False)
            if not name:
                return
        self._do_key(name, shift, ctrl)
        if name in REPEAT:
            self.held = (name, shift, ctrl)
            self.repeat_at = time.ticks_add(time.ticks_ms(), REPEAT_AFTER)

    def _mouse_moved(self, event):
        """The pointer, only on the monitor."""
        if not self.monitor:
            return
        if event.dx or event.dy:
            self._move_pointer(event)
            if self.drag:
                self._drag_on()
        if not event.buttons & 1:
            self._drop()

    def _drop(self):
        """The mouse button is up."""
        self.drag = None
        if self.panel and self.panel.full:
            self.panel.let_go()

    def _move_pointer(self, event):
        from .monitor import CELL_H, CELL_W, COLS, ROWS
        wide, high = COLS * CELL_W * MOUSE_STEPS, ROWS * CELL_H * MOUSE_STEPS
        if self.mouse_x is None:
            self.mouse_x, self.mouse_y = wide // 2, high // 2
        self.mouse_x = max(0, min(wide - 1, self.mouse_x + event.dx))
        self.mouse_y = max(0, min(high - 1, self.mouse_y + event.dy))
        self._show_pointer()

    def _show_pointer(self):
        from .monitor import CELL_H, CELL_W
        self.monitor.pointer = (self.mouse_y // (CELL_H * MOUSE_STEPS), self.mouse_x // (CELL_W * MOUSE_STEPS))

    def _drag_on(self):
        """Select from where the button went down to the pointer. At an edge, a bit beyond it."""
        from .monitor import COLS, TEXT_ROWS
        b = self.buffer
        if self.panel is not self.drag_in:  # another page opened meanwhile
            self.drag = None
            return
        row, col = self.monitor.pointer
        if self.panel:
            self.panel.drag(self.drag, row - 1, col, TEXT_ROWS)
            self.drag_at = time.ticks_ms()
            self.changed = True
            return
        before = b.row, b.col
        self.view.click(row - 1, (-1 if col == 0 else COLS if col == COLS - 1 else col) - self.gutter, True)
        b.anchor = self.drag if self.drag != (b.row, b.col) else None
        self.drag_at = time.ticks_ms()
        if before != (b.row, b.col):
            self.blink_from = self.drag_at
            self.changed = True

    def _at_edge(self):
        from .monitor import COLS, ROWS
        row, col = self.monitor.pointer
        return row in (0, ROWS - 1) or not self.panel and not self.buffer.wrap and (col < max(1, self.gutter) or col == COLS - 1)

    def _click(self):
        """The left button, at the pointer."""
        from .monitor import ROWS
        self._show_pointer()
        row, col = self.monitor.pointer
        page = self.panel
        last, self.clicked = self.clicked, None
        now = time.ticks_ms()
        double = last and time.ticks_diff(now, last[0]) < DOUBLE_MS and row == last[1] and abs(col - last[2]) <= 1
        if row == ROWS - 1 and page and page.full and page.selection():
            page.anchor = None  # the line said how much is selected
            self.changed = True
        elif row == ROWS - 1 and (not page or page.full):  # the bottom line says what a key does: do that
            if not page or "Escape" in page.status():
                self._do_key("ESCAPE")
            elif page.status().startswith("Enter"):
                self._do_key("ENTER")
        elif not page:
            if 0 < row < ROWS - 1:
                b = self.buffer
                self.taking = b.anchor = None
                self.view.click(row - 1, col - self.gutter)
                if double and b.select_word():
                    self.drag = None  # a shake of the hand must not lose the word
                else:
                    self.drag, self.drag_in, self.clicked = (b.row, b.col), None, (now, row, col)
                self.changed = True
        elif page.full:
            if row and page.places:
                if double and page.click(row - 1, col, True):
                    self.drag = None
                else:
                    page.click(row - 1, col)
                    self.drag, self.drag_in, self.clicked = page.anchor, page, (now, row, col)
                self.changed = True
        elif isinstance(page, Menu) and self.monitor.box and not self.changed:  # the menu on the screen
            top, left, wide, lines = self.monitor.box
            if left <= col < left + wide and top - 2 <= row < top + lines:
                if row >= top:
                    page.at = page.top + row - top
                    self._do_key("ENTER")
            else:  # beside the menu
                self._do_key("ESCAPE")

    def _mouse(self, button):
        """The wheel moves the cursor; a click picks in a menu, or with the pointer what it
        is on; the right button is Escape."""
        if BUTTON_TYPES["CANCEL"] in button:
            self._do_key("ESCAPE")
        elif BUTTON_TYPES["CONFIRM"] in button:
            if self.monitor and self.mouse_x is not None:
                self._click()
            elif self.panel:
                self._do_key("ENTER")
        else:
            for name in ("UP", "DOWN"):
                if BUTTON_TYPES[name] in button and self.panel and self.panel.full:
                    self.panel.scroll(WHEEL_LINES if name == "UP" else -WHEEL_LINES)
                    self.changed = True
                elif BUTTON_TYPES[name] in button:
                    for _ in range(1 if self.panel else WHEEL_LINES):
                        self._do_key(name)

    def _badge_button(self, button):
        for name in ("CANCEL", "CONFIRM", "UP", "DOWN", "LEFT", "RIGHT"):
            if BUTTON_TYPES[name] in button:
                break
        else:
            return
        if name in ("CONFIRM", "CANCEL"):  # held: it must not go on to the next page too
            now = time.ticks_ms()
            before = self.pressed.get(name)
            self.pressed[name] = now
            if before is not None and time.ticks_diff(now, before) < HELD_MS:
                return
        if self.panel:
            self._do_key({"CANCEL": "ESCAPE", "CONFIRM": "ENTER"}.get(name, name))
        elif name == "CANCEL":
            self.leave()
        elif name == "CONFIRM":
            self._menu()
        else:
            self._do_key({"UP": "TRIANGLE", "DOWN": "CROSS"}.get(name, name))
        self.changed = True

    def _do_key(self, name, shift=False, ctrl=False):
        """One key, shown on the screen afterwards. An error must not lose the text."""
        self.changed = True
        self.blink_from = time.ticks_ms()
        if name == "SPACE":
            name = " "
        elif len(name) == 1 and "A" <= name <= "Z" and not shift:
            name = name.lower()
        try:
            if name in SHAPES and not ctrl and self._shape_key(name, shift):
                pass
            elif self.panel:
                if name == "ESCAPE" and self.panel.full and self.panel.selection():
                    self.panel.anchor = None  # first this, then stop or go back
                elif name == "ESCAPE":
                    (self.panel.back or self._close_panel)()
                elif ctrl and self.panel.full and name.lower() in ("r", "k"):
                    self.run_file() if name.lower() == "r" else self.show_console()
                elif ctrl and self.panel.full and name.lower() == "c":
                    text = self.panel.selected()
                    if text:
                        self.clip, self.clip_part, self.taking = text, True, None
                        self._say_clip("copied")
                        self.panel.anchor = None  # and the output moves on
                    else:
                        self._say("Nothing selected")
                elif ctrl and self.panel.full and name.lower() == "v":
                    wrong = self.panel.paste(self.clip) if self.clip else "Nothing to paste"
                    if wrong:
                        self._say(wrong)
                    else:
                        self._say_clip("pasted")
                elif ctrl and self.panel.full and name == "TAB":
                    self.next_file(shift)
                elif name == "TAB" and not shift and self.panel is self.console and self._complete_console():
                    pass
                elif ctrl and len(name) == 1:
                    pass  # not a letter to type
                else:
                    if (shift or ctrl) and (self.panel.full or isinstance(self.panel, Prompt)):
                        name = SHIFTED.get(name, name)
                    self.panel.key(name)
            elif ctrl:
                self._ctrl_key(name, shift)
            else:
                self._edit_key(name, shift)
        except Exception as e:
            print("tildatext:", repr(e))
            self._say("Error: %s" % (str(e) or repr(e)))

    def _shape_key(self, name, shift):
        """Shortcuts. False for a menu or a prompt, which have no use for them."""
        page = self.panel
        if page and not page.full:
            return False
        if name in ("SQUARE", "CIRCLE"):  # these go between the editor, the output and the console
            here = None if not page else "CIRCLE" if page is self.console else "SQUARE"
            if name == "CIRCLE" and shift:
                self.clear_console()
            elif here == name:
                self._close_panel()
                if self.program.running():
                    self._say("Still running")
            elif name == "CIRCLE":
                self.show_console()
            elif not shift:
                self.run_file()
            elif self.program and self.program.path:
                self.show_output()
            else:
                self._say("Nothing run yet")
        elif page:
            return False
        elif name == "CLOUD":
            self.open() if shift else self.save()
        else:
            self.find() if shift else self.find_next()
        return True

    def _ctrl_key(self, name, shift=False):
        b = self.buffer
        if name == "Z":  # with shift
            name = "y"
        if name in ("UP", "DOWN", "LEFT", "RIGHT"):
            b.anchor = None
        if name == "TAB":
            self.next_file(shift)
            return
        action = {"z": self.undo, "y": lambda: self.undo(True), "r": self.run_file, "k": self.show_console,
                  "c": self.copy, "x": self.cut, "v": self.paste,
                  "f": self.find, "g": self.find_next, "l": self.go_to_line,
                  "s": self.save, "o": self.open, "n": self.new, "w": self.close, "UP": b.first, "DOWN": b.last,
                  "LEFT": b.home, "RIGHT": b.end}.get(name.lower() if len(name) == 1 else name)
        if action:
            self.view.want = None
            if name.lower() not in ("c", "x"):
                self.taking = None
            action()

    def _selection_key(self, name, shift):
        """A key while text is selected. False: the text isn't any more, so do as usual."""
        b = self.buffer
        first, last = b.selection()
        if len(name) == 1:
            b.replace([name])
        elif name in ("BACKSPACE", "DELETE"):
            b.replace([""])
        elif name == "ENTER":
            before = b.lines[first[0]][:first[1]]
            b.replace(["", before[:len(before) - len(before.lstrip())]])
        elif name in ("TAB", "UNTAB"):
            b.indent(shift or name == "UNTAB")
        elif name in ("LEFT", "RIGHT"):
            b.row, b.col = first if name == "LEFT" else last
            b.anchor = None
        else:
            b.anchor = None
            return False
        return True

    def _select(self, name):
        """Move the cursor, selecting from where it was, or from where the selection began."""
        b, view = self.buffer, self.view
        start = b.anchor or (b.row, b.col)
        self.taking = None
        if name in ("UP", "DOWN"):
            view.move(-1 if name == "UP" else 1)
        else:
            view.want = None
            {"LEFT": b.left, "RIGHT": b.right, "HOME": b.home, "END": b.end}[name]()
        b.anchor = start if start != (b.row, b.col) else None

    def _edit_key(self, name, shift):
        b, view = self.buffer, self.view
        if shift and name in SELECTS:
            self._select(name)
            return
        if name != "ESCAPE" and b.selection() and self._selection_key(name, shift):
            self.taking = view.want = None
            return
        if shift and name in ("TRIANGLE", "CROSS"):
            view.want = self.taking = None
            b.first() if name == "TRIANGLE" else b.last()
            return
        if shift:
            name = SHIFTED.get(name, name)
        if name != "ESCAPE":  # the menu can go on copying
            self.taking = None
        page = max(1, view.rows - 1)
        rows = {"UP": -1, "DOWN": 1, "TRIANGLE": -page, "CROSS": page}.get(name)
        if rows:
            view.move(rows)
            return
        view.want = None
        if len(name) == 1:
            b.insert(name)
        elif name == "ESCAPE":
            self._menu()
        else:
            if name == "TAB" and self.complete():
                return
            action = {"ENTER": b.newline, "BACKSPACE": b.backspace, "DELETE": b.delete, "TAB": b.tab,
                      "UNTAB": b.untab, "LEFT": b.left, "RIGHT": b.right, "HOME": b.home,
                      "END": b.end}.get(name)
            if action:
                action()

    # ---- the screen ------------------------------------------------------

    async def run(self, render_update):
        """As the firmware's, with a shorter wait, so that typing shows sooner."""
        while True:
            if self.update(0):
                await render_update()
            else:
                await asyncio.sleep_ms(5 if self.monitor else 15)

    def update(self, delta):
        """True if the badge's screen needs drawing."""
        now = time.ticks_ms()
        if self.held and time.ticks_diff(now, self.repeat_at) >= 0:
            self.repeat_at = time.ticks_add(now, REPEAT_EVERY)
            self._do_key(*self.held)
        if (self.drag and self.monitor and self.monitor.pointer and time.ticks_diff(now, self.drag_at) >= DRAG_MS
                and self._at_edge()):
            self._drag_on()
        if self.message and time.ticks_diff(now, self.message_at) >= MESSAGE_MS:
            self.message = ""
            self.changed = True
        if self.panel and self.panel.full and time.ticks_diff(now, self.shown_at) >= OUTPUT_MS:
            p = self.program
            state = (p.out.version, p.state, p.stopping)
            if state != self.shown:
                self.shown, self.shown_at = state, now
                self.changed = True
        blink = (time.ticks_diff(now, self.blink_from) // BLINK_MS) % 2 == 1
        draw = self.changed or blink != self.blink
        self.blink = blink
        changed, self.changed = self.changed, False
        if changed:
            self._fit()
            self.view.follow()
        if self.monitor:
            try:
                if changed:
                    self._show_monitor()
                self.monitor.pump()
                self.stale = self.stale or changed
                draw = self.stale and time.ticks_diff(now, self.blink_from) >= PAUSE_MS
                if draw:
                    self.stale = False
            except Exception as e:  # unplugged: carry on with the badge's screen
                self._lost_monitor(e)
                self.changed, draw = True, True
        return draw

    def _selection(self):
        """What is selected, in words, or None."""
        selection = self.buffer.selection()
        if not selection:
            return None
        (row, col), (last, end) = selection
        if row == last:
            return "%d character%s" % (end - col, "" if end - col == 1 else "s")
        if not end:
            last -= 1  # up to the end of the line before
        return "Line %d" % (row + 1) if row == last else "Lines %d to %d" % (row + 1, last + 1)

    def _status(self):
        b = self.buffer
        selection = self._selection()
        if selection and not self.message:
            return selection + " selected"
        return self.message or "Line %d of %d, column %d" % (b.row + 1, len(b.lines), b.col + 1)

    def _title(self):
        title = self.buffer.name() + ("*" if self.buffer.modified else "")
        if len(self.opened) > 1:
            title = "%d/%d %s" % (self.opened.index(self.view) + 1, len(self.opened), title)
        return title

    def _show_monitor(self):
        from .monitor import COLS, TEXT_ROWS, bar, layout
        self.monitor.box = None
        if self.panel and self.panel.full:
            rows, cursor = self.panel.rows(COLS, TEXT_ROWS)
            rows = [("text", "", ((0, text, kind),), 0) + ((mark,) if mark else ())
                    for (text, kind), mark in zip(rows, self.panel.marks())]
            rows += [("text", "", (), 0)] * (TEXT_ROWS - len(rows))
            self.monitor.show([bar(" " + self.panel.title())] + rows
                              + [bar(" " + (self.message or self.panel.chosen() or self.panel.status()))],
                              (cursor[0] + 1, cursor[1]) if cursor else None)
            return
        panel = None
        if self.panel:
            if isinstance(self.panel, Prompt):
                lines, picked, typed = self.panel.shown(4, COLS - 10)
            else:
                lines, picked, typed = self.panel.shown(20)
            panel = (self.panel.title, lines, picked, typed)
        title = " %s   %s" % (self._title(), self.buffer.path or "not saved yet")
        rows, cursor, self.monitor.box = layout(self.buffer, self.view, self.gutter, title,
                              " %s   Escape: menu" % self._status(), panel)
        self.monitor.show(rows, cursor)

    def draw(self, ctx):
        ctx.save()
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        ratio = mono_ratio(ctx)
        ctx.text_baseline = ctx.MIDDLE
        if self.panel and self.panel.full:
            self._draw_output(ctx, ratio)
        elif self.panel:
            self._draw_panel(ctx, ratio)
        elif self.monitor:
            self._draw_info(ctx)
        else:
            self._draw_text(ctx, ratio)
        ctx.restore()
        self.draw_overlays(ctx)

    def _centred(self, ctx, y, size, colour, text, most):
        ctx.text_align = ctx.CENTER
        ctx.font_size = size
        ctx.rgb(*colour).move_to(0, y).text(text if len(text) <= most else text[:most - 2] + "..")

    def _draw_info(self, ctx):
        """The text is on the monitor: the badge says where we are."""
        b = self.buffer
        self._centred(ctx, -40, 20, HEAD, self._title(), 18)
        self._centred(ctx, -8, 16, BRIGHT, "Line %d of %d" % (b.row + 1, len(b.lines)), 22)
        self._centred(ctx, 14, 16, BRIGHT, "Column %d" % (b.col + 1), 22)
        self._centred(ctx, 52, 14, HEAD if self.message else DIM, self.message or "Text on the monitor", 24)

    def _draw_text(self, ctx, ratio):
        cols, rows, step = SIZES[self.options["size"]]
        cell = WIDTH / cols
        size = min(cell / ratio, step * 1.1)
        self._centred(ctx, -89, 14, HEAD, self._title(), 16)
        b = self.buffer
        status = self.message or self._selection() or "%d:%d" % (b.row + 1, b.col + 1)
        self._centred(ctx, 90, 13, HEAD if self.message else DIM, status, 17)
        ctx.text_align = ctx.LEFT
        ctx.font_size = size
        top = -(rows - 1) * step / 2
        x = LEFT + self.gutter * cell
        shown, cursor = self.view.shown()
        selection = b.selection()
        for n, (line, start, end) in enumerate(shown):
            y = top + n * step
            part = selection and picked_part(selection, line, start, end, len(b.lines[line]), self.view.cols)
            if part:
                ctx.rgb(0.15, 0.25, 0.55).rectangle(x + part[0] * cell, y - step / 2,
                                                    (part[1] - part[0]) * cell, step).fill()
            if self.gutter:
                number = str(line + 1)
                ctx.rgb(*DIM).move_to(LEFT + (self.gutter - 1 - len(number)) * cell, y).text(number)
            for col, text, kind in cut(b.pieces(b.lines[line], b.quote_at(line)), start, end):
                ctx.rgb(*COLOURS[kind]).move_to(x + col * cell, y).text(text.replace("\t", ">"))
        if cursor and not self.blink:
            ctx.rgb(*BRIGHT).rectangle(x + cursor[1] * cell, top + cursor[0] * step + size * 0.42, cell, 2).fill()

    def _draw_output(self, ctx, ratio):
        page = self.panel
        status = self.message or page.status()
        if self.monitor:
            self._centred(ctx, -20, 20, HEAD, page.title(), 18)
            self._centred(ctx, 14, 16, BRIGHT, status, 22)
            return
        cols, rows, step = SIZES[self.options["size"]]
        cell = WIDTH / cols
        size = min(cell / ratio, step * 1.1)
        self._centred(ctx, -89, 14, HEAD, page.title(), 18)
        self._centred(ctx, 90, 13, HEAD if self.message else DIM, status, 17)
        ctx.text_align = ctx.LEFT
        ctx.font_size = size
        top = -(rows - 1) * step / 2
        shown, cursor = page.rows(cols, rows)
        for n, (text, kind) in enumerate(shown):
            ctx.rgb(*COLOURS[kind]).move_to(LEFT, top + n * step).text(text)
        if cursor and not self.blink:
            ctx.rgb(*BRIGHT).rectangle(LEFT + cursor[1] * cell, top + cursor[0] * step + size * 0.42, cell, 2).fill()

    def _draw_panel(self, ctx, ratio):
        lines, picked, typed = self.panel.shown(PANEL_ROWS)
        cell, step = 168 / PANEL_COLS, 20
        self._centred(ctx, -88, 16, HEAD, self.panel.title[-16:], 16)
        ctx.text_align = ctx.LEFT
        ctx.font_size = min(cell / ratio, step)
        top = -(PANEL_ROWS - 1) * step / 2
        for n, text in enumerate(lines):
            y = top + n * step
            if n == picked:
                ctx.rgb(0.15, 0.25, 0.55).rectangle(-90, y - step / 2, 180, step).fill()
            if len(text) > PANEL_COLS:
                text = text[:PANEL_COLS - 2] + ".."
            ctx.rgb(*(BRIGHT if n == picked or typed is not None else COLOURS[0])).move_to(-84, y).text(text)
        if typed is not None and not self.blink:
            ctx.rgb(*BRIGHT).rectangle(-84 + typed * cell, top + 8, cell, 2).fill()
        if self.message:
            self._centred(ctx, 90, 13, HEAD, self.message, 17)


__app_export__ = TildaTextApp
