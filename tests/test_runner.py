"""Running programs. On a computer: python3 tests/test_runner.py
and with the badge's own interpreter: micropython tests/test_runner.py"""
import os
import sys
import time

HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
sys.path.insert(0, HERE + "/..")
if not hasattr(time, "ticks_ms"):
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
    time.ticks_add = lambda a, b: a + b
    time.ticks_diff = lambda a, b: a - b
    time.sleep_ms = lambda ms: time.sleep(ms / 1000)
import runner  # noqa: E402

DIR = "/tmp/tildatext_test"
bad = []


def check(name, good, shown=""):
    if not good:
        bad.append(name)
        print("FAIL", name, shown)


def write(name, text):
    with open(DIR + "/" + name, "w") as f:
        f.write(text)
    return DIR + "/" + name


def begin(text, name="prog.py"):
    return runner.start(write(name, text), text)


def wait(p, ms=5000, until=None):
    end = time.ticks_add(time.ticks_ms(), ms)
    while (p.running() if until is None else not until()):
        if time.ticks_diff(end, time.ticks_ms()) < 0:
            return False
        time.sleep_ms(5)
    return True


def lines(p):
    return [text for text, _ in p.out.lines if text]


def test_print():
    p = begin("print('a', 2, sep='-')\nprint('b', end='')\nprint('c\\n\\td')\nprint(__name__, __file__)")
    check("ends", wait(p) and p.state == "finished", p.state)
    check("prints", lines(p) == ["a-2", "bc", "    d", "__main__ " + p.path], lines(p))


def test_errors():
    p = begin("def f(x):\n    return 1 / x\n\nf(0)\n")
    wait(p)
    check("error", p.state == "error" and p.line == 2, (p.state, p.line))
    check("error text", lines(p)[-1].startswith("ZeroDivisionError") and "runner" not in str(lines(p))
          and any(text.startswith('File "prog.py", line 4') for text in lines(p)), lines(p))
    p = begin("x = 1\nfor\n")
    wait(p)
    check("syntax error", p.line == 2 and "SyntaxError" in lines(p)[-1], (p.line, lines(p)))
    p = begin("print('before', end='')\nimport nosuchmodule")
    wait(p)
    check("import error", p.line == 2 and lines(p)[0] == "before", (p.line, lines(p)))
    p = begin("def f():\n    f()\nf()")
    wait(p)
    check("endless recursion is short", p.state == "error" and len(p.out.lines) < 20, len(p.out.lines))
    p = begin("import sys\nprint('x')\nsys.exit()\nprint('y')")
    wait(p)
    check("sys.exit", p.state == "finished" and lines(p) == ["x"], lines(p))


def test_stop():
    for name, text in (("print", "while True:\n    print('x')"),
                       ("sleep", "import time\ntime.sleep(1000)"),
                       ("from time import sleep", "from time import sleep\nsleep(1000)"),
                       ("sleep_ms", "import time\nwhile True: time.sleep_ms(10)"),
                       ("input", "input('?')"),
                       ("bare except", "while True:\n    try:\n        print('x')\n    except Exception:\n        pass")):
        p = begin(text)
        time.sleep_ms(60)
        check(name + " runs", p.running())
        t = time.ticks_ms()
        p.stop()
        check(name + " stops", wait(p, 1000) and p.state == "stopped", p.state)
        check(name + " stops soon", time.ticks_diff(time.ticks_ms(), t) < 300)
    check("modules put back", not any(isinstance(m, runner.Wrapped) for m in sys.modules.values()))
    import time as again
    check("time put back", again is time)


def test_input():
    p = begin("n = input('Name? ')\nprint('Hi', n)")
    check("asks", wait(p, 1000, lambda: p.asking))
    check("prompt", p.out.lines[-1][0] == "Name? ", p.out.lines)
    p.answers.append("Bo")
    wait(p)
    check("answer", lines(p) == ["Name? Hi Bo"], lines(p))


def test_only_the_program_sees_the_changes():
    p = begin("import time\ntime.sleep(1000)")
    time.sleep_ms(60)
    import time as mine
    t = mine.ticks_ms()
    mine.sleep_ms(1)
    p.stop()
    mine.sleep_ms(1)  # would raise Stop in the program
    check("others keep the real sleep", mine.ticks_diff(mine.ticks_ms(), t) < 100)
    wait(p)


def test_asyncio_is_refused():
    p = begin("import asyncio\nasync def main():\n    print('no')\nasyncio.run(main)")
    wait(p)
    check("asyncio.run", p.line == 4 and "badge app" in lines(p)[-1], lines(p))


def test_modules_beside_it():
    write("beside.py", "def f():\n    return 1\n")
    p = begin("import beside\nprint(beside.f())")
    wait(p)
    write("beside.py", "def f():\n    return 22\n")  # another size, so CPython's cache notices
    q = begin("import beside\nprint(beside.f())")
    wait(q)
    check("imports are fresh", (lines(p), lines(q)) == (["1"], ["22"]), (lines(p), lines(q)))
    check("path put back", DIR not in sys.path)


def test_an_apps_own_modules_are_fresh():
    for folder in ("apps", "apps/foo"):
        try:
            os.mkdir(DIR + "/" + folder)
        except OSError:
            pass
    write("apps/foo/helper.py", "X = 1\n")
    sys.path.append(DIR)
    __import__("apps.foo.helper")
    runner.Folder(DIR + "/apps/foo/app.py").close()
    left = [m for m in sys.modules if m.startswith("apps.foo")]
    sys.path.remove(DIR)
    check("app's modules are forgotten", not left, left)


def test_output_is_kept_small():
    p = begin("for i in range(2000): print(i)\nfor i in range(5000): print('ab', end='')")
    wait(p, 20000)
    check("lines", len(p.out.lines) <= 351 and max(len(t) for t, _ in p.out.lines) <= 400, len(p.out.lines))
    check("the end is kept", p.out.lines[-1][0].endswith("abab"))


def test_busy_program_lets_others_run():
    p = begin("n = 0\nwhile n < 300000: n += 1\nprint(n)")
    worst = 0
    while p.running():
        t = time.ticks_ms()
        time.sleep_ms(5)
        worst = max(worst, time.ticks_diff(time.ticks_ms(), t))
    check("editor not held up", worst < 100, worst)


def enter(c, text, ms=5000):
    """What it adds to the output."""
    before = c.out.count
    c.enter(text)
    wait(c, ms)
    return [t for t, _ in c.out.lines[before - c.out.count - 1:] if t]


def test_console():
    p = begin("import time\nn = 5\ndef twice(x):\n    return 2 * x\ndef nap():\n    time.sleep(1000)\n"
              "def bad():\n    return 1 / 0\n")
    wait(p)
    c = runner.console(p, "/tmp")
    check("console is the program", c is p)
    for text, want in (("n", ["5"]), ("twice(n) + 1", ["11"]), ("_", ["11"]), ("'a'", ["'a'"]), ("None", []),
                       ("n = 7", []), ("n", ["7"]), ("print('x', end='')", ["x"]), ("n", ["x", "7"]),
                       ("for i in range(2):\n    print(i)", ["0", "1"]), ("import sys; sys.exit()", []),
                       ("def f(a,\n  b):\n    return a + b", []), ("f(1,\n  2)", ["3"])):
        got = enter(c, text)
        check("console: " + text, got == want or text == "n" and got[-1:] == want[-1:], (got, c.state))
    got = enter(c, "nosuch")
    check("name error", got[-1].startswith("NameError") and c.state == "error" and len(got) < 8, got)
    got = enter(c, "1 +")
    check("syntax error", "SyntaxError" in got[-1] and "During" not in str(got), got)
    enter(c, "bad()")
    check("error in the file has its line", c.line == 8, c.line)
    enter(c, "n = 8")
    check("no error now", (c.state, c.line) == ("finished", None), (c.state, c.line))
    c.enter("nap()")  # the program's own time.sleep still stops
    time.sleep_ms(80)
    check("nap", c.running())
    c.stop()
    check("nap stops", wait(c, 1000) and c.state == "stopped", c.state)
    check("goes on after a stop", enter(c, "n") == ["8"])
    c.enter("n = input('? ')")
    check("console asks", wait(c, 1000, lambda: c.asking))
    c.answers.append("hi")
    wait(c)
    check("console answer", enter(c, "n")[-1:] == ["'hi'"])
    check("console puts modules back", not any(isinstance(m, runner.Wrapped) for m in sys.modules.values()))


def test_empty_console():
    write("fresh.py", "X = 1\n")
    c = runner.console(None, DIR)
    check("empty console", enter(c, "import fresh") == [] and enter(c, "fresh.X") == ["1"], c.out.lines)
    enter(c, "fresh.X = 5")
    enter(c, "import fresh")
    check("a module is imported once", enter(c, "fresh.X") == ["5"])
    check("path put back after console", DIR not in sys.path)


def test_unfinished():
    for text, want in (("", 0), ("x = 1", 0), ("if x:", 1), ("if(x):", 1), ("for i in y:\n  z", 1),
                       ("for i in y:\n  z\n", 0), ("for i in y:\n  z\n    ", 0), ("format(1)", 0),
                       ("for_x = 1", 0), ("print(1,", 1), ("print(1,\n2)", 0), ("x = \"(\"", 0), ("x = '(", 0),
                       ("x = \"\"\"a", 1), ("x = \"\"\"a\n\n", 1), ("x = \"\"\"a\n\"\"\"", 0),
                       ("x = '''it's \"\"\"", 1), ("x = 1 + \\", 1), ("x = 1 + \\\n2", 0), ("x = 1 # (", 0),
                       ("x = 1 # \\", 0), ("x = [ # ]\n", 1), ("@property", 1), ("@p\ndef f(): pass\n", 0),
                       ("x = ''", 0), ("x = 'a\\'(", 0), ("x = 1)", 0), ("async def f():", 1), ("else:", 0)):
        check("unfinished " + repr(text), runner.unfinished(text) == bool(want))


def test_names():
    for path, name in (("/apps/foo/app.py", "apps.foo.app"), ("/sdcard/x.py", "x"),
                       ("/apps/foo/lib/a.py", "apps.foo.lib.a")):
        check("name of " + path, runner.module_name(path) == name, runner.module_name(path))
    sys.path.append("/sdcard")
    check("app on a card", runner.module_name("/sdcard/sdcard_apps/f/app.py") == "sdcard_apps.f.app")
    sys.path.remove("/sdcard")
    check("is app", runner.is_app("x = 1\n__app_export__ = X") and not runner.is_app("# no __app_export__"))


try:
    os.mkdir(DIR)
except OSError:
    pass
for name in sorted(n for n in globals() if n.startswith("test_")):
    globals()[name]()
print("%s: %s" % (sys.implementation.name if hasattr(sys.implementation, "name") else sys.implementation[0],
                  "OK" if not bad else "%d FAILED" % len(bad)))
sys.exit(1 if bad else 0)
