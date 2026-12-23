# TildaText

A text and Python editor for the [Tildagon badge](https://tildagon.badge.emfcamp.org/),
for the Keebdexpansion keyboard, with an optional monitor on the HDMI hexpansion.
[Design](https://claude.ai/artifact/8DSuyHEVqHs5wAhtLJG4rQ).

**Status: not an editor yet.** The app is the first build step, a speed test for drawing
highlighted code. It needs no keyboard.

## Run the speed test

```
mpremote mkdir :apps/tildagon_text
mpremote mkdir :apps/tildagon_text/fonts
mpremote cp __init__.py app.py highlight.py metadata.json :apps/tildagon_text/
mpremote cp fonts/cousine.ctxf :apps/tildagon_text/fonts/
mpremote reset
```

(Leave out a `mkdir` if the folder is already there.) Open TildaText from the launcher.
Press C to move through the six cases, waiting on each for a time to show. F leaves.

| Mode | Draws |
|---|---|
| blank | an empty screen, the baseline |
| plain | line numbers and one colour per line |
| colour | line numbers and highlighting |

Each is run at 22 × 9 and 26 × 11 characters. Try it with the HDMI mirror off, then on.

## Tests

```
python3 tests/test_highlight.py
```

MIT licence. The font is Cousine (see `fonts/`).
