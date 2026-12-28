"""Offline checks for the profile and Pages contribution snapshot."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from xml.etree import ElementTree

import generate_profile_cards as cards
import refresh_upstream_prs as sync


class ProfileCardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (cards.ROOT / "index.html").read_text(encoding="utf-8")
        cls.profile = (cards.ROOT / "README.md").read_text(encoding="utf-8")

    def test_all_rendered_totals_match_the_reviewed_archive(self):
        merged, _repos = cards.selected_counts(self.index, self.profile)
        self.assertGreater(merged, 0)
        self.assertNotIn("100+ stars", self.profile)
        for kind in ("light", "dark", "compact"):
            hero = ElementTree.parse(cards.OUT_DIR / f"hero-{kind}.svg")
            hero_root = hero.getroot()
            self.assertEqual(hero_root.attrib.get("fill"), "none")
            hero_text = "".join(hero_root.itertext())
            self.assertIn(f"{merged} Merged PRs", hero_text)
            self.assertIn(f"hero-{kind}.svg", self.profile)

            activity = ElementTree.parse(cards.OUT_DIR / f"activity-{kind}.svg")
            act_root = activity.getroot()
            self.assertEqual(act_root.attrib.get("fill"), "none")
            values = [e.text for e in act_root.iter() if e.tag.endswith("}text")]
            self.assertIn(str(merged), values)
            self.assertIn("MERGED PRS", values)
            self.assertIn(f"activity-{kind}.svg", self.profile)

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
        with self.assertRaises(ValueError):
            cards.selected_counts(self.index, self.profile + " with 100+ stars")

    def test_small_layout_keeps_the_same_languages_and_escapes_text(self):
        sample_user = {
            "contributionsCollection": {"totalCommitContributions": 120},
            "pullRequests": {"totalCount": 30},
            "issues": {"totalCount": 10},
            "repositoriesContributedTo": {"totalCount": 5},
        }
        sample_langs = [("A&B", "#112233", 72.5), ("C++", "#333333", 27.5)]
        for text in (
            cards.render_compact_activity(sample_user, sample_langs, 12),
            cards.render_activity_svg(sample_user, sample_langs, 12, "dark"),
        ):
            svg = ElementTree.fromstring(text)
            legend = "".join(svg.itertext())
            for name, _, pct in sample_langs:
                self.assertIn(name, legend)
                self.assertIn(f"{pct}%", legend)
        for variant in ("light", "dark", "compact-light", "compact-dark"):
            name = f"stack-{variant}.svg"
            self.assertIn(f"assets/logos/{name}", self.profile)
            root = ElementTree.parse(cards.ROOT / "assets" / "logos" / name).getroot()
            self.assertEqual(root.attrib.get("fill"), "none")


def change(repo="org/main", number=1, stars=100, fork=False):
    return dict(repository=dict(nameWithOwner=repo, stargazerCount=stars, isFork=fork, isPrivate=False),
                author=dict(login=sync.LOGIN), number=number, title="""Fix <tag>&"'""",
                url=f"https://github.com/{repo}/pull/{number}", mergedAt="2026-12-15T05:00:00Z")


def page(nodes, total=None, more=False):
    return dict(nodes=nodes, issueCount=len(nodes) if total is None else total,
                pageInfo=dict(hasNextPage=more, endCursor="next" if more else None))


class UpstreamTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("README.md", "index.html"):
            (self.root / name).write_text("before<!-- merged:start -->old<!-- merged:end -->after")

    def files(self):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir()}

    def test_checked_in_snapshot_matches_both_surfaces(self):
        data = json.loads((cards.ROOT / "merged-prs.json").read_bytes())
        sync.refresh(cards.ROOT, data["repositories"], data["checkedAt"], check=True)

    def test_pagination_filter_order_and_escaping(self):
        first = page([change("org/low", stars=99), change("org/fork", stars=500, fork=True),
                      change(), change("org/other", stars=41276)], 5, True)
        second = page([change(number=2)], 5)
        replies = [json.dumps(dict(data=dict(search=p))) for p in (first, second)]
        with patch.object(sync.subprocess, "check_output", side_effect=replies) as gh:
            rows = sync.select_merged(sync.fetch_pages())
            self.assertIn("after=next", gh.call_args.args[0])
        self.assertEqual([r["repo"] for r in rows], ["org/main", "org/other"])
        self.assertEqual([pr["number"] for pr in rows[0]["pulls"]], [2, 1])
        sync.refresh(self.root, rows, "2026-12-15")
        archive = (self.root / "index.html").read_text()
        self.assertIn("41,276 stars", archive)
        self.assertIn("Fix &lt;tag&gt;&amp;&quot;'", archive)
        readme = (self.root / "README.md").read_text()
        self.assertIn("**3 merged upstream PRs**", readme)
        self.assertNotIn("100+ stars", readme)

    def test_failed_search_cannot_write(self):
        bad = change()
        bad["repository"]["isPrivate"] = True
        for pages in (
            [page([change()], 2, True)], [page([change()], 2)],
            [page([change()], 2, True), page([change(number=2)], 3)],
            [page([change(), change()])], [page([change()], 1001)],
            [page([change(), change(number=2, stars=101)])],
            [page([change("Passionworkeer/repo")])], [page([bad])],
            [page([dict(change(), author={"login": "other"})])],
            [page([dict(change(), url="https://github.com/org/main/pull/42")])],
        ):
            before = self.files()
            with self.subTest(pages=pages), patch.object(sync, "ROOT", self.root), \
                    patch.object(sync, "fetch_pages", return_value=pages), patch("sys.argv", ["sync"]), \
                    self.assertRaises(ValueError):
                sync.main()
            self.assertEqual(self.files(), before)
        with patch.object(sync.subprocess, "check_output", return_value='{"errors":[{}]}'), \
                patch.object(sync, "ROOT", self.root), patch("sys.argv", ["sync"]), self.assertRaises(ValueError):
            sync.main()
        self.assertEqual(self.files(), before)

    def test_featured_links_and_check_fail_before_writes(self):
        rows = sync.select_merged([page([change()])])
        before = self.files()
        with self.assertRaisesRegex(ValueError, "Refresh needed"):
            sync.refresh(self.root, rows, "2026-12-16", check=True)
        self.assertEqual(self.files(), before)
        for name in ("README.md", "index.html"):
            path = self.root / name
            original = path.read_text()
            path.write_text(original + " https://github.com/org/main/pull/3")
            before = self.files()
            with self.assertRaisesRegex(ValueError, "ineligible"):
                sync.refresh(self.root, rows, "2026-12-16")
            self.assertEqual(self.files(), before)
            path.write_text(original)

    def test_unchanged_dates_and_repair(self):
        rows = sync.select_merged([page([change()])])
        sync.refresh(self.root, rows, "2026-12-15")
        before = self.files()
        sync.refresh(self.root, rows, "2026-12-16")
        self.assertEqual(self.files(), before)
        path = self.root / "README.md"
        path.write_text(path.read_text().replace("1 merged", "2 merged"))
        self.assertEqual(sync.refresh(self.root, rows, "2026-12-16")["checkedAt"], "2026-12-16")
        rows[0]["stars"] += 1
        self.assertEqual(sync.refresh(self.root, rows, "2026-12-17")["checkedAt"], "2026-12-17")


if __name__ == "__main__":
    unittest.main()
