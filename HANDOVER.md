# Handover: TildaText (24 December 2026)

## State

- Editing, highlighting, files, menus and the optional monitor are written, pass the computer
  tests, and work on a badge driven by a script (24 December 2026). **Not tried by hand with the
  real keyboard yet.**
- Running files (branch `claude/run-python`, 24 December 2026): passes the tests on a computer, on
  MicroPython 1.28 for Linux with the badge's thread lock, and with the firmware's own scheduler and event
  bus there. **Never run on a badge.**
- The drawing speed test was the first version of `app.py` (commit `6cbe07b`). No times were recorded.

## Files

| File | Has |
|---|---|
| `editor.py` | `Buffer` (text, cursor, colours) and `View` (wrapping, scrolling). No badge imports |
| `highlight.py` | Splits a line of Python into coloured pieces |
| `complete.py` | What Tab offers. Doesn't use `dir()` on objects: MicroPython's runs their properties |
| `files.py` | Folders, opening, safe saving |
| `monitor.py` | The 80×30 screen: sends only the characters that changed |
| `runner.py` | Runs a program in a thread, or starts a badge app; its output and errors. A console line runs in a new thread with the same variables |
| `output.py` | The output page and the console |
| `app.py` | Keys, menus, the badge's screen, switching the monitor |

## Next

1. Try running on a badge (ask Brian first):
   - `print` in a loop, `time.sleep`, `input()`; Escape stops each.
   - `while True: pass`: does the editor stay usable? On the ESP32 the two threads share one lock, and it may not.
   - An error: Enter goes to the line. Endless recursion: an error, not a crash (the thread's stack is 16 KB).
   - A small badge app: opens, F comes back, runs again after a change; one that crashes in `draw`.
   - The same with the monitor on. The app must get the mirror, and the editor the text again afterwards.
   - A program that uses I2C or a hexpansion while the editor runs beside it.
   - Free memory before and after a few runs.
   - Undo, redo, copy, cut, paste, find and go to line with the real keyboard (Ctrl+Z, Y, C, X, V, F, G, L, K), written 24 December 2026, computer tests only.
   - The console (Ctrl+K): a line, a block, an error, `input()`, Escape on `time.sleep(100)`. How long a short
     line takes to answer, and the free memory after many lines.
   - Tab: how long it takes in a long file, and with an object from the last run.
   - Big files, from an SD card: 100, 200, 400 KB. How long they take to open and save, how Enter feels in them, and
     the message when one doesn't fit. Text takes about 1.8 times its size in the memory (worked out, not measured).
   - Several files: Ctrl + Tab and logo + Tab, how long going to another file takes with the monitor on, how many
     ordinary files fit, and what is said when one doesn't.
   - Selecting on the output page while a program prints, copying to a file, and pasting into the console.
   - `sys.exit()` as an app starts: the editor stays and shows it.
   - The shape keys and the logo key (held, with the arrows), with the driver from pull request 5. Do three keys
     together arrive, as in logo + Shift + Up? Fn with Space, Escape or a shape must only change the lights.
   - The menu and its File and Edit pages with the badge's buttons alone.
   - A USB keyboard and mouse, with the `usbhost` firmware and its USB keyboard app: Home, End, Page Up and Down,
     Delete, £ in the UK layout, the raspberry key as the logo key, the wheel, both mouse buttons.
   - The mouse pointer on the monitor: its speed (`MOUSE_STEPS` in `app.py`), how smoothly it follows, and whether
     it shows well in each colour style. Clicks in the text, menus, the output page and the bottom line.
   - Dragging to select: whether it keeps up, the scrolling speed past an edge (`DRAG_MS`), the colour (`SELECTED` in
     `monitor.py`) in each style, and copy, cut and paste of part of a line.
   - Double click to select a word: whether `DOUBLE_MS` in `app.py` is long enough for a comfortable one.
   - Shift + arrows to select, held down too, on both screens, from both keyboards; and how the selection looks on the
     badge's screen.

## MicroPython for Linux

`tests/test_runner.py` can crash there, in `test_errors`. MicroPython 1.28's Linux port starts a thread before it
takes the safety margin off its stack size (`mp_thread_create` in `ports/unix/mpthreadport.c`), so endless recursion
sometimes overruns the stack. With those lines swapped: 100 runs, no crash. The ESP32 port sets the limit another
way, with a margin of 1 KB, so try endless recursion on the badge too.

## Times on a badge

Editing this app's `app.py` (573 lines):

| | |
|---|---|
| A key, before drawing | 2 to 3 ms |
| Drawing the badge's screen, medium text | 75 to 115 ms; 165 to 220 ms with the HDMI mirror attached |
| A key with text on the monitor | 33 ms; Enter 74 ms; a page 440 ms |
| Opening | 0.13 s |
| Saving 23 KB | SD card 0.12 s; flash 0.3 to 2.6 s |

A line of 80 characters takes 12.5 ms to send. With the monitor on, the badge's own screen waits
for a pause in the typing, because drawing it would hold up every key.
