"""TildaText, step 1: how fast can the badge draw highlighted code?

C (confirm) changes the mode, F (cancel) leaves. Times are printed to USB too.
"""
import time

import app
from events.input import BUTTON_TYPES, ButtonDownEvent
from system.eventbus import eventbus

from .highlight import highlight

CODE = '''import time

def blink(led, n=10):
    """Flash the light."""
    for i in range(n):
        led.on()  # on
        time.sleep(0.5)
    return "done", n
print(blink(None))'''.split("\n")

COLOURS = ((0.9, 0.9, 0.9), (1.0, 0.6, 0.2), (0.4, 1.0, 0.4), (0.5, 0.5, 0.5),
           (0.4, 0.8, 1.0))
MODES = ("blank", "plain", "colour")
SIZES = ((22, 9, 18), (26, 11, 15))  # columns, rows, row height
CASES = tuple((mode, size) for size in SIZES for mode in MODES)
LEFT, WIDTH = -100, 200
FRAMES = 20
FONT = "Cousine Regular"


class TildaTextApp(app.App):
    def __init__(self):
        super().__init__()
        self.font_data = None
        self.ratio = 0.6
        self.case = self.count = 0
        self.start = None
        self.results = {}
        self.rows = []
        quote = None
        for line in CODE:
            pieces, quote = highlight(line, quote)
            self.rows.append((line, pieces))
        eventbus.on(ButtonDownEvent, self._button, self)

    def _button(self, event):
        if BUTTON_TYPES["CANCEL"] in event.button:
            self.minimise()
        elif BUTTON_TYPES["CONFIRM"] in event.button:
            self.case = (self.case + 1) % len(CASES)
            self.count = 0

    def update(self, delta):
        return True  # redraw all the time, so there is something to measure

    def _font(self, ctx):
        if self.font_data is None:
            self.font_data = b""
            try:
                with open(__file__.rsplit("/", 1)[0] + "/fonts/cousine.ctxf", "rb") as f:
                    data = f.read()
                ctx.load_font_ctx(FONT, data)
                self.font_data = data  # ctx keeps a pointer to it
                ctx.font = FONT
                ctx.font_size = 100
                self.ratio = ctx.text_width("M") / 100
            except Exception as e:
                print("tildatext: no mono font:", e)
        if self.font_data:
            ctx.font = FONT

    def _time(self):
        # the time from one frame to the next includes rendering and the display
        now = time.ticks_ms()
        if self.count == 0:
            self.start = now
        elif self.count == FRAMES:
            ms = time.ticks_diff(now, self.start) / FRAMES
            self.results[self.case] = ms
            mode, (cols, rows, _) = CASES[self.case]
            print("tildatext: %s %dx%d %.1f ms a frame" % (mode, cols, rows, ms))
            self.count, self.start = 0, now
        self.count += 1

    def draw(self, ctx):
        self._time()
        mode, (cols, rows, step) = CASES[self.case]
        ctx.save()
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        self._font(ctx)
        cell = WIDTH / cols
        ctx.font_size = min(cell / self.ratio, step * 1.1)
        ctx.text_align = ctx.LEFT
        ctx.text_baseline = ctx.MIDDLE
        top = -(rows - 1) * step / 2
        for r in range(rows if mode != "blank" else 0):
            line, pieces = self.rows[r % len(self.rows)]
            y = top + r * step
            ctx.rgb(*COLOURS[3]).move_to(LEFT, y).text("%2d" % (r + 1))
            x = LEFT + 3 * cell
            if mode == "plain":
                ctx.rgb(*COLOURS[0]).move_to(x, y).text(line[:cols - 3])
            else:
                for col, text, kind in pieces:
                    if col < cols - 3:
                        ctx.rgb(*COLOURS[kind]).move_to(x + col * cell, y)
                        ctx.text(text[:cols - 3 - col])
        ms = self.results.get(self.case)
        ctx.text_align = ctx.CENTER
        ctx.font_size = 14
        ctx.rgb(1, 1, 0).move_to(0, 100)
        ctx.text("%s %d: %s" % (mode, cols, "..." if ms is None else "%.0f ms" % ms))
        ctx.restore()
        self.draw_overlays(ctx)


__app_export__ = TildaTextApp
