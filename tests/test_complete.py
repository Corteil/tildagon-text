"""What Tab offers. python3 tests/test_complete.py, or micropython tests/test_complete.py"""
import sys

HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
MICROPYTHON = hasattr(sys.implementation, "_mpy")


class Package:  # complete.py without the app, which needs a badge
    __path__ = HERE + "/.."


if not MICROPYTHON:
    Package = type(sys)("tt")
    Package.__path__ = [HERE + "/.."]
sys.modules["tt"] = Package
C = __import__("tt.complete", None, None, ("complete",))
bad = []


def offers(text, space={}, above=""):
    lines = (above + "\n" + text).split("\n")
    found = C.complete(lines, len(lines) - 1, len(lines[-1]), space)
    return found and found[1]


def check(name, good, shown=""):
    if not good:
        bad.append(name)
        print("FAIL", name, shown)


ran = []


class Thing:
    kind = 1

    def __init__(self):
        self.size = 2
        self.inner = [1]

    def show(self):
        pass

    @property
    def sensor(self):
        ran.append(1)
        return 1


class Awkward:
    def __getattr__(self, name):
        raise ValueError(name)


for text in ("", "    ", "x = ", "f(", "12", "1.", "x = 1.5"):
    check("nothing after " + repr(text), offers(text) is None, offers(text))
for text, want in (("whi", ["while"]), ("x = ValueE", ["ValueError"]), ("print", []), ("import mat", ["math"]),
                   ("from tim", ["time"]), ("from math import sq", ["sqrt"]), ("from math import sin, atan", ["atan2", "atanh"]),
                   ("math.sqr", ["sqrt"]), ("zzz", [])):
    got = offers(text)
    check(text, got == want, got)
above = "class A:\n    def update_all(self):\n        self.speed = my_value\n    # def-ault\n  other.spin()"
check("words of the file", offers("my", above=above) == ["my_value"], offers("my", above=above))
check("self", offers("self.", above=above) == ["speed", "update_all"], offers("self.", above=above))
check("self with a letter", offers("self.u", above=above) == ["update_all"])
check("unknown owner", offers("thing.sp", above=above) == ["speed", "spin"], offers("thing.sp", above=above))
check("after a call", offers("f(1).spi", above=above) == ["spin"])
check("not within a word", offers("alue", above=above) == [], offers("alue", above=above))
check("not itself", offers("my_thing_x") == [])
space = {"thing": Thing(), "words": "abc", "bad": Awkward(), "total": 3, "_": 4, "mod": sys}
check("variables", offers("to", space) == ["total"])
check("attributes", offers("thing.", space) == ["inner", "kind", "sensor", "show", "size"], offers("thing.", space))
check("no property was run", not ran)
check("further in", offers("x = thing.inner.app", space) == ["append"], offers("x = thing.inner.app", space))
check("string", offers("words.spl", space)[0] == "split")
check("module", "path" in offers("mod.p", space))
check("awkward object", isinstance(offers("bad.x", space), list))
check("common", [C.common(n) for n in (["ab", "abc"], ["a", "b"], ["xy"])] == ["ab", "", "xy"])
long = ["    value_%d = other_%d.thing(%d)  # words here" % (i, i, i) for i in range(2000)]
print("%s: %s" % ("micropython" if MICROPYTHON else "cpython", "OK" if not bad else "%d FAILED" % len(bad)))
if MICROPYTHON:
    import time
    t = time.ticks_ms()
    n = len(C.complete(long + ["val"], 2000, 3, {})[1])
    print("2000 lines:", n, "words,", time.ticks_diff(time.ticks_ms(), t), "ms on this computer")
sys.exit(1 if bad else 0)
