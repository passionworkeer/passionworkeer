#!/usr/bin/env python3
"""Generate minimalist light/dark GitHub stats & top-languages SVGs.

GitHub supplies account stats. Merged PRs use the same reviewed 100+ star
selection as the README and public archive, even between manual reviews.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "passionworkeer")
HIDDEN_LANGS = {"html", "powershell", "css"}
TOP_LANG_LIMIT = 6
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "generated"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
    }
    pullRequests(states: [OPEN, CLOSED, MERGED]) { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        name
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def fetch_data() -> dict:
    # gh uses the workflow token on Actions and the existing local login elsewhere.
    gql = json.loads(subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={GRAPHQL_QUERY}", "-f", f"login={USERNAME}"
    ], text=True, timeout=30))
    if gql.get("errors") or not gql.get("data", {}).get("user"):
        raise RuntimeError("Failed to read GitHub account statistics")
    return gql["data"]["user"]


def selected_counts(index: str, readme: str) -> tuple[int, int]:
    """Refuse to replace the cards if either published copy is incomplete."""
    blocks = re.findall(r"<!-- merged:start -->(.*?)<!-- merged:end -->", index, re.S)
    if len(blocks) != 1:
        raise ValueError("Expected one PR archive")
    links = re.findall(r'href="https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)"', blocks[0])
    count = len(links)
    repos = len({repo for repo, _ in links})
    stars = re.findall(r"<span>([\d,]+) stars</span>", blocks[0])
    if (not count or len(set(links)) != count or len(stars) != repos
            or any(int(value.replace(",", "")) < 100 for value in stars)):
        raise ValueError("Invalid or incomplete upstream archive")
    if (f"{count} merged PRs across {repos} repositories" not in blocks[0]
            or f"**{count} merged upstream PRs**" not in readme
            or f"across {repos} repositories with 100+ stars" not in readme):
        raise ValueError("Refresh the profile and archive together")
    return count, repos


def format_num(n: int) -> str:
    if n >= 10_000:
        return f"{n / 1000:.1f}k"
    return f"{n:,}"


def render_stats_svg(user: dict, upstream_merged: int, upstream_repos: int, theme: str) -> str:
    if theme == "dark":
        bg = "#0d1117"
        fg = "#e6edf3"
        muted = "#8b949e"
        accent = "#58a6ff"
        ring_track = "#21262d"
        icon_color = "#79c0ff"
    else:
        bg = "#ffffff"
        fg = "#24292f"
        muted = "#57606a"
        accent = "#0969da"
        ring_track = "#eaeef2"
        icon_color = "#0969da"

    cc = user["contributionsCollection"]
    commits = int(cc["totalCommitContributions"])
    total_prs = int(user["pullRequests"]["totalCount"])
    total_issues = int(user["issues"]["totalCount"])
    contributed_to = int(user["repositoriesContributedTo"]["totalCount"])

    # Octicon 16x16 paths
    icons = {
        "commits": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
        "prs": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z",
        "merged": "M5.45 5.154A4.25 4.25 0 0 0 9.25 7.5h1.378a2.251 2.251 0 1 1 0 1.5H9.25A5.734 5.734 0 0 1 5 7.123v3.505a2.25 2.25 0 1 1-1.5 0V5.372a2.25 2.25 0 1 1 1.95-.218ZM4.25 13.5a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm8.5-4.5a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5ZM5 3.25a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z",
        "issues": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
        "repos": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z",
    }

    rows = [
        ("commits", "Total Commits (1y)", format_num(commits)),
        ("prs", "Total PRs", format_num(total_prs)),
        ("merged", "Upstream repos", format_num(upstream_repos)),
        ("issues", "Total Issues", format_num(total_issues)),
        ("repos", "Contributed to", format_num(contributed_to)),
    ]

    row_svg = []
    y = 26
    for key, label, val in rows:
        row_svg.append(
            f'  <g transform="translate(18, {y - 12})">\n'
            f'    <svg width="15" height="15" viewBox="0 0 16 16" fill="{icon_color}"><path d="{icons[key]}"/></svg>\n'
            f'    <text x="24" y="12" class="label">{html.escape(label)}:</text>\n'
            f'    <text x="240" y="12" text-anchor="end" class="value">{html.escape(val)}</text>\n'
            f'  </g>'
        )
        y += 25

    # Circular ring on the right showing upstream merged PRs
    r = 42
    cx, cy = 332, 72
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="400" height="145" viewBox="0 0 400 145" role="img" aria-label="GitHub Stats for {html.escape(USERNAME)}">
  <title>GitHub Stats for {html.escape(USERNAME)}</title>
  <style>
    .label {{ font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {muted}; }}
    .value {{ font: 700 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {fg}; font-variant-numeric: tabular-nums; }}
    .ring-num {{ font: 700 24px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {fg}; font-variant-numeric: tabular-nums; }}
    .ring-sub {{ font: 600 9.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {muted}; }}
  </style>
  <rect width="400" height="145" rx="6" fill="{bg}" />
{chr(10).join(row_svg)}
  <g>
    <circle cx="{cx}" cy="{cy}" r="{r + 4}" fill="none" stroke="{ring_track}" stroke-width="1.5" />
    <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{accent}" stroke-width="4" />
    <text x="{cx}" y="{cy + 1}" text-anchor="middle" class="ring-num">{upstream_merged}</text>
    <text x="{cx}" y="{cy + 16}" text-anchor="middle" class="ring-sub">Upstream PRs</text>
  </g>
</svg>
'''


def aggregate_languages(user: dict) -> list[tuple[str, str, float]]:
    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name.lower() in HIDDEN_LANGS:
                continue
            totals[name] = totals.get(name, 0) + int(edge["size"])
            if name not in colors:
                colors[name] = edge["node"].get("color") or "#8b949e"

    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:TOP_LANG_LIMIT]
    grand_total = sum(size for _, size in ranked) or 1
    return [(name, colors[name], (size / grand_total) * 100.0) for name, size in ranked]


def render_langs_svg(langs: list[tuple[str, str, float]], theme: str) -> str:
    fg = "#e6edf3" if theme == "dark" else "#24292f"
    muted = "#8b949e" if theme == "dark" else "#57606a"

    width = 340
    bar_x = 0
    bar_y = 6
    bar_w = 340
    bar_h = 8

    bar_segments = []
    cur_x = float(bar_x)
    for idx, (name, color, pct) in enumerate(langs):
        seg_w = (bar_w - (cur_x - bar_x)) if idx == len(langs) - 1 else (bar_w * pct / 100.0)
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 0.5):.2f}" height="{bar_h}" fill="{color}" />'
        )
        cur_x += seg_w

    legend_items = []
    for idx, (name, color, pct) in enumerate(langs):
        col = idx % 2
        row = idx // 2
        lx = 2 + col * 172
        ly = 34 + row * 22
        legend_items.append(
            f'  <g transform="translate({lx}, {ly})">\n'
            f'    <circle cx="5" cy="-4" r="4.5" fill="{color}" />\n'
            f'    <text x="16" y="0" class="lang">{html.escape(name)} <tspan class="pct">{pct:.1f}%</tspan></text>\n'
            f'  </g>'
        )

    height = 34 + ((len(langs) + 1) // 2) * 22 + 4
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Most Used Languages for {html.escape(USERNAME)}">
  <title>Most Used Languages</title>
  <style>
    .lang {{ font: 600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {fg}; }}
    .pct {{ font: 400 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {muted}; font-variant-numeric: tabular-nums; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4" />
    </clipPath>
  </defs>
  <g clip-path="url(#bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
</svg>
'''


def render_compact_stats(merged: int) -> str:
    """Use the badge alone when a floated card is narrower than its labels."""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="138" height="108" viewBox="0 0 138 108"
  role="img" aria-label="{merged} merged upstream pull requests">
  <title>{merged} merged upstream pull requests</title>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: #24292f }}
    @media (prefers-color-scheme: dark) {{ text {{ fill: #e6edf3 }} }}
  </style>
  <circle cx="77" cy="54" r="50" fill="none" stroke="#3986db" stroke-opacity=".28" />
  <circle cx="77" cy="54" r="46" fill="none" stroke="#2677d9" stroke-width="4" />
  <text x="77" y="54" text-anchor="middle" font-weight="700" font-size="29">{merged}</text>
  <text x="77" y="71" text-anchor="middle" font-weight="600" font-size="11">Upstream PRs</text>
</svg>
'''


def render_compact_languages(langs: list[tuple[str, str, float]]) -> str:
    height = 36 * len(langs)
    items = []
    for row, (name, color, pct) in enumerate(langs):
        items.append(
            f'  <g transform="translate(0 {row * 36 + 14})">\n'
            f'    <circle cx="5" cy="-4" r="4" fill="{color}" />\n'
            f'    <text x="15" font-size="14" font-weight="600">{html.escape(name)}</text>\n'
            f'    <text x="15" y="15" font-size="12">{pct:.1f}%</text>\n'
            f'  </g>'
        )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="108" height="{height}" viewBox="0 0 108 {height}"
  role="img" aria-label="Most used languages">
  <title>Most used languages</title>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: #24292f }}
    @media (prefers-color-scheme: dark) {{ text {{ fill: #e6edf3 }} }}
  </style>
{chr(10).join(items)}
</svg>
'''


def main() -> None:
    upstream_merged, upstream_repos = selected_counts(
        (ROOT / "index.html").read_text(encoding="utf-8"),
        (ROOT / "README.md").read_text(encoding="utf-8"),
    )
    user = fetch_data()
    langs = aggregate_languages(user)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        (OUT_DIR / f"stats-{theme}.svg").write_text(
            render_stats_svg(user, upstream_merged, upstream_repos, theme), encoding="utf-8"
        )
        (OUT_DIR / f"top-langs-{theme}.svg").write_text(
            render_langs_svg(langs, theme), encoding="utf-8"
        )
    (OUT_DIR / "stats-compact.svg").write_text(render_compact_stats(upstream_merged), encoding="utf-8")
    (OUT_DIR / "top-langs-compact.svg").write_text(render_compact_languages(langs), encoding="utf-8")
    print(f"Generated 6 SVGs in {OUT_DIR} (upstream_merged={upstream_merged})")


if __name__ == "__main__":
    main()
