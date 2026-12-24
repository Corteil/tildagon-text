"""Runs a Python file from the editor. No badge imports, except to start a badge app.

A plain program runs in a thread of its own, so the editor carries on. It can be stopped
when it prints, sleeps or asks for input: nothing can stop a thread from outside.
A badge app (a file with __app_export__) is started as the launcher would.
"""
import _thread
import gc
import io
import sys
import time

PLAIN, ERROR = 0, 1       # how a line of output is coloured, as in highlight.py
MOST_LINES = 300
MOST_WIDE = 400           # a longer line is cut in two, so print(end="") can't grow for ever
STACKS = (16384, 8192, 0)  # bytes, tried in turn; 0 is the default
SLICE_MS = 50             # how often a sleeping program looks whether to stop
BREATHE_MS = 20           # a busy program lets the editor in this often, when it prints
BLOCKS = ("if", "while", "for", "try", "with", "def", "class", "async")
APP_FOLDERS = ("apps/", "sdcard_apps/")


class Stop(BaseException):
    """Raised inside a program to end it."""


class Output:
    """The last lines printed: [(text, kind)]."""

    def __init__(self):
        self.lines = [("", PLAIN)]
        self.count = 1      # lines ever started
        self.kept = (0, self.lines)  # how many came before the first one kept, and the lines:
        # together, for a reader in another thread
        self.version = 0    # goes up with every change

    def write(self, text, kind=PLAIN):
        parts = text.replace("\r", "").replace("\t", "    ").split("\n")
        for i, part in enumerate(parts):
            if i:
                self._new_line()
            while part:
                have = self.lines[-1][0]
                room = MOST_WIDE - len(have)
                if room <= 0:
                    self._new_line()
                    continue
                self.lines[-1] = (have + part[:room], kind)
                part = part[room:]
        self.version += 1

    def _new_line(self):
        self.lines.append(("", PLAIN))
        self.count += 1
        if len(self.lines) > MOST_LINES + 50:  # not for every line: moving them takes time
            first = self.kept[0] + len(self.lines) - MOST_LINES
            self.lines = self.lines[-MOST_LINES:]
            self.kept = (first, self.lines)

    def fresh_line(self):
        if self.lines[-1][0]:
            self.write("\n")

    def print(self, *args, sep=" ", end="\n", file=None, flush=False):
        if file is not None:
            print(*args, sep=sep, end=end, file=file)
            return
        text = io.StringIO()
        print(*args, sep=sep, end=end, file=text)
        self.write(text.getvalue())


def is_app(text):
    return text.startswith("__app_export__") or "\n__app_export__" in text


def scan(text):
    """(the quote left open at the end or "", brackets left open, whether it ends in a comment)"""
    quote, depth, comment, i = "", 0, False, 0
    while i < len(text):
        c = text[i]
        if comment:
            comment = c != "\n"
        elif quote:
            if c == "\\":
                i += 1
            elif text[i:i + len(quote)] == quote:
                i += len(quote) - 1
                quote = ""
            elif c == "\n" and len(quote) == 1:
                break  # an error, for the compiler to explain
        elif c in "\"'":
            quote = c * 3 if text[i:i + 3] == c * 3 else c
            i += len(quote) - 1
        elif c == "#":
            comment = True
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        i += 1
    return quote, depth, comment


def unfinished(text):
    """Whether Python's prompt would go on with "..." after this."""
    quote, depth, comment = scan(text)
    if len(quote) == 3 or (depth > 0 and not quote):
        return True
    if text.endswith("\\") and not comment:
        return True
    n = 0
    while n < len(text) and (text[n].isalpha() or text[n].isdigit() or text[n] == "_"):
        n += 1
    block = text[:1] == "@" or text[:n] in BLOCKS
    return block and text.rsplit("\n", 1)[-1].strip() != ""  # an empty line ends it


def explain(e, path):
    """(lines of the traceback, the last line number in the file at path or None)"""
    text = io.StringIO()
    if hasattr(sys, "print_exception"):
        sys.print_exception(e, text)
    else:  # on a computer
        import traceback
        traceback.print_exception(type(e), e, e.__traceback__, file=text)
    found, number, same = [], None, 0
    here = 'File "%s", line ' % path
    for line in text.getvalue().split("\n"):
        line = line.strip()
        if not line or line.startswith("Traceback"):
            continue
        if line.startswith("File ") and "runner." in line.split('"')[1].rsplit("/", 1)[-1]:
            continue  # this file, which started it
        if line.startswith(here):
            digits = line[len(here):].split(",")[0]
            if digits.isdigit():
                number = int(digits)
            line = line.replace(path, path.rsplit("/", 1)[-1])
        if found and line == found[-1]:
            same += 1  # a function that calls itself
            continue
        if same:
            found.append("(%d more the same)" % same)
            same = 0
        found.append(line)
    return found, number


class Wrapped:
    """Stands in for a module while a program runs. Only the program sees a difference:
    other parts of the badge that import it meanwhile get the real thing."""

    def __init__(self, real, program, changed):
        self._real, self._program, self._changed = real, program, changed

    def __getattr__(self, name):
        if name in self._changed and self._program.is_me():
            return self._changed[name]
        return getattr(self._real, name)


def _no_asyncio(*args, **kwargs):
    # asyncio has one list of tasks for the whole badge: run() here would run the badge's
    raise RuntimeError("asyncio only works in a badge app")


class Folder:
    """Lets a file import the ones beside it, as they are now rather than as last run."""

    def __init__(self, path, afresh=True):
        self.folder = path.rsplit("/", 1)[0]
        self.added = False
        ours = __file__.rsplit("/", 1)[0].lstrip("/") if "/" in __file__ else ""
        name = self.folder.lstrip("/")
        package = module_name(path).rpartition(".")[0]
        if afresh and name and name != ours:
            for module in list(sys.modules):
                source = getattr(sys.modules[module], "__file__", None)
                beside = source and "/" in source and source.rsplit("/", 1)[0].lstrip("/") == name
                # a folder without __init__.py has no __file__, and remembers its modules
                if beside or (package and (module == package or module.startswith(package + "."))):
                    del sys.modules[module]
        if self.folder and self.folder not in sys.path:
            sys.path.append(self.folder)
            self.added = True

    def close(self):
        if self.added and self.folder in sys.path:
            sys.path.remove(self.folder)
        self.added = False


class Program:
    """One run of a file. state: running, finished, stopped or error."""

    def __init__(self, path, text):
        self.path, self.text = path, text
        self.out = Output()
        self.state = "running"
        self.line = None          # where the error was
        self.stopping = False
        self.asking = False       # it waits in input()
        self.answers = []         # lines typed that no input() has taken yet
        self.ident = None
        self.breath = time.ticks_ms()
        self.space = {}           # its variables, kept for the console

    def running(self):
        return self.state == "running"

    def is_me(self):
        return self.ident is not None and _thread.get_ident() == self.ident

    def failed(self, e):
        lines, self.line = explain(e, self.path)
        self.out.fresh_line()
        self.out.write("\n".join(lines) + "\n", ERROR)
        self.state = "error"


class Script(Program):
    where = ""  # a path in the folder it imports from

    def start(self):
        self.space = {"__name__": "__main__", "__file__": self.path}
        self._begin(self._whole_file, Folder(self.path))

    def enter(self, text):
        """Run what was typed in the console."""
        self._begin(lambda: self._entered(text), Folder(self.where or self.path, False))

    def _whole_file(self):
        code = compile(self.text, self.path, "exec")
        self.text = None
        exec(code, self.space)

    def _entered(self, text):
        try:
            code = compile(text, "<stdin>", "eval")
        except SyntaxError:
            code = None  # not a value: a statement, or a mistake
        if code is None:
            exec(compile(text, "<stdin>", "exec"), self.space)
            return
        value = eval(code, self.space)
        if value is not None:
            self.space["_"] = value
            self.out.fresh_line()
            self.out.print(repr(value))

    def _begin(self, work, folder):
        self.state, self.line = "running", None
        self.stopping = self.asking = False
        self.answers = []
        self.space["print"], self.space["input"] = self._print, self._input
        changed = self._change_modules()

        def end():
            for name, old, new in changed:
                if sys.modules.get(name) is new:
                    if old is None:
                        del sys.modules[name]
                    else:
                        sys.modules[name] = old
            folder.close()

        problem = None
        for size in STACKS:
            try:
                before = _thread.stack_size(size)
                try:
                    _thread.start_new_thread(self._go, (work, end))
                finally:
                    _thread.stack_size(before)
                return
            except (OSError, RuntimeError, MemoryError, ValueError) as e:
                problem = e
        end()
        self.failed(problem)

    def stop(self):
        self.stopping = True

    def _change_modules(self):
        import asyncio
        blocked = {name: _no_asyncio for name in ("run", "create_task", "get_event_loop",
                                                  "new_event_loop", "run_until_complete")}
        changed = []
        for name, real, new in (("time", time, {"sleep": self._sleep, "sleep_ms": self._sleep_ms}),
                                ("asyncio", asyncio, blocked)):
            old = sys.modules.get(name)
            sys.modules[name] = Wrapped(real, self, new)
            changed.append((name, old, sys.modules[name]))
        return changed

    def _go(self, work, end):
        self.ident = _thread.get_ident()
        whole_file = self.text is not None
        try:
            work()
            state = "finished"
        except Stop:
            state = "stopped"
        except SystemExit:
            state = "finished"
        except BaseException as e:
            state = None
            problem = e
        self.ident = None
        self.asking = False
        end()
        if whole_file:
            gc.collect()
        if state:
            self.state = state
        else:
            try:
                self.failed(problem)
            except Exception:  # no memory left even for the traceback
                self.state = "error"
        self.out.version += 1

    # ---- what the program is given ---------------------------------------

    def _check(self):
        if self.is_me():
            if self.stopping:
                raise Stop()
            if time.ticks_diff(time.ticks_ms(), self.breath) >= BREATHE_MS:
                time.sleep_ms(1)
                self.breath = time.ticks_ms()

    def _print(self, *args, **kwargs):
        self._check()
        self.out.print(*args, **kwargs)

    def _sleep_ms(self, ms):
        end = time.ticks_add(time.ticks_ms(), int(ms))
        while True:
            if self.stopping:
                raise Stop()
            left = time.ticks_diff(end, time.ticks_ms())
            if left <= 0:
                return
            time.sleep_ms(min(left, SLICE_MS))

    def _sleep(self, seconds):
        self._sleep_ms(seconds * 1000)

    def _input(self, prompt=""):
        self._check()
        if not self.is_me():
            raise RuntimeError("input() only works in the main program")
        self.out.print(prompt, end="")
        self.asking = True
        self.out.version += 1
        try:
            while not self.answers:
                self._sleep_ms(SLICE_MS)
        finally:
            self.asking = False
        return self.answers.pop(0)


def module_name(path):
    """The name the launcher would import an app's file by."""
    for root in ["/"] + sys.path:
        root = root.rstrip("/") + "/"
        if path.startswith(root) and path[len(root):].startswith(APP_FOLDERS):
            return path[len(root):].rsplit(".", 1)[0].replace("/", ".")
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[0]


class BadgeApp(Program):
    """A badge app started from its text. Its own print() comes to the output."""

    def start(self):
        self.app = None
        self.folder = Folder(self.path)
        space = self.space = {"__name__": module_name(self.path), "__file__": self.path,
                              "print": self.out.print}
        try:
            code = compile(self.text, self.path, "exec")
            self.text = None
            exec(code, space)
            self.app = space["__app_export__"]()
            self._watch()
        except (Exception, SystemExit) as e:  # sys.exit() in the file must not end the editor
            self.app = None
            self.folder.close()
            self.failed(e)
            return
        from system.eventbus import eventbus
        from system.scheduler.events import RequestStartAppEvent
        eventbus.emit(RequestStartAppEvent(self.app, foreground=True))

    def _watch(self):
        """Keep the traceback if the app crashes. The badge then stops the app as usual."""
        app = self.app
        draw, run, background = app.draw, app.run, app.background_task

        def watched_draw(ctx):
            try:
                draw(ctx)
            except Exception as e:
                self.failed(e)
                raise

        async def watched_run(render_update):
            try:
                await run(render_update)
            except Exception as e:
                self.failed(e)
                raise

        async def watched_background():
            try:
                await background()
            except Exception as e:
                self.failed(e)
                raise
        app.draw, app.run, app.background_task = watched_draw, watched_run, watched_background

    def ended(self):
        """The app has gone."""
        if self.state == "running":
            self.state = "finished"
        self.app = None
        self.folder.close()
        self.out.version += 1
        gc.collect()


def console(program, folder):
    """What a console works on: the last program, or an empty one that imports from folder."""
    if isinstance(program, Script):
        return program
    script = Script(program.path if program else "", None)
    script.state = "finished"
    if program:  # a badge app: its classes and output
        script.space, script.out = program.space, program.out
        script.state, script.line = program.state, program.line
    else:
        script.space["__name__"] = "__main__"
        script.where = folder.rstrip("/") + "/console.py"
        Folder(script.where).close()  # imports are the files as they are now
    return script


def start(path, text):
    program = (BadgeApp if is_app(text) else Script)(path, text)
    program.start()
    return program
