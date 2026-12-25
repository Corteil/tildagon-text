# TildaText

A text and Python editor for the [Tildagon badge](https://tildagon.badge.emfcamp.org/), typed on
the Keebdexpansion keyboard. It shows on the badge, or on a monitor through the
[HDMI hexpansion](https://github.com/Corteil/tildagon-HDMI-hextension) as 80×30 characters.
[Design](https://claude.ai/artifact/8DSuyHEVqHs5wAhtLJG4rQ).

**Status: new, not released.** It edits, saves, opens and runs files. Running and the console have only
been tested on a computer so far.

- Opens any text file that fits in the memory, on the badge or an SD card (worked out from tests on a computer: about 400 KB)
- Python: colours, line numbers, and indents after a line ending in `:`
- Several files open at once, as many as fit in the memory, and copying between them
- `.txt` and `.md` wrap at whole words; other files scroll sideways
- Saves beside the old file first, so a full card can't lose it. Asks before losing changes.

## Keys

| Key | Does |
|---|---|
| Escape, or badge C | Menu: Run, Output, Console, Clear console, File, Edit, Settings, Monitor, Keys, Leave |
| File, in the menu | Save, Save as, Open, New, Close, and the list of open files |
| Edit, in the menu | Undo, Redo, Copy line, Cut line, Paste, Complete word, Find, Find next, Go to line |
| Arrows | Move |
| Shift + arrows | Select text |
| Triangle / Cross, badge A / D | Page up / down |
| Shift + Backspace | Delete forwards |
| Square, Shift + Square | Run, show the output again |
| Circle, Shift + Circle | Console, clear it |
| Cloud, Shift + Cloud | Save, Open |
| Diamond, Shift + Diamond | Find next, Find |
| Shift + Triangle / Cross | Top / end of the file |
| Logo + Left / Right | Start / end of the line |
| Logo + Up / Down | Page up / down |
| Logo + Shift + Up / Down | Top / end of the file |
| Logo + Shift + Left / Right | Select to the start / end of the line |
| Tab after a word | Finish it, or list what it could be |
| Tab, Shift + Tab | Indent, and back |
| Ctrl + R | Run |
| Ctrl + K | Console |
| Ctrl + Z | Undo, a word of typing at a time, up to 100 steps |
| Ctrl + Y, Ctrl + Shift + Z | Redo |
| Ctrl + C, Ctrl + X | Copy or cut the line. Again straight away: the next line too |
| Ctrl + V | Paste the lines above this one |
| Ctrl + F | Find, from the cursor on, then from the top. Capitals don't matter |
| Ctrl + G | Find the next one |
| Ctrl + L | Go to a line |
| Ctrl + S, O, N, W | Save, Open, New, Close |
| Ctrl + Tab, or logo + Tab | The next open file. With Shift: the one before |
| Ctrl + Up / Down | Top / end of the file |
| Badge F | Leave |

Tab, Ctrl, the logo and the shape keys need a newer keyboard driver than the stock one
([pull request](https://github.com/sodoku/tildagon-keebdexpansion/pull/5)). The menu does the same jobs.

A USB keyboard's Home, End, Page Up, Page Down and Delete work too, with firmware and an app that send them as
keys. With a mouse, the wheel moves the cursor, a click picks a menu line and the right button is Escape.

On the monitor the mouse also has a pointer, a highlighted character. Click in the text to put the cursor there,
on a menu line to pick it, beside a menu to go back, or on the bottom line to do what it says (as in
"Escape: menu"). Typing hides the pointer until the mouse moves. The badge's own screen has none.

Drag to select text, past the top, bottom or side to scroll. Double click to select a word.

Text on the output and console pages can be selected the same way, on the monitor, and copied with Ctrl + C.
The output holds still meanwhile, though the program runs on; copying, Escape or a click lets it move again.
Ctrl + V in the console or at an `input()` pastes; nothing runs until Enter.

With text selected, with the mouse or with Shift + arrows, typing or Paste replaces it, Backspace or Delete
removes it, Copy and Cut take just that, and Tab or Shift + Tab moves its lines in or out. An arrow key or a
click lets it go. With nothing selected, Copy and Cut take whole lines.

## Running a file

**Run** in the menu, or Ctrl + R, saves the file and runs it. The output page shows what it prints;
the arrows and page keys scroll back through the last 300 lines. After an error, Enter goes to its line.

- **Escape stops it**, the next time it prints, sleeps or waits in `input()`. A program that does none of
  those can't be stopped: the editor carries on beside it, but nothing else can be run until the badge restarts.
- **A badge app** (a file with `__app_export__`) opens as a real app. Leave it to come back here. If it
  crashes while drawing or updating, the output page has the error. In a button handler, the error only goes to USB.
- `asyncio` only works in a badge app: the badge has one list of tasks, which a plain program would take over.
- A plain program should leave the screen alone: the editor is drawing on it.
- What an imported module prints goes to USB, not to the output page.

Square and Circle work on the output page and in the console too. The key that opened a page also goes back
from it, and leaves a running program going. The logo
is the Solder Party key, next to Ctrl. TildaText ignores the keys that set the keyboard's lights with Fn.

## Finishing words

In a Python file and in the console, Tab after a letter or a dot finishes the word. If several fit, it adds
what they share, and the next Tab lists them. It knows Python's own words, the words in the file, and the
variables of the last run. After a dot it knows what is in a module or in one of those variables. For anything
else it offers the names used after a dot in the file. It doesn't import your own modules to look inside them.

## Console

**Console** in the menu, or Ctrl + K, gives a `>>>` prompt with the variables and functions of the file last
run, even if it stopped with an error. Without one it starts empty, and imports from the folder last used.

- After a line that isn't finished, `...` asks for more, indented for you. As in normal Python, an empty line
  ends a block; an open bracket or triple quote ends when it is closed.
- Up and Down bring back what was entered, a whole block at a time. Shift + Up / Down or the page keys scroll.
- Escape stops a line that is running, with the same limits as Run, or goes back to the editor.
- **Clear console** in the menu frees the memory of the variables. Running a file does too.
- `help()` prints to USB, not here.

## Monitor

Off to start with. Turn it on with **Monitor** in the menu; TildaText remembers. It needs hexpansion firmware
`pico2-v7` or newer. The badge's own screen then shows the file name, the cursor's place and the menu.
Leaving TildaText gives the monitor back to the badge's picture.

## Install

```
mpremote mkdir :apps/tildagon_text
mpremote mkdir :apps/tildagon_text/fonts
mpremote cp __init__.py app.py complete.py editor.py files.py highlight.py monitor.py output.py runner.py textmode.py metadata.json :apps/tildagon_text/
mpremote cp fonts/cousine.ctxf :apps/tildagon_text/fonts/
mpremote reset
```

## Tests

On a computer: `python3 tests/test_highlight.py`, `tests/test_editor.py`, `tests/test_complete.py`, `tests/test_app.py` and
`tests/test_runner.py`. The last also runs on MicroPython 1.28 for Linux: `micropython tests/test_runner.py`.

`textmode.py` is a copy from the HDMI hexpansion's repository (`firmware/text-test/badge`): change it there.

MIT licence. The font is Cousine (see `fonts/`).
