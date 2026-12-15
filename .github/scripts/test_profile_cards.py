"""Offline checks for the profile and Pages contribution snapshot."""

import re
import unittest
from xml.etree import ElementTree

import generate_profile_cards as cards


class ProfileCardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (cards.ROOT / "index.html").read_text(encoding="utf-8")
        cls.profile = (cards.ROOT / "README.md").read_text(encoding="utf-8")

    def test_all_rendered_totals_match_the_reviewed_archive(self):
        merged, repos = cards.selected_counts(self.index, self.profile)
        self.assertGreater(merged, 0)
        for kind in ("light", "dark", "compact"):
            stats = ElementTree.parse(cards.OUT_DIR / f"stats-{kind}.svg")
            values = [e.text for e in stats.iter() if e.tag.endswith("}text")]
            self.assertEqual(values[-2:], [str(merged), "Upstream PRs"])
            if kind != "compact":
                self.assertEqual(values[values.index("Upstream repos:") + 1], str(repos))
            self.assertIn(f"stats-{kind}.svg", self.profile)

    def test_rejects_low_stars_missing_or_duplicate_records_and_stale_totals(self):
        link = re.search(r'<li><a href="https://github\.com/.+?</li>', self.index)[0]
        for invalid in (
            self.index.replace("<!-- merged:end -->", ""),
            self.index.replace(link, "", 1),
            self.index.replace(link, link * 2, 1),
            re.sub(r"<span>[\d,]+ stars</span>", "<span>99 stars</span>", self.index, count=1),
        ):
            with self.assertRaises(ValueError):
                cards.selected_counts(invalid, self.profile)
        with self.assertRaises(ValueError):
            cards.selected_counts(self.index, self.profile.replace("merged upstream PRs", "drafts"))

    def test_small_layout_keeps_the_same_languages_and_escapes_text(self):
        sample = [("A&B", "#112233", 72.5), ("C++", "#333333", 27.5)]
        for text in (cards.render_compact_languages(sample), cards.render_langs_svg(sample, "dark")):
            svg = ElementTree.fromstring(text)
            legend = "".join(svg.itertext())
            for name, _, pct in sample:
                self.assertIn(name, legend)
                self.assertIn(f"{pct}%", legend)
        for theme in ("dark", "light", "compact"):
            self.assertIn(f"top-langs-{theme}.svg", self.profile)
            ElementTree.parse(cards.OUT_DIR / f"top-langs-{theme}.svg")


if __name__ == "__main__":
    unittest.main()
