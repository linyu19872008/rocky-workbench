import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.ci_checks import relative_refs


class ReadmeRefsTest(unittest.TestCase):
    def test_relative_links_are_reported(self):
        text = '[LICENSE](LICENSE)\n<img src="logo.png">'
        self.assertEqual(relative_refs(text), [(1, "LICENSE"), (2, "logo.png")])

    def test_absolute_and_anchor_links_are_allowed(self):
        text = (
            "[site](https://example.com)\n"
            "[top](#readme)\n"
            '<img src="https://example.com/logo.png">\n'
            "[mail](mailto:x@example.com)"
        )
        self.assertEqual(relative_refs(text), [])

    def test_fenced_code_is_ignored(self):
        text = "```\n[x](LICENSE)\n```\n"
        self.assertEqual(relative_refs(text), [])
