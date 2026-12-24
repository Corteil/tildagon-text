# TildaText

A text and Python editor for the [Tildagon badge](https://tildagon.badge.emfcamp.org/), typed on
the Keebdexpansion keyboard. It shows on the badge, or on a monitor through the
[HDMI hexpansion](https://github.com/Corteil/tildagon-HDMI-hextension) as 80×30 characters.
[Design](https://claude.ai/artifact/8DSuyHEVqHs5wAhtLJG4rQ).

**Status: new, not released.** It edits, saves and opens files. Running Python and a console come next.

- Opens any text file up to 100 KB, on the badge or an SD card
- Python: colours, line numbers, and indents after a line ending in `:`
- `.txt` and `.md` wrap at whole words; other files scroll sideways
- Saves beside the old file first, so a full card can't lose it. Asks before losing changes.

## Keys

| Key | Does |
|---|---|
| Escape, or badge C | Menu: Save, Save as, Open, New, Settings, Monitor, Keys, Leave |
| Arrows | Move |
| Shift + Left / Right | Start / end of the line |
| Shift + Up / Down, Triangle / Cross, badge A / D | Page up / down |
| Shift + Backspace | Delete forwards |
| Tab, Shift + Tab | Indent, and back |
| Ctrl + S, O, N | Save, Open, New |
| Ctrl + Up / Down | Top / end of the file |
| Badge F | Leave |

Tab, Ctrl and the shape keys need a newer keyboard driver than the stock one
([pull request](https://github.com/sodoku/tildagon-keebdexpansion/pull/5)). The menu does the same jobs.

## Monitor

Off to start with. Turn it on with **Monitor** in the menu; TildaText remembers. It needs hexpansion firmware
`pico2-v7` or newer. The badge's own screen then shows the file name, the cursor's place and the menu.
Leaving TildaText gives the monitor back to the badge's picture.

## Install

```
mpremote mkdir :apps/tildagon_text
mpremote mkdir :apps/tildagon_text/fonts
mpremote cp __init__.py app.py editor.py files.py highlight.py monitor.py textmode.py metadata.json :apps/tildagon_text/
mpremote cp fonts/cousine.ctxf :apps/tildagon_text/fonts/
mpremote reset
```

## Tests

On a computer: `python3 tests/test_highlight.py`, `tests/test_editor.py` and `tests/test_app.py`.

`textmode.py` is a copy from the HDMI hexpansion's repository (`firmware/text-test/badge`): change it there.

MIT licence. The font is Cousine (see `fonts/`).
