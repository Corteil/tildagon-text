import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from highlight import COMMENT, KEYWORD, NUMBER, PLAIN, STRING, highlight  # noqa: E402


class HighlightTest(unittest.TestCase):
    def test_kinds(self):
        pieces, quote = highlight('for i in range(10):  # go')
        self.assertIsNone(quote)
        self.assertEqual(pieces, [(0, "for", KEYWORD), (4, "i", PLAIN), (6, "in", KEYWORD),
                                  (9, "range(", PLAIN), (15, "10", NUMBER),
                                  (17, "):", PLAIN), (21, "# go", COMMENT)])

    def test_hash_in_string(self):
        self.assertEqual(highlight('"a # \\" b"')[0], [(0, '"a # \\" b"', STRING)])

    def test_triple_quote_over_lines(self):
        pieces, quote = highlight('x = """start')
        self.assertEqual(quote, '"""')
        self.assertEqual(highlight("if 1", quote), ([(0, "if 1", STRING)], '"""'))
        pieces, quote = highlight('end""" or 2', quote)
        self.assertIsNone(quote)
        self.assertEqual(pieces[0], (0, 'end"""', STRING))
        self.assertEqual(pieces[1], (7, "or", KEYWORD))

    def test_pieces_match_the_line(self):
        for line in ("", "   ", "a='x", "def f(n=0x1F): return n", "'\\"):
            for col, text, _ in highlight(line)[0]:
                self.assertEqual(line[col:col + len(text)], text)


if __name__ == "__main__":
    unittest.main()
