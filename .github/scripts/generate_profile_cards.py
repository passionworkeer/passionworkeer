#!/usr/bin/env python3
"""Generate editorial warm-paper GitHub profile SVGs (light, dark, compact).

Palette, typography, and the 3D Trace Manifold projection mirror wangjianjun.xyz.
GitHub supplies live account metrics; merged PR totals read the reviewed archive
so the profile, Pages archive, and portfolio website stay in lockstep.
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import subprocess
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "passionworkeer")
HIDDEN_LANGS = {"html", "powershell", "css"}
TOP_LANG_LIMIT = 6
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "generated"

FONT_SERIF = "'Iowan Old Style', 'Palatino Linotype', 'Book Antiqua', Georgia, 'Songti SC', 'STSong', serif"
FONT_SANS = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif"
FONT_MONO = "'SF Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

PALETTES = {
    "light": {
        "bg": "#faf9f5",
        "surface": "#f0eee6",
        "border": "#e5e1d5",
        "border_strong": "#cdc7b6",
        "fg": "#141413",
        "muted": "#57554e",
        "faint": "#6e6b62",
        "accent": "#b24d2e",
        "clay": "#d97757",
        "ink": "#141413",
    },
    "dark": {
        "bg": "#1c1b19",
        "surface": "#242320",
        "border": "#2b2925",
        "border_strong": "#413e37",
        "fg": "#f4f2ec",
        "muted": "#b5b1a6",
        "faint": "#938f84",
        "accent": "#e28765",
        "clay": "#e0805e",
        "ink": "#f4f2ec",
    },
}

# Exact 3D state manifold geometry mirrored from wangjianjun.xyz/src/lib/trace-manifold.ts
MANIFOLD_VERTICES = (
    (0.0, -0.82, 0.92),
    (0.86, -0.72, 0.34),
    (0.54, -0.76, -0.74),
    (-0.56, -0.74, -0.72),
    (-0.86, -0.78, 0.32),
    (0.0, 0.0, 0.0),
    (1.08, 0.04, 0.16),
    (0.42, -0.06, -0.96),
    (-0.82, 0.06, -0.68),
    (-0.98, -0.02, 0.48),
    (0.24, 0.08, 1.02),
    (0.64, 0.78, 0.56),
    (0.06, 0.84, -0.78),
    (-0.74, 0.76, 0.18),
)

MANIFOLD_LATTICE = (
    (0, 1), (1, 2), (2, 3), (3, 4), (4, 0),
    (6, 7), (7, 8), (8, 9), (9, 10), (10, 6),
    (11, 12), (12, 13), (13, 11),
    (0, 10), (1, 6), (2, 7), (3, 8), (4, 9),
    (6, 11), (7, 12), (8, 12), (9, 13), (10, 11),
    (5, 0), (5, 2), (5, 6), (5, 9), (5, 11), (5, 12), (5, 13),
)

MANIFOLD_TRACE = (4, 9, 5, 1, 6, 11)
MANIFOLD_INTERCEPTED = {3, 12}
MANIFOLD_INTERCEPTED_EDGES = ((5, 3), (5, 12))

STACK_GROUPS = (
    ("01 · LANGUAGES", ("Rust", "Go", "Python", "TypeScript", "SQL", "Shell")),
    ("02 · BACKEND & INFRA", ("FastAPI", "Node.js", "Redis", "MySQL", "Docker", "Linux")),
    ("03 · AI & WORKFLOWS", ("MCP", "Agent Eval", "React", "Next.js", "GitHub Actions", "Figma")),
)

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
            or "100+ stars" in readme):
        raise ValueError("Refresh the profile and archive together")
    return count, repos


def format_num(n: int) -> str:
    if n >= 10_000:
        return f"{n / 1000:.1f}k"
    return f"{n:,}"


def project_manifold(cx: float, cy: float, radius: float) -> list[tuple[float, float, float]]:
    ax, ay = 0.34, -0.58
    cos_y, sin_y = math.cos(ay), math.sin(ay)
    cos_x, sin_x = math.cos(ax), math.sin(ax)
    fov = 4.2
    projected = []
    for vx, vy, vz in MANIFOLD_VERTICES:
        x1 = vx * cos_y - vz * sin_y
        z1 = vx * sin_y + vz * cos_y
        y2 = vy * cos_x - z1 * sin_x
        z2 = vy * sin_x + z1 * cos_x
        scale = fov / (fov + z2 + 1.15)
        projected.append((cx + x1 * radius * scale, cy + y2 * radius * scale, z2))
    return projected


def render_manifold_svg(cx: float, cy: float, radius: float, palette: dict[str, str]) -> str:
    pts = project_manifold(cx, cy, radius)
    trace_set = set(MANIFOLD_TRACE)
    parts = [
        f'    <ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{radius * 0.96:.1f}" ry="{radius * 0.32:.1f}" '
        f'fill="none" stroke="{palette["ink"]}" stroke-opacity="0.14" stroke-dasharray="2 5" />'
    ]
    ordered_edges = sorted(MANIFOLD_LATTICE, key=lambda pair: (pts[pair[0]][2] + pts[pair[1]][2]) * 0.5, reverse=True)
    for a, b in ordered_edges:
        depth = max(0.18, min(1.0, (1.4 - (pts[a][2] + pts[b][2]) * 0.5) / 2.5))
        opacity = 0.07 + depth * 0.12
        width = 0.8 + depth * 0.3
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["ink"]}" stroke-opacity="{opacity:.2f}" stroke-width="{width:.2f}" />'
        )
    for a, b in MANIFOLD_INTERCEPTED_EDGES:
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["clay"]}" stroke-opacity="0.45" stroke-dasharray="3 4" stroke-width="1.15" />'
        )
    for a, b in zip(MANIFOLD_TRACE, MANIFOLD_TRACE[1:]):
        depth = max(0.35, min(1.0, (1.45 - (pts[a][2] + pts[b][2]) * 0.5) / 2.4))
        opacity = 0.55 + depth * 0.38
        width = 1.45 + depth * 0.55
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["clay"]}" stroke-opacity="{opacity:.2f}" stroke-width="{width:.2f}" stroke-linecap="round" />'
        )
    for idx, (px, py, pz) in sorted(enumerate(pts), key=lambda item: item[1][2], reverse=True):
        depth = max(0.25, min(1.0, (1.5 - pz) / 2.6))
        if idx in trace_set:
            r = 2.6 + depth * 1.1
            parts.append(f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r + 2.2:.1f}" fill="{palette["bg"]}" />')
            parts.append(f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{palette["clay"]}" />')
        elif idx in MANIFOLD_INTERCEPTED:
            r = 3.2 + depth * 0.6
            parts.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{palette["bg"]}" '
                f'stroke="{palette["clay"]}" stroke-width="1.25" />'
            )
        else:
            r = 1.5 + depth * 0.8
            opacity = 0.24 + depth * 0.30
            parts.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" '
                f'fill="{palette["ink"]}" fill-opacity="{opacity:.2f}" />'
            )
    return "\n".join(parts)


def render_hero_svg(upstream_merged: int, theme: str) -> str:
    p = PALETTES[theme]
    manifold = render_manifold_svg(712.0, 104.0, 88.0, p)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="226" viewBox="0 0 860 226" role="img" aria-label="Jianjun Wang · 王健俊 — Backend systems and AI agent evaluation">
  <title>Jianjun Wang · 王健俊 — Backend systems &amp; AI agent evaluation</title>
  <style>
    .eyebrow {{ font: 500 10.5px {FONT_MONO}; letter-spacing: 0.08em; fill: {p["accent"]}; }}
    .name {{ font: 600 36px {FONT_SERIF}; letter-spacing: -0.025em; fill: {p["fg"]}; }}
    .name-dot {{ font: 600 36px {FONT_SANS}; fill: {p["clay"]}; }}
    .name-zh {{ font: 400 15.5px {FONT_SERIF}; fill: {p["faint"]}; }}
    .role {{ font: 500 16.5px {FONT_SERIF}; letter-spacing: -0.01em; fill: {p["fg"]}; }}
    .bio {{ font: 400 12px {FONT_SANS}; fill: {p["muted"]}; }}
    .idx {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.1em; fill: {p["accent"]}; }}
    .metric {{ font: 600 13px {FONT_SANS}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .sub {{ font: 400 10.5px {FONT_SANS}; fill: {p["muted"]}; }}
    .sub-accent {{ font: 500 10.5px {FONT_MONO}; fill: {p["accent"]}; }}
    .caption {{ font: 500 8.5px {FONT_MONO}; letter-spacing: 0.1em; fill: {p["faint"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="859" height="225" rx="12" fill="{p["bg"]}" stroke="{p["border"]}" />
  <text x="36" y="38" class="eyebrow">SZTU ’28 · BACKEND INTERN AT TENCENT</text>
  <text x="36" y="81" class="name">Jianjun Wang<tspan class="name-dot">.</tspan><tspan dx="12" class="name-zh">王健俊</tspan></text>
  <text x="36" y="109" class="role">Backend systems &amp; AI agent evaluation</text>
  <text x="36" y="131" class="bio">Code &amp; upstream work live here · interactive demos &amp; write-ups on wangjianjun.xyz</text>

  <line x1="36" y1="152" x2="554" y2="152" stroke="{p["border"]}" />
  <g transform="translate(36, 170)">
    <text x="0" y="0" class="idx">01</text>
    <text x="0" y="18" class="metric">3 Internships</text>
    <text x="0" y="34" class="sub">Tencent · Kuaishou · Bananain</text>
  </g>
  <line x1="208" y1="162" x2="208" y2="207" stroke="{p["border"]}" />
  <g transform="translate(224, 170)">
    <text x="0" y="0" class="idx">02</text>
    <text x="0" y="18" class="metric">{upstream_merged} Merged PRs</text>
    <text x="0" y="34" class="sub">Upstream infrastructure</text>
  </g>
  <line x1="396" y1="162" x2="396" y2="207" stroke="{p["border"]}" />
  <g transform="translate(412, 170)">
    <text x="0" y="0" class="idx">03</text>
    <text x="0" y="18" class="metric">Eval &amp; Notes</text>
    <text x="0" y="34" class="sub-accent">wangjianjun.xyz ↗</text>
  </g>

  <g aria-hidden="true">
{manifold}
    <text x="712" y="206" text-anchor="middle" class="caption">AGENT TRACE · 3D STATE MANIFOLD</text>
  </g>
</svg>
'''


def render_compact_hero(upstream_merged: int) -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="202" viewBox="0 0 420 202" role="img" aria-label="Jianjun Wang · 王健俊 — Backend systems and AI agent evaluation">
  <title>Jianjun Wang · 王健俊 — Backend systems &amp; AI agent evaluation</title>
  <style>
    .card {{ fill: {lp["bg"]}; stroke: {lp["border"]}; }}
    .rule {{ stroke: {lp["border"]}; }}
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.08em; fill: {lp["accent"]}; }}
    .name {{ font: 600 28px {FONT_SERIF}; letter-spacing: -0.025em; fill: {lp["fg"]}; }}
    .name-dot {{ font: 600 28px {FONT_SANS}; fill: {lp["clay"]}; }}
    .name-zh {{ font: 400 13.5px {FONT_SERIF}; fill: {lp["faint"]}; }}
    .role {{ font: 500 14.5px {FONT_SERIF}; fill: {lp["fg"]}; }}
    .bio {{ font: 400 11px {FONT_SANS}; fill: {lp["muted"]}; }}
    .idx {{ font: 500 9px {FONT_MONO}; letter-spacing: 0.1em; fill: {lp["accent"]}; }}
    .metric {{ font: 600 12.5px {FONT_SANS}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    .sub {{ font: 400 10px {FONT_SANS}; fill: {lp["muted"]}; }}
    .sub-accent {{ font: 500 10px {FONT_MONO}; fill: {lp["accent"]}; }}
    @media (prefers-color-scheme: dark) {{
      .card {{ fill: {dp["bg"]}; stroke: {dp["border"]}; }}
      .rule {{ stroke: {dp["border"]}; }}
      .eyebrow, .idx, .sub-accent {{ fill: {dp["accent"]}; }}
      .name, .role, .metric {{ fill: {dp["fg"]}; }}
      .name-dot {{ fill: {dp["clay"]}; }}
      .name-zh {{ fill: {dp["faint"]}; }}
      .bio, .sub {{ fill: {dp["muted"]}; }}
    }}
  </style>
  <rect class="card" x="0.5" y="0.5" width="419" height="201" rx="12" />
  <text x="22" y="32" class="eyebrow">SZTU ’28 · BACKEND INTERN AT TENCENT</text>
  <text x="22" y="67" class="name">Jianjun Wang<tspan class="name-dot">.</tspan><tspan dx="10" class="name-zh">王健俊</tspan></text>
  <text x="22" y="92" class="role">Backend systems &amp; AI agent evaluation</text>
  <text x="22" y="112" class="bio">Code here · interactive demos &amp; write-ups on wangjianjun.xyz</text>
  <line class="rule" x1="22" y1="130" x2="398" y2="130" />
  <g transform="translate(22, 148)">
    <text x="0" y="0" class="idx">01</text>
    <text x="0" y="17" class="metric">3 Internships</text>
    <text x="0" y="32" class="sub">Tencent · Kuaishou · Bananain</text>
  </g>
  <line class="rule" x1="210" y1="140" x2="210" y2="184" />
  <g transform="translate(226, 148)">
    <text x="0" y="0" class="idx">02</text>
    <text x="0" y="17" class="metric">{upstream_merged} Merged PRs</text>
    <text x="0" y="32" class="sub-accent">wangjianjun.xyz ↗</text>
  </g>
</svg>
'''


def render_stats_svg(user: dict, upstream_merged: int, theme: str) -> str:
    p = PALETTES[theme]
    cc = user["contributionsCollection"]
    commits = int(cc["totalCommitContributions"])
    total_prs = int(user["pullRequests"]["totalCount"])
    total_issues = int(user["issues"]["totalCount"])
    contributed_to = int(user["repositoriesContributedTo"]["totalCount"])

    rows = (
        ("Commits (1y)", format_num(commits)),
        ("Pull Requests", format_num(total_prs)),
        ("Issues", format_num(total_issues)),
        ("Contributed Repos", format_num(contributed_to)),
    )

    row_svg = []
    for idx, (label, val) in enumerate(rows):
        y = 60 + idx * 26
        if idx > 0:
            row_svg.append(
                f'  <line x1="22" y1="{y - 17}" x2="258" y2="{y - 17}" stroke="{p["border"]}" stroke-opacity="0.65" />'
            )
        row_svg.append(
            f'  <circle cx="26" cy="{y - 4}" r="2.1" fill="{p["clay"]}" />\n'
            f'  <text x="38" y="{y}" class="label">{html.escape(label)}</text>\n'
            f'  <text x="256" y="{y}" text-anchor="end" class="value">{html.escape(val)}</text>'
        )

    cx, cy = 338, 99
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="160" viewBox="0 0 420 160" role="img" aria-label="GitHub Activity for {html.escape(USERNAME)}">
  <title>GitHub Activity for {html.escape(USERNAME)}</title>
  <style>
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {p["accent"]}; }}
    .handle {{ font: 400 9.5px {FONT_MONO}; fill: {p["faint"]}; }}
    .label {{ font: 500 12px {FONT_SANS}; fill: {p["muted"]}; }}
    .value {{ font: 600 12px {FONT_MONO}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-num {{ font: 600 25px {FONT_SERIF}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-sub {{ font: 500 7.8px {FONT_MONO}; letter-spacing: 0.06em; fill: {p["accent"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="419" height="159" rx="10" fill="{p["bg"]}" stroke="{p["border"]}" />
  <text x="22" y="23" class="eyebrow">GITHUB ACTIVITY · LEDGER</text>
  <text x="398" y="23" text-anchor="end" class="handle">@{html.escape(USERNAME)}</text>
  <line x1="22" y1="35" x2="398" y2="35" stroke="{p["border"]}" />
{chr(10).join(row_svg)}
  <line x1="274" y1="48" x2="274" y2="144" stroke="{p["border"]}" />
  <g>
    <circle cx="{cx}" cy="{cy}" r="45" fill="none" stroke="{p["border_strong"]}" stroke-dasharray="2 4" stroke-width="1" />
    <circle cx="{cx}" cy="{cy}" r="38" fill="none" stroke="{p["clay"]}" stroke-width="2.4" />
    <text x="{cx}" y="{cy + 1}" text-anchor="middle" class="ring-num">{upstream_merged}</text>
    <text x="{cx}" y="{cy + 15}" text-anchor="middle" class="ring-sub">MERGED PRS</text>
  </g>
</svg>
'''


def render_compact_stats(user: dict, upstream_merged: int) -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    cc = user["contributionsCollection"]
    commits = format_num(int(cc["totalCommitContributions"]))
    total_prs = format_num(int(user["pullRequests"]["totalCount"]))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="176" viewBox="0 0 200 176" role="img" aria-label="{upstream_merged} merged upstream pull requests">
  <title>{upstream_merged} merged upstream pull requests</title>
  <style>
    .card {{ fill: {lp["bg"]}; stroke: {lp["border"]}; }}
    .rule {{ stroke: {lp["border"]}; }}
    .orbit {{ stroke: {lp["border_strong"]}; }}
    .ring {{ stroke: {lp["clay"]}; }}
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {lp["accent"]}; }}
    .ring-num {{ font: 600 24px {FONT_SERIF}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-sub {{ font: 500 7.2px {FONT_MONO}; letter-spacing: 0.05em; fill: {lp["accent"]}; }}
    .label {{ font: 500 10.5px {FONT_SANS}; fill: {lp["muted"]}; }}
    .value {{ font: 600 10.5px {FONT_MONO}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    @media (prefers-color-scheme: dark) {{
      .card {{ fill: {dp["bg"]}; stroke: {dp["border"]}; }}
      .rule {{ stroke: {dp["border"]}; }}
      .orbit {{ stroke: {dp["border_strong"]}; }}
      .ring {{ stroke: {dp["clay"]}; }}
      .eyebrow, .ring-sub {{ fill: {dp["accent"]}; }}
      .ring-num, .value {{ fill: {dp["fg"]}; }}
      .label {{ fill: {dp["muted"]}; }}
    }}
  </style>
  <rect class="card" x="0.5" y="0.5" width="199" height="175" rx="10" />
  <text x="16" y="23" class="eyebrow">ACTIVITY</text>
  <line class="rule" x1="16" y1="33" x2="184" y2="33" />
  <circle class="orbit" cx="100" cy="84" r="41" fill="none" stroke-dasharray="2 4" stroke-width="1" />
  <circle class="ring" cx="100" cy="84" r="35" fill="none" stroke-width="2.4" />
  <text x="100" y="85" text-anchor="middle" class="ring-num">{upstream_merged}</text>
  <text x="100" y="98" text-anchor="middle" class="ring-sub">MERGED PRS</text>
  <line class="rule" x1="16" y1="133" x2="184" y2="133" />
  <text x="16" y="149" class="label">Commits (1y)</text>
  <text x="184" y="149" text-anchor="end" class="value">{html.escape(commits)}</text>
  <text x="16" y="165" class="label">Pull Requests</text>
  <text x="184" y="165" text-anchor="end" class="value">{html.escape(total_prs)}</text>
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
    p = PALETTES[theme]
    bar_x, bar_y, bar_w, bar_h = 22, 49, 376, 6.5

    bar_segments = []
    cur_x = float(bar_x)
    for idx, (_name, color, pct) in enumerate(langs):
        seg_w = (bar_w - (cur_x - bar_x)) if idx == len(langs) - 1 else (bar_w * pct / 100.0)
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 0.5):.2f}" height="{bar_h}" fill="{color}" />'
        )
        cur_x += seg_w

    legend_items = []
    for idx, (name, color, pct) in enumerate(langs):
        col = idx % 2
        row = idx // 2
        lx = 22 + col * 196
        rx = lx + 180
        ly = 82 + row * 26
        if col == 0 and row > 0:
            legend_items.append(
                f'  <line x1="22" y1="{ly - 17}" x2="398" y2="{ly - 17}" stroke="{p["border"]}" stroke-opacity="0.6" />'
            )
        legend_items.append(
            f'  <circle cx="{lx + 4}" cy="{ly - 4}" r="3.6" fill="{color}" />\n'
            f'  <text x="{lx + 15}" y="{ly}" class="lang">{html.escape(name)}</text>\n'
            f'  <text x="{rx}" y="{ly}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="160" viewBox="0 0 420 160" role="img" aria-label="Most Used Languages for {html.escape(USERNAME)}">
  <title>Most Used Languages</title>
  <style>
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {p["accent"]}; }}
    .meta {{ font: 400 9.5px {FONT_MONO}; fill: {p["faint"]}; }}
    .lang {{ font: 600 12px {FONT_SANS}; fill: {p["fg"]}; }}
    .pct {{ font: 500 11px {FONT_MONO}; fill: {p["muted"]}; font-variant-numeric: tabular-nums; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="3.2" />
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="419" height="159" rx="10" fill="{p["bg"]}" stroke="{p["border"]}" />
  <text x="22" y="23" class="eyebrow">LANGUAGES · PUBLIC REPOS</text>
  <text x="398" y="23" text-anchor="end" class="meta">TOP {len(langs)}</text>
  <line x1="22" y1="35" x2="398" y2="35" stroke="{p["border"]}" />
  <g clip-path="url(#bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
</svg>
'''


def render_compact_languages(langs: list[tuple[str, str, float]]) -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    bar_x, bar_y, bar_w, bar_h = 16, 43, 168, 5
    bar_segments = []
    cur_x = float(bar_x)
    for idx, (_name, color, pct) in enumerate(langs):
        seg_w = (bar_w - (cur_x - bar_x)) if idx == len(langs) - 1 else (bar_w * pct / 100.0)
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 0.5):.2f}" height="{bar_h}" fill="{color}" />'
        )
        cur_x += seg_w

    items = []
    for row, (name, color, pct) in enumerate(langs):
        y = 68 + row * 19
        items.append(
            f'  <circle cx="20" cy="{y - 4}" r="3.2" fill="{color}" />\n'
            f'  <text x="29" y="{y}" class="lang">{html.escape(name)}</text>\n'
            f'  <text x="184" y="{y}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="176" viewBox="0 0 200 176" role="img" aria-label="Most used languages">
  <title>Most used languages</title>
  <style>
    .card {{ fill: {lp["bg"]}; stroke: {lp["border"]}; }}
    .rule {{ stroke: {lp["border"]}; }}
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {lp["accent"]}; }}
    .lang {{ font: 600 11px {FONT_SANS}; fill: {lp["fg"]}; }}
    .pct {{ font: 500 10.5px {FONT_MONO}; fill: {lp["muted"]}; font-variant-numeric: tabular-nums; }}
    @media (prefers-color-scheme: dark) {{
      .card {{ fill: {dp["bg"]}; stroke: {dp["border"]}; }}
      .rule {{ stroke: {dp["border"]}; }}
      .eyebrow {{ fill: {dp["accent"]}; }}
      .lang {{ fill: {dp["fg"]}; }}
      .pct {{ fill: {dp["muted"]}; }}
    }}
  </style>
  <defs>
    <clipPath id="compact-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="2.5" />
    </clipPath>
  </defs>
  <rect class="card" x="0.5" y="0.5" width="199" height="175" rx="10" />
  <text x="16" y="23" class="eyebrow">LANGUAGES</text>
  <line class="rule" x1="16" y1="33" x2="184" y2="33" />
  <g clip-path="url(#compact-bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(items)}
</svg>
'''


def pill_width(label: str, char_w: float = 6.8, pad: int = 20) -> int:
    return max(38, int(round(len(label) * char_w + pad)))


def render_pill_rows(
    items: tuple[str, ...],
    start_x: int,
    start_y: int,
    max_width: int,
    row_gap: int = 30,
    char_w: float = 6.8,
    pad: int = 20,
    gap: int = 7,
) -> tuple[list[str], int]:
    out = []
    cur_x = start_x
    cur_y = start_y
    rows = 1
    for label in items:
        w = pill_width(label, char_w=char_w, pad=pad)
        if cur_x > start_x and (cur_x - start_x) + w > max_width:
            cur_x = start_x
            cur_y += row_gap
            rows += 1
        out.append(
            f'  <rect class="pill" x="{cur_x}" y="{cur_y}" width="{w}" height="23" rx="5" />\n'
            f'  <text x="{cur_x + w / 2:.1f}" y="{cur_y + 15}" text-anchor="middle" class="pill-text">{html.escape(label)}</text>'
        )
        cur_x += w + gap
    return out, rows


def render_stack_svg(theme: str) -> str:
    p = PALETTES[theme]
    cols = (
        (28, 240, STACK_GROUPS[0]),
        (296, 240, STACK_GROUPS[1]),
        (564, 268, STACK_GROUPS[2]),
    )
    body = []
    for idx, (col_x, col_w, (heading, items)) in enumerate(cols):
        if idx > 0:
            body.append(f'  <line x1="{col_x - 16}" y1="46" x2="{col_x - 16}" y2="114" stroke="{p["border"]}" />')
        body.append(f'  <text x="{col_x}" y="57" class="group">{html.escape(heading)}</text>')
        pills, _ = render_pill_rows(items, col_x, 66, col_w, row_gap=28)
        body.extend(pills)

    all_labels = ", ".join(item for _, items in STACK_GROUPS for item in items)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="128" viewBox="0 0 860 128" role="img" aria-label="Technical stack: {html.escape(all_labels)}">
  <title>Technical Stack</title>
  <style>
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {p["accent"]}; }}
    .meta {{ font: 400 9.5px {FONT_MONO}; fill: {p["faint"]}; }}
    .group {{ font: 500 9px {FONT_MONO}; letter-spacing: 0.08em; fill: {p["muted"]}; }}
    .pill {{ fill: {p["surface"]}; stroke: {p["border"]}; }}
    .pill-text {{ font: 500 10.8px {FONT_MONO}; fill: {p["fg"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="859" height="127" rx="10" fill="{p["bg"]}" stroke="{p["border"]}" />
  <text x="28" y="23" class="eyebrow">TECHNICAL STACK · DAILY TOOLING</text>
  <text x="832" y="23" text-anchor="end" class="meta">SYSTEMS · BACKEND · AI</text>
  <line x1="28" y1="35" x2="832" y2="35" stroke="{p["border"]}" />
{chr(10).join(body)}
</svg>
'''


def render_compact_stack() -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    body = []
    cur_y = 54
    for idx, (heading, items) in enumerate(STACK_GROUPS):
        if idx > 0:
            body.append(f'  <line class="rule" x1="20" y1="{cur_y - 16}" x2="400" y2="{cur_y - 16}" />')
        body.append(f'  <text x="20" y="{cur_y}" class="group">{html.escape(heading)}</text>')
        pills, rows_used = render_pill_rows(items, 20, cur_y + 10, 384, row_gap=28, char_w=5.9, pad=12, gap=5)
        body.extend(pills)
        cur_y += 10 + rows_used * 28 + 24

    height = cur_y - 10
    all_labels = ", ".join(item for _, items in STACK_GROUPS for item in items)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="{height}" viewBox="0 0 420 {height}" role="img" aria-label="Technical stack: {html.escape(all_labels)}">
  <title>Technical Stack</title>
  <style>
    .card {{ fill: {lp["bg"]}; stroke: {lp["border"]}; }}
    .rule {{ stroke: {lp["border"]}; }}
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {lp["accent"]}; }}
    .group {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.08em; fill: {lp["muted"]}; }}
    .pill {{ fill: {lp["surface"]}; stroke: {lp["border"]}; }}
    .pill-text {{ font: 500 10.2px {FONT_MONO}; fill: {lp["fg"]}; }}
    @media (prefers-color-scheme: dark) {{
      .card {{ fill: {dp["bg"]}; stroke: {dp["border"]}; }}
      .rule {{ stroke: {dp["border"]}; }}
      .eyebrow {{ fill: {dp["accent"]}; }}
      .group {{ fill: {dp["muted"]}; }}
      .pill {{ fill: {dp["surface"]}; stroke: {dp["border"]}; }}
      .pill-text {{ fill: {dp["fg"]}; }}
    }}
  </style>
  <rect class="card" x="0.5" y="0.5" width="419" height="{height - 1}" rx="10" />
  <text x="20" y="23" class="eyebrow">TECHNICAL STACK · DAILY TOOLING</text>
  <line class="rule" x1="20" y1="34" x2="400" y2="34" />
{chr(10).join(body)}
</svg>
'''


def main() -> None:
    upstream_merged, _upstream_repos = selected_counts(
        (ROOT / "index.html").read_text(encoding="utf-8"),
        (ROOT / "README.md").read_text(encoding="utf-8"),
    )
    user = fetch_data()
    langs = aggregate_languages(user)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        (OUT_DIR / f"hero-{theme}.svg").write_text(
            render_hero_svg(upstream_merged, theme), encoding="utf-8"
        )
        (OUT_DIR / f"stats-{theme}.svg").write_text(
            render_stats_svg(user, upstream_merged, theme), encoding="utf-8"
        )
        (OUT_DIR / f"top-langs-{theme}.svg").write_text(
            render_langs_svg(langs, theme), encoding="utf-8"
        )
        (OUT_DIR / f"stack-{theme}.svg").write_text(
            render_stack_svg(theme), encoding="utf-8"
        )
    (OUT_DIR / "hero-compact.svg").write_text(render_compact_hero(upstream_merged), encoding="utf-8")
    (OUT_DIR / "stats-compact.svg").write_text(render_compact_stats(user, upstream_merged), encoding="utf-8")
    (OUT_DIR / "top-langs-compact.svg").write_text(render_compact_languages(langs), encoding="utf-8")
    (OUT_DIR / "stack-compact.svg").write_text(render_compact_stack(), encoding="utf-8")
    print(f"Generated 12 SVGs in {OUT_DIR} (upstream_merged={upstream_merged})")


if __name__ == "__main__":
    main()
