"""Refresh the public archive from a complete GitHub search, before building cards."""

import argparse
import html
import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
LOGIN = "passionworkeer"
MIN_STARS = 100
QUERY = """query($after: String) {
  search(query:"is:pr is:merged is:public author:passionworkeer -user:passionworkeer", type:ISSUE, first:100, after:$after) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on PullRequest {
        author { login }
        number title url mergedAt
        repository { nameWithOwner stargazerCount isPrivate isFork }
      }
    }
  }
}"""


def fetch_pages():
    cursor = None
    cursors = set()
    while True:
        args = ["gh", "api", "graphql", "-f", "query=" + QUERY]
        if cursor:
            args.extend(["-f", "after=" + cursor])
        result = json.loads(subprocess.check_output(args, text=True, timeout=30))
        if result.get("errors"):
            raise ValueError("GitHub GraphQL search failed")
        page = result["data"]["search"]
        yield page
        if not page["pageInfo"]["hasNextPage"]:
            return
        cursor = page["pageInfo"]["endCursor"]
        if not cursor or cursor in cursors or len(cursors) >= 9:
            raise ValueError("Invalid or capped pagination")
        cursors.add(cursor)


def select_merged(pages):
    total = None
    more = True
    seen = set()
    repos = {}
    for page in pages:
        count = page["issueCount"]
        if type(count) is not int or not 0 < count <= 1000:
            raise ValueError("Unusable or capped search")
        if not more or (total is not None and total != count):
            raise ValueError("Search changed while paging")
        total = count
        more = page["pageInfo"]["hasNextPage"]
        if type(more) is not bool or not page["nodes"]:
            raise ValueError("Invalid search page")
        for pr in page["nodes"]:
            source = pr["repository"]
            repo, stars, fork = source["nameWithOwner"], source["stargazerCount"], source["isFork"]
            number = pr["number"]
            if (not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo)
                    or repo.split("/")[0].lower() == LOGIN or source["isPrivate"] is not False
                    or type(fork) is not bool or type(stars) is not int or not 0 <= stars < 2**53
                    or pr["author"]["login"] != LOGIN or not pr["title"].strip()
                    or type(number) is not int or not 0 < number < 2**53
                    or pr["url"] != f"https://github.com/{repo}/pull/{number}"):
                raise ValueError("Unexpected repository or pull request")
            if pr["url"] in seen:
                raise ValueError("Duplicate PR in search")
            seen.add(pr["url"])
            merged = datetime.fromisoformat(pr["mergedAt"]).date().isoformat()
            entry = repos.setdefault(repo, (stars, fork, []))
            if entry[:2] != (stars, fork):
                raise ValueError("Repository changed while paging")
            entry[2].append(dict(number=number, merged=merged, title=pr["title"]))
    if more or len(seen) != total:
        raise ValueError("Incomplete results")
    rows = []
    for repo, (stars, fork, pulls) in repos.items():
        if not fork and stars >= MIN_STARS:
            pulls.sort(key=lambda pr: (pr["merged"], pr["number"]), reverse=True)
            rows.append(dict(repo=repo, stars=stars, pulls=pulls))
    if not rows:
        raise ValueError("No eligible repositories")
    return sorted(rows, key=lambda row: (-len(row["pulls"]), -row["stars"], row["repo"]))


def block(source, content):
    start, end = "<!-- merged:start -->", "<!-- merged:end -->"
    if source.count(start) != 1 or source.count(end) != 1 or source.index(start) > source.index(end):
        raise ValueError("Missing or duplicate archive markers")
    return source.split(start)[0] + start + content + end + source.split(end)[1]


def public_copies(rows, checked, readme, index):
    count = sum(len(row["pulls"]) for row in rows)
    profile = block(readme, f"[**{count} merged upstream PRs**](https://wangjianjun.xyz/en/open-source)"
                    f" across {len(rows)} repositories with {MIN_STARS}+ stars")
    lines = [f'  <p class="summary">{count} merged PRs across {len(rows)} repositories · '
             f'<time datetime="{checked}">{checked}</time></p>']
    links = set()
    for row in rows:
        repo, pulls = row["repo"], row["pulls"]
        lines.extend(['  <details class="repo">',
                      f'    <summary><strong>{repo}</strong><span>{row["stars"]:,} stars</span>'
                      f'<b>{len(pulls)} merged</b></summary>', "    <ul>"])
        for pr in pulls:
            number, merged = pr["number"], pr["merged"]
            url = f"https://github.com/{repo}/pull/{number}"
            links.add(url)
            title = html.escape(pr["title"], quote=False).replace('"', "&quot;")
            lines.append(f'    <li><a href="{url}"><b>#{number}</b> {title}</a>'
                         f'<time datetime="{merged}">{merged}</time></li>')
        lines.extend(["    </ul>", "  </details>"])
    archive = block(index, "\n" + "\n".join(lines) + "\n")
    for link in re.findall(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+", profile + "\n" + archive, re.ASCII):
        if link not in links:
            raise ValueError("Review ineligible featured PR: " + link)
    return profile, archive


def refresh(root, rows, today, check=False):
    readme, index, snapshot = (root / name for name in ("README.md", "index.html", "merged-prs.json"))
    texts = (readme.read_text(encoding="utf-8"), index.read_text(encoding="utf-8"))
    previous = json.loads(snapshot.read_bytes()) if snapshot.exists() else {}
    checked = today
    if previous.get("minStars") == MIN_STARS and previous.get("repositories") == rows:
        old = date.fromisoformat(previous["checkedAt"]).isoformat()
        if public_copies(rows, old, *texts) == texts:
            checked = old
    profile, archive = public_copies(rows, checked, *texts)
    data = dict(checkedAt=checked, minStars=MIN_STARS, repositories=rows)
    outputs = {readme: profile, index: archive, snapshot: json.dumps(data, ensure_ascii=False, indent=2) + "\n"}
    changed = {path: text for path, text in outputs.items()
               if not path.exists() or path.read_bytes() != text.encode()}
    if check and changed:
        raise ValueError("Refresh needed: " + ", ".join(path.name for path in changed))
    # Validate and stage every output before atomically replacing individual files.
    if changed:
        with TemporaryDirectory(dir=root) as directory:
            for path, text in changed.items():
                (Path(directory) / path.name).write_text(text, encoding="utf-8")
            for path in changed:
                (Path(directory) / path.name).replace(path)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = select_merged(fetch_pages())
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    data = refresh(ROOT, rows, today, args.check)
    print(f'{sum(len(r["pulls"]) for r in rows)} merged PRs across {len(rows)} repositories · {data["checkedAt"]}')


if __name__ == "__main__":
    main()
