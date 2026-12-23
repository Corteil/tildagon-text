# Handover: TildaText (23 December 2026)

A planned text and Python editor for the Tildagon, using the Keebdexpansion keyboard, with
an optional monitor on the HDMI hexpansion. **On hold.**
[Design](https://claude.ai/artifact/8DSuyHEVqHs5wAhtLJG4rQ).

## State

- Only the first step exists: a speed test for drawing highlighted code (see the
  [README](README.md) for running it). `python3 tests/test_highlight.py` covers the
  highlighter on a computer.
- No badge timings are recorded here.

## When picking it up

1. Run the speed test on the badge, with the HDMI mirror off and on, and record the times:
   they decide how much can be drawn.
2. For the monitor screen, the plan is the HDMI hexpansion's 80×30 text mode, being tested
   on [HDMI-hextension](https://github.com/Corteil/tildagon-HDMI-hextension)'s
   `feature/text-mode-test` branch (`firmware/text-test/badge/textmode.py`). It has not run
   on hardware yet.
