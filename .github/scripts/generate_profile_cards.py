#!/usr/bin/env python3
"""Generate transparent editorial GitHub profile SVGs (light, dark, compact).

Designed to sit directly on GitHub's native Light (#ffffff) and Dark (#0d1117 /
#22272e) canvases without opaque card boxes or double borders, carrying the
editorial serif typography, terracotta accent, and 3D Trace Manifold from
wangjianjun.xyz.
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

# Native GitHub canvas foreground/hairlines paired with wangjianjun.xyz terracotta accent.
PALETTES = {
    "light": {
        "fg": "#1f2328",
        "muted": "#59636e",
        "faint": "#6e7781",
        "border": "#d8dee4",
        "border_soft": "#e5e9ee",
        "accent": "#b24d2e",
        "clay": "#d97757",
        "ink": "#1f2328",
        "glow_opacity": "0.18",
    },
    "dark": {
        "fg": "#e6edf3",
        "muted": "#8b949e",
        "faint": "#7d8590",
        "border": "#30363d",
        "border_soft": "#21262d",
        "accent": "#e28765",
        "clay": "#e0805e",
        "ink": "#e6edf3",
        "glow_opacity": "0.24",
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
        opacity = 0.08 + depth * 0.13
        width = 0.8 + depth * 0.3
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["ink"]}" stroke-opacity="{opacity:.2f}" stroke-width="{width:.2f}" />'
        )
    for a, b in MANIFOLD_INTERCEPTED_EDGES:
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["clay"]}" stroke-opacity="0.48" stroke-dasharray="3 4" stroke-width="1.15" />'
        )
    for a, b in zip(MANIFOLD_TRACE, MANIFOLD_TRACE[1:]):
        depth = max(0.35, min(1.0, (1.45 - (pts[a][2] + pts[b][2]) * 0.5) / 2.4))
        opacity = 0.60 + depth * 0.35
        width = 1.45 + depth * 0.55
        parts.append(
            f'    <line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
            f'stroke="{palette["clay"]}" stroke-opacity="{opacity:.2f}" stroke-width="{width:.2f}" stroke-linecap="round" />'
        )
    # Translucent halos instead of opaque fills so the artwork blends cleanly on any canvas.
    for idx, (px, py, pz) in sorted(enumerate(pts), key=lambda item: item[1][2], reverse=True):
        depth = max(0.25, min(1.0, (1.5 - pz) / 2.6))
        if idx in trace_set:
            r = 2.6 + depth * 1.0
            parts.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r + 2.8:.1f}" '
                f'fill="{palette["clay"]}" fill-opacity="{palette["glow_opacity"]}" />'
            )
            parts.append(f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{palette["clay"]}" />')
        elif idx in MANIFOLD_INTERCEPTED:
            r = 3.2 + depth * 0.5
            parts.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="none" '
                f'stroke="{palette["clay"]}" stroke-width="1.35" />'
            )
        else:
            r = 1.5 + depth * 0.75
            opacity = 0.24 + depth * 0.30
            parts.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" '
                f'fill="{palette["ink"]}" fill-opacity="{opacity:.2f}" />'
            )
    return "\n".join(parts)


def render_hero_svg(upstream_merged: int, theme: str) -> str:
    p = PALETTES[theme]
    manifold = render_manifold_svg(728.0, 92.0, 86.0, p)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="202" viewBox="0 0 860 202" fill="none" role="img" aria-label="Jianjun Wang · 王健俊 — Backend systems and AI agent evaluation">
  <title>Jianjun Wang · 王健俊 — Backend systems &amp; AI agent evaluation</title>
  <style>
    .eyebrow {{ font: 500 10.5px {FONT_MONO}; letter-spacing: 0.08em; fill: {p["accent"]}; }}
    .name {{ font: 600 37px {FONT_SERIF}; letter-spacing: -0.025em; fill: {p["fg"]}; }}
    .name-dot {{ font: 600 37px {FONT_SANS}; fill: {p["clay"]}; }}
    .name-zh {{ font: 400 16px {FONT_SERIF}; fill: {p["faint"]}; }}
    .role {{ font: 500 17px {FONT_SERIF}; letter-spacing: -0.01em; fill: {p["fg"]}; }}
    .bio {{ font: 400 12.5px {FONT_SANS}; fill: {p["muted"]}; }}
    .idx {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.1em; fill: {p["accent"]}; }}
    .metric {{ font: 600 13px {FONT_SANS}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .sub {{ font: 400 10.5px {FONT_SANS}; fill: {p["muted"]}; }}
    .sub-accent {{ font: 500 10.5px {FONT_MONO}; fill: {p["accent"]}; }}
    .caption {{ font: 500 8.5px {FONT_MONO}; letter-spacing: 0.1em; fill: {p["faint"]}; }}
  </style>
  <text x="2" y="18" class="eyebrow">SZTU ’28 · BACKEND INTERN AT TENCENT</text>
  <text x="2" y="61" class="name">Jianjun Wang<tspan class="name-dot">.</tspan><tspan dx="12" class="name-zh">王健俊</tspan></text>
  <text x="2" y="89" class="role">Backend systems &amp; AI agent evaluation</text>
  <text x="2" y="112" class="bio">Code &amp; upstream work live here · interactive demos &amp; write-ups on wangjianjun.xyz</text>

  <line x1="2" y1="132" x2="554" y2="132" stroke="{p["border"]}" />
  <g transform="translate(2, 150)">
    <text x="0" y="0" class="idx">01</text>
    <text x="0" y="18" class="metric">3 Internships</text>
    <text x="0" y="34" class="sub">Tencent · Kuaishou · Bananain</text>
  </g>
  <line x1="184" y1="142" x2="184" y2="187" stroke="{p["border"]}" />
  <g transform="translate(202, 150)">
    <text x="0" y="0" class="idx">02</text>
    <text x="0" y="18" class="metric">{upstream_merged} Merged PRs</text>
    <text x="0" y="34" class="sub">Upstream infrastructure</text>
  </g>
  <line x1="380" y1="142" x2="380" y2="187" stroke="{p["border"]}" />
  <g transform="translate(398, 150)">
    <text x="0" y="0" class="idx">03</text>
    <text x="0" y="18" class="metric">Eval &amp; Notes</text>
    <text x="0" y="34" class="sub-accent">wangjianjun.xyz ↗</text>
  </g>

  <g aria-hidden="true">
{manifold}
    <text x="728" y="189" text-anchor="middle" class="caption">AGENT TRACE · 3D STATE MANIFOLD</text>
  </g>
  <line x1="0" y1="201" x2="860" y2="201" stroke="{p["border"]}" />
</svg>
'''


def render_compact_hero(upstream_merged: int) -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="186" viewBox="0 0 420 186" fill="none" role="img" aria-label="Jianjun Wang · 王健俊 — Backend systems and AI agent evaluation">
  <title>Jianjun Wang · 王健俊 — Backend systems &amp; AI agent evaluation</title>
  <style>
    .rule {{ stroke: {lp["border"]}; }}
    .eyebrow {{ font: 500 10px {FONT_MONO}; letter-spacing: 0.08em; fill: {lp["accent"]}; }}
    .name {{ font: 600 30px {FONT_SERIF}; letter-spacing: -0.025em; fill: {lp["fg"]}; }}
    .name-dot {{ font: 600 30px {FONT_SANS}; fill: {lp["clay"]}; }}
    .name-zh {{ font: 400 14px {FONT_SERIF}; fill: {lp["faint"]}; }}
    .role {{ font: 500 15px {FONT_SERIF}; fill: {lp["fg"]}; }}
    .bio {{ font: 400 11.5px {FONT_SANS}; fill: {lp["muted"]}; }}
    .idx {{ font: 500 9px {FONT_MONO}; letter-spacing: 0.1em; fill: {lp["accent"]}; }}
    .metric {{ font: 600 13px {FONT_SANS}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    .sub {{ font: 400 10.5px {FONT_SANS}; fill: {lp["muted"]}; }}
    .sub-accent {{ font: 500 10.5px {FONT_MONO}; fill: {lp["accent"]}; }}
    @media (prefers-color-scheme: dark) {{
      .rule {{ stroke: {dp["border"]}; }}
      .eyebrow, .idx, .sub-accent {{ fill: {dp["accent"]}; }}
      .name, .role, .metric {{ fill: {dp["fg"]}; }}
      .name-dot {{ fill: {dp["clay"]}; }}
      .name-zh {{ fill: {dp["faint"]}; }}
      .bio, .sub {{ fill: {dp["muted"]}; }}
    }}
  </style>
  <text x="2" y="16" class="eyebrow">SZTU ’28 · BACKEND INTERN AT TENCENT</text>
  <text x="2" y="53" class="name">Jianjun Wang<tspan class="name-dot">.</tspan><tspan dx="10" class="name-zh">王健俊</tspan></text>
  <text x="2" y="78" class="role">Backend systems &amp; AI agent evaluation</text>
  <text x="2" y="99" class="bio">Code here · interactive demos &amp; write-ups on wangjianjun.xyz</text>
  <line class="rule" x1="2" y1="116" x2="418" y2="116" />
  <g transform="translate(2, 134)">
    <text x="0" y="0" class="idx">01</text>
    <text x="0" y="18" class="metric">3 Internships</text>
    <text x="0" y="34" class="sub">Tencent · Kuaishou · Bananain</text>
  </g>
  <line class="rule" x1="208" y1="126" x2="208" y2="171" />
  <g transform="translate(226, 134)">
    <text x="0" y="0" class="idx">02</text>
    <text x="0" y="18" class="metric">{upstream_merged} Merged PRs</text>
    <text x="0" y="34" class="sub-accent">wangjianjun.xyz ↗</text>
  </g>
  <line class="rule" x1="0" y1="185" x2="420" y2="185" />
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


def render_activity_svg(
    user: dict,
    langs: list[tuple[str, str, float]],
    upstream_merged: int,
    theme: str,
) -> str:
    p = PALETTES[theme]
    cc = user["contributionsCollection"]
    rows = (
        ("Commits (1y)", format_num(int(cc["totalCommitContributions"]))),
        ("Pull Requests", format_num(int(user["pullRequests"]["totalCount"]))),
        ("Issues", format_num(int(user["issues"]["totalCount"]))),
        ("Contributed Repos", format_num(int(user["repositoriesContributedTo"]["totalCount"]))),
    )

    row_svg = []
    for idx, (label, val) in enumerate(rows):
        y = 54 + idx * 25
        if idx > 0:
            row_svg.append(
                f'  <line x1="2" y1="{y - 16}" x2="256" y2="{y - 16}" stroke="{p["border_soft"]}" />'
            )
        row_svg.append(
            f'  <circle cx="6" cy="{y - 4}" r="2" fill="{p["clay"]}" />\n'
            f'  <text x="18" y="{y}" class="label">{html.escape(label)}</text>\n'
            f'  <text x="256" y="{y}" text-anchor="end" class="value">{html.escape(val)}</text>'
        )

    bar_x, bar_y, bar_w, bar_h = 460, 42, 398, 6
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
        lx = 460 + col * 210
        rx = lx + 188
        ly = 74 + row * 26
        if col == 0 and row > 0:
            legend_items.append(
                f'  <line x1="460" y1="{ly - 17}" x2="858" y2="{ly - 17}" stroke="{p["border_soft"]}" />'
            )
        legend_items.append(
            f'  <circle cx="{lx + 4}" cy="{ly - 4}" r="3.6" fill="{color}" />\n'
            f'  <text x="{lx + 15}" y="{ly}" class="lang">{html.escape(name)}</text>\n'
            f'  <text x="{rx}" y="{ly}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    cx, cy = 342, 88
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="150" viewBox="0 0 860 150" fill="none" role="img" aria-label="GitHub Activity and Most Used Languages for {html.escape(USERNAME)}">
  <title>GitHub Activity &amp; Languages for {html.escape(USERNAME)}</title>
  <style>
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {p["accent"]}; }}
    .meta {{ font: 400 9.5px {FONT_MONO}; fill: {p["faint"]}; }}
    .label {{ font: 500 12px {FONT_SANS}; fill: {p["muted"]}; }}
    .value {{ font: 600 12px {FONT_MONO}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-num {{ font: 600 24px {FONT_SERIF}; fill: {p["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-sub {{ font: 500 7.6px {FONT_MONO}; letter-spacing: 0.06em; fill: {p["accent"]}; }}
    .lang {{ font: 600 12px {FONT_SANS}; fill: {p["fg"]}; }}
    .pct {{ font: 500 11.5px {FONT_MONO}; fill: {p["muted"]}; font-variant-numeric: tabular-nums; }}
  </style>
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="3" />
    </clipPath>
  </defs>
  <line x1="0" y1="0.5" x2="860" y2="0.5" stroke="{p["border"]}" />
  <text x="2" y="24" class="eyebrow">01 / GITHUB ACTIVITY</text>
  <text x="414" y="24" text-anchor="end" class="meta">@{html.escape(USERNAME)}</text>
{chr(10).join(row_svg)}
  <g>
    <circle cx="{cx}" cy="{cy}" r="43" fill="none" stroke="{p["border"]}" stroke-dasharray="2 4" stroke-width="1" />
    <circle cx="{cx}" cy="{cy}" r="36" fill="none" stroke="{p["clay"]}" stroke-width="2.2" />
    <text x="{cx}" y="{cy + 1}" text-anchor="middle" class="ring-num">{upstream_merged}</text>
    <text x="{cx}" y="{cy + 14}" text-anchor="middle" class="ring-sub">MERGED PRS</text>
  </g>

  <line x1="438" y1="14" x2="438" y2="136" stroke="{p["border"]}" />

  <text x="460" y="24" class="eyebrow">02 / LANGUAGES</text>
  <text x="858" y="24" text-anchor="end" class="meta">PUBLIC REPOS</text>
  <g clip-path="url(#lang-bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
  <line x1="0" y1="149.5" x2="860" y2="149.5" stroke="{p["border"]}" />
</svg>
'''


def render_compact_activity(
    user: dict,
    langs: list[tuple[str, str, float]],
    upstream_merged: int,
) -> str:
    lp, dp = PALETTES["light"], PALETTES["dark"]
    cc = user["contributionsCollection"]
    rows = (
        ("Commits (1y)", format_num(int(cc["totalCommitContributions"]))),
        ("Pull Requests", format_num(int(user["pullRequests"]["totalCount"]))),
        ("Issues", format_num(int(user["issues"]["totalCount"]))),
        ("Contributed Repos", format_num(int(user["repositoriesContributedTo"]["totalCount"]))),
    )

    row_svg = []
    for idx, (label, val) in enumerate(rows):
        y = 52 + idx * 23
        if idx > 0:
            row_svg.append(f'  <line class="rule-soft" x1="2" y1="{y - 15}" x2="256" y2="{y - 15}" />')
        row_svg.append(
            f'  <circle class="dot" cx="6" cy="{y - 4}" r="2" />\n'
            f'  <text x="17" y="{y}" class="label">{html.escape(label)}</text>\n'
            f'  <text x="256" y="{y}" text-anchor="end" class="value">{html.escape(val)}</text>'
        )

    bar_x, bar_y, bar_w, bar_h = 2, 178, 416, 6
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
        lx = 2 + col * 218
        rx = lx + 198
        ly = 208 + row * 24
        if col == 0 and row > 0:
            legend_items.append(f'  <line class="rule-soft" x1="2" y1="{ly - 16}" x2="418" y2="{ly - 16}" />')
        legend_items.append(
            f'  <circle cx="{lx + 4}" cy="{ly - 4}" r="3.4" fill="{color}" />\n'
            f'  <text x="{lx + 14}" y="{ly}" class="lang">{html.escape(name)}</text>\n'
            f'  <text x="{rx}" y="{ly}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="272" viewBox="0 0 420 272" fill="none" role="img" aria-label="GitHub Activity and Most Used Languages for {html.escape(USERNAME)}">
  <title>GitHub Activity &amp; Languages</title>
  <style>
    .rule {{ stroke: {lp["border"]}; }}
    .rule-soft {{ stroke: {lp["border_soft"]}; }}
    .orbit {{ stroke: {lp["border"]}; }}
    .ring {{ stroke: {lp["clay"]}; }}
    .dot {{ fill: {lp["clay"]}; }}
    .eyebrow {{ font: 500 9.5px {FONT_MONO}; letter-spacing: 0.09em; fill: {lp["accent"]}; }}
    .meta {{ font: 400 9.5px {FONT_MONO}; fill: {lp["faint"]}; }}
    .label {{ font: 500 12px {FONT_SANS}; fill: {lp["muted"]}; }}
    .value {{ font: 600 12px {FONT_MONO}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-num {{ font: 600 23px {FONT_SERIF}; fill: {lp["fg"]}; font-variant-numeric: tabular-nums; }}
    .ring-sub {{ font: 500 7.2px {FONT_MONO}; letter-spacing: 0.06em; fill: {lp["accent"]}; }}
    .lang {{ font: 600 12px {FONT_SANS}; fill: {lp["fg"]}; }}
    .pct {{ font: 500 11px {FONT_MONO}; fill: {lp["muted"]}; font-variant-numeric: tabular-nums; }}
    @media (prefers-color-scheme: dark) {{
      .rule {{ stroke: {dp["border"]}; }}
      .rule-soft {{ stroke: {dp["border_soft"]}; }}
      .orbit {{ stroke: {dp["border"]}; }}
      .ring {{ stroke: {dp["clay"]}; }}
      .dot {{ fill: {dp["clay"]}; }}
      .eyebrow, .ring-sub {{ fill: {dp["accent"]}; }}
      .meta {{ fill: {dp["faint"]}; }}
      .label, .pct {{ fill: {dp["muted"]}; }}
      .value, .ring-num, .lang {{ fill: {dp["fg"]}; }}
    }}
  </style>
  <defs>
    <clipPath id="compact-lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="3" />
    </clipPath>
  </defs>
  <line class="rule" x1="0" y1="0.5" x2="420" y2="0.5" />
  <text x="2" y="23" class="eyebrow">01 / GITHUB ACTIVITY</text>
  <text x="418" y="23" text-anchor="end" class="meta">@{html.escape(USERNAME)}</text>
{chr(10).join(row_svg)}
  <g>
    <circle class="orbit" cx="348" cy="84" r="41" fill="none" stroke-dasharray="2 4" stroke-width="1" />
    <circle class="ring" cx="348" cy="84" r="34" fill="none" stroke-width="2.2" />
    <text x="348" y="85" text-anchor="middle" class="ring-num">{upstream_merged}</text>
    <text x="348" y="98" text-anchor="middle" class="ring-sub">MERGED PRS</text>
  </g>

  <line class="rule" x1="0" y1="140" x2="420" y2="140" />
  <text x="2" y="162" class="eyebrow">02 / LANGUAGES</text>
  <text x="418" y="162" text-anchor="end" class="meta">PUBLIC REPOS</text>
  <g clip-path="url(#compact-lang-bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
  <line class="rule" x1="0" y1="271.5" x2="420" y2="271.5" />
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
        (OUT_DIR / f"activity-{theme}.svg").write_text(
            render_activity_svg(user, langs, upstream_merged, theme), encoding="utf-8"
        )
    (OUT_DIR / "hero-compact.svg").write_text(render_compact_hero(upstream_merged), encoding="utf-8")
    (OUT_DIR / "activity-compact.svg").write_text(
        render_compact_activity(user, langs, upstream_merged), encoding="utf-8"
    )
    print(f"Generated 6 transparent SVGs in {OUT_DIR} (upstream_merged={upstream_merged})")


if __name__ == "__main__":
    main()
