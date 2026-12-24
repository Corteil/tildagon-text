"""Stand-ins for the badge's modules, so that the app runs on a computer."""
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
now = [0]  # the badge's clock, in ms: tests move it on
time.ticks_ms = lambda: now[0]
time.ticks_add = lambda a, b: a + b
time.ticks_diff = lambda a, b: a - b
time.sleep_ms = lambda ms: time.sleep(ms / 1000)
store = {}
handlers = {}


def module(name, **items):
    m = types.ModuleType(name)
    m.__dict__.update(items)
    sys.modules[name] = m
    return m


class Button:
    def __init__(self, name, group, parent=None):
        self.name, self.group, self.parent = name, group, parent

    def __contains__(self, other):
        return other is self or (self.parent is not None and other in self.parent)

    def find_parent_in_group(self, group):
        if self.group == group:
            return self
        return self.parent.find_parent_in_group(group) if self.parent else None


TYPES = {n: Button(n, "System") for n in ("UP", "DOWN", "LEFT", "RIGHT", "CONFIRM", "CANCEL")}
PARENTS = {"ESCAPE": "CANCEL", "ENTER": "CONFIRM", "UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT",
           "RIGHT": "RIGHT"}


class Event:
    def __init__(self, button=None, app=None):
        self.button, self.app = button, app


class Down(Event):
    pass


class Up(Event):
    pass


class Pop(Event):
    pass


class Push(Event):
    pass


class Start(Event):
    def __init__(self, app, foreground=False):
        self.app, self.foreground, self.button = app, foreground, None


class Stop(Event):
    def __init__(self, app):
        super().__init__(app=app)


class App:
    def __init__(self):
        self.minimised = 0

    def draw(self, ctx):
        pass

    async def run(self, render_update):
        pass

    async def background_task(self):
        pass

    def minimise(self):
        self.minimised += 1
        emit(Pop(app=self))

    def draw_overlays(self, ctx):
        pass


started = []


def emit(event):
    if isinstance(event, Start):
        started.append(event.app)
    for kind, handler in list(handlers.items()):
        if isinstance(event, kind):
            handler(event)


class Ctx:
    """Accepts any drawing, and keeps the text."""
    LEFT, CENTER, MIDDLE = "left", "center", "middle"

    def __init__(self):
        self.words = []

    def text_width(self, text):
        return 60 * len(text)

    def text(self, text):
        self.words.append(text)
        return self

    def __getattr__(self, name):
        return lambda *a: self


class Screen:
    """What the hexpansion shows, from the calls TextMode gets."""
    made = []
    missing = False

    def __init__(self):
        if Screen.missing:
            raise OSError("no HDMI hexpansion found")
        self.grid = [bytearray(b" \x07" * 80) for _ in range(30)]
        self.at, self.open, self.sent, self.moves, self.unplugged = None, True, 0, 0, False
        Screen.made.append(self)

    def _used(self):
        assert self.open, "used after close()"
        if self.unplugged:
            raise OSError(19)

    def clear(self, colour):
        self.grid = [bytearray(bytes((32, colour)) * 80) for _ in range(30)]

    def style(self, *style):
        self.colours = style

    def cells(self, col, row, data):
        self._used()
        assert len(data) + 3 <= 192 and len(data) % 2 == 0 and col * 2 + len(data) <= 160 and data
        self.grid[row][col * 2:col * 2 + len(data)] = data
        self.sent += len(data)

    def scroll(self, lines, top, bottom, colour):
        self._used()
        blank = bytearray(bytes((32, colour)) * 80)
        part = self.grid[top:bottom + 1]
        self.grid[top:bottom + 1] = part[1:] + [blank] if lines == 1 else [blank] + part[:-1]
        self.moves += 1

    def cursor(self, col, row, visible):
        self._used()
        self.at = (row, col) if visible else None

    def close(self):
        self.open = False

    def text(self, row):
        return self.grid[row][::2].decode().rstrip()


class Mouse(Event):
    def __init__(self, dx=0, dy=0, buttons=0):
        self.dx, self.dy, self.wheel, self.buttons, self.button = dx, dy, 0, buttons, None


def click(name="CLICK", parent="CONFIRM"):
    b = Button(name, "Mouse", TYPES[parent])
    emit(Down(b))
    emit(Up(b))


def hold(down):
    """The left button down, or up."""
    b = Button("CLICK", "Mouse", TYPES["CONFIRM"])
    emit(Down(b) if down else Up(b))


module("app", App=App)
module("events")
module("events.input", BUTTON_TYPES=TYPES, ButtonDownEvent=Down, ButtonUpEvent=Up)
module("events.mouse", MouseEvent=Mouse)
module("system")
module("system.eventbus", eventbus=types.SimpleNamespace(
    emit=emit, on=lambda kind, handler, app: handlers.__setitem__(kind, handler)))
module("system.scheduler")
module("system.scheduler.events", RequestForegroundPopEvent=Pop, RequestForegroundPushEvent=Push,
       RequestStartAppEvent=Start, RequestStopAppEvent=Stop)
module("settings", get=lambda k, d=None: store.get(k, d), set=store.__setitem__, save=lambda: None)
module("tildatext").__path__ = [ROOT]
module("tildatext.textmode", TextMode=Screen, COLS=80, ROWS=30, FULL=0, MONO=0)
os.sync = lambda: None


def key(name, shift=False, ctrl=False):
    """A press as the keyboard sends it: capitals come with a SHIFT of their own."""
    kbd = lambda n: Button(n, "Keyboard", TYPES.get(PARENTS.get(n)))
    if ctrl:
        emit(Down(kbd("LCTRL")))
    if shift:
        emit(Down(kbd("LSHIFT")))
        emit(Down(kbd("SHIFT")))
    emit(Down(kbd(name)))
    if shift:
        emit(Up(kbd("SHIFT")))
        emit(Up(kbd("LSHIFT")))
    emit(Up(kbd(name)))
    if ctrl:
        emit(Up(kbd("LCTRL")))


def badge(name):
    b = Button(name, "Frontboard", TYPES[name])
    emit(Down(b))
    emit(Up(b))


def typed(text):
    for c in text:
        if c == "\n":
            key("ENTER")
        elif c == " ":
            key("SPACE")
        else:
            key(c.upper(), shift=c.isalpha() and c.isupper())
