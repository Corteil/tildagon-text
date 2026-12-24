# Handover: TildaText (24 December 2026)

## State

- Editing, highlighting, files, menus and the optional monitor are written, pass the computer
  tests, and work on a badge driven by a script (24 December 2026). **Not tried by hand with the
  real keyboard yet.**
- The drawing speed test was the first version of `app.py` (commit `6cbe07b`). No times were recorded.

## Files

| File | Has |
|---|---|
| `editor.py` | `Buffer` (text, cursor, colours) and `View` (wrapping, scrolling). No badge imports |
| `highlight.py` | Splits a line of Python into coloured pieces |
| `files.py` | Folders, opening, safe saving |
| `monitor.py` | The 80×30 screen: sends only the characters that changed |
| `app.py` | Keys, menus, the badge's screen, switching the monitor |

## Next

1. Run the file, show its output, and jump to the line an error names.
2. A `>>>` console.
3. Find, copy and paste, undo.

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
