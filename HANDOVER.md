# Handover: TildaText (24 December 2026)

## State

- Editing, highlighting, files, menus and the optional monitor are written and pass the computer
  tests. **Not run on a badge yet.**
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

1. On the badge: time drawing and typing, with the monitor off and on; save to flash and to SD.
2. Run the file, show its output, and jump to the line an error names.
3. A `>>>` console.
4. Find, copy and paste, undo.
