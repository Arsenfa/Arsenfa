#!/usr/bin/env python3
"""Render the Arsenfa profile cards from GitHub's contribution and language data."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

API = "https://api.github.com"
LOGIN = "Arsenfa"
ASSETS = Path(__file__).resolve().parents[1] / "assets"

THEMES = {
    "dark": ("#0D1117", "#161B22", "#30363D", "#F0F6FC", "#8B949E", "#3B82F6", "#3FB950"),
    "light": ("#FFFFFF", "#F6F8FA", "#D0D7DE", "#1F2328", "#656D76", "#2563EB", "#1A7F37"),
}
LANGUAGE_COLORS = {
    "Kotlin": "#7F52FF",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Java": "#B07219",
    "Python": "#3572A5",
    "Shell": "#89E051",
}
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
  }
}
"""


def github(path, *, token=None, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Arsenfa-profile-telemetry",
    }
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    request = Request(f"{API}{path}", data=body, headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def public_projects():
    # Public REST results keep the project data identical with the user's token
    # and the repository-scoped Actions token.
    page = 1
    while True:
        repos = github(f"/users/{LOGIN}/repos?type=owner&per_page=100&page={page}")
        for repo in repos:
            if not repo["fork"] and not repo["private"] and repo["name"].lower() != LOGIN.lower():
                yield repo["name"]
        if len(repos) < 100:
            return
        page += 1


def render(theme, date, metrics, weeks, language_bytes):
    canvas, surface, border, ink, muted, blue, green = THEMES[theme]
    total_bytes = sum(language_bytes.values())
    top_languages = sorted(language_bytes.items(), key=lambda item: (-item[1], item[0]))[:5]
    languages = [(name, size, LANGUAGE_COLORS.get(name, blue)) for name, size in top_languages]
    other_bytes = total_bytes - sum(size for _, size in top_languages)
    if other_bytes:
        languages.append(("Other", other_bytes, muted))

    cards = [
        f'<rect x="{x}" y=".5" width="431" height="214" rx="15.5" fill="{surface}" stroke="{border}"/>'
        for x in (0.5, 448.5)
    ]
    kpis = []
    for (label, count), (x, y) in zip(metrics.items(), ((24, 60), (230, 60), (24, 114), (230, 114))):
        kpis.append(
            f'<text x="{x}" y="{y}" class="label">{label}</text>'
            f'<text x="{x}" y="{y + 26}" class="value">{count:,}</text>'
        )

    bar_height = max(weeks, default=1) or 1
    bars = []
    for offset, count in enumerate(weeks, start=12 - len(weeks)):
        height = max(2, round(24 * count / bar_height))
        color = border if not count else green if offset == 11 else blue
        bars.append(
            f'<rect x="{144 + offset * 19}" y="{192 - height}" width="13" height="{height}"'
            f' rx="2" fill="{color}"><title>{count:,} contributions</title></rect>'
        )

    segments = []
    legend = []
    start = 472.0
    for index, (name, size, color) in enumerate(languages):
        share = size / total_bytes
        width = 384 * share
        segments.append(f'<rect x="{start:.3f}" y="56" width="{width:.3f}" height="12" fill="{color}"/>')
        start += width
        x = 472 + 198 * (index % 2)
        y = 101 + 28 * (index // 2)
        legend.append(
            f'<circle cx="{x + 4}" cy="{y - 4}" r="4" fill="{color}" stroke="{border}"/>'
            f'<text x="{x + 15}" y="{y}" class="legend">{escape(name)}</text>'
            f'<text x="{x + 172}" y="{y}" class="small" text-anchor="end">{share:.1%}</text>'
        )

    summary = "; ".join(f"{label}: {count:,}" for label, count in metrics.items())
    if languages:
        footprint = ", ".join(f"{name} {size / total_bytes:.1%}" for name, size, _ in languages)
    else:
        footprint = "No language bytes reported"
        legend.append('<text x="472" y="101" class="label">No language bytes reported</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 215" role="img" aria-labelledby="title desc">
  <title id="title">Engineering telemetry and language footprint for Arsenfa</title>
  <desc id="desc">{escape(summary)}. Weekly contributions, oldest to newest: {', '.join(map(str, weeks))}.
    Language footprint by byte share: {escape(footprint)}. Synced {date} UTC.</desc>
  <defs>
    <clipPath id="language-bar"><rect x="472" y="56" width="384" height="12" rx="6"/></clipPath>
    <style>
      text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {ink}; }}
      .heading, .small, .value {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
      .heading {{ font-size: 13px; font-weight: 700; letter-spacing: .9px; }}
      .small {{ font-size: 11px; fill: {muted}; }}
      .label {{ font-size: 12px; fill: {muted}; }}
      .value {{ font-size: 23px; font-weight: 700; font-variant-numeric: tabular-nums; }}
      .legend {{ font-size: 13px; font-weight: 600; }}
    </style>
  </defs>
  <rect width="880" height="215" rx="16" fill="{canvas}"/>
  {' '.join(cards)}
  <text x="24" y="33" class="heading">ENGINEERING TELEMETRY</text>
  <text x="408" y="33" text-anchor="end" class="small">Synced {date} UTC</text>
  {' '.join(kpis)}
  <path d="M24 154h384" stroke="{border}"/>
  <text x="24" y="190" class="small">LAST 12 WEEKS</text>
  {' '.join(bars)}
  <text x="472" y="33" class="heading">LANGUAGE FOOTPRINT</text>
  <text x="856" y="33" text-anchor="end" class="small">Original Repos</text>
  <rect x="472" y="56" width="384" height="12" rx="6" fill="{border}"/>
  <g clip-path="url(#language-bar)">{' '.join(segments)}</g>
  {' '.join(legend)}
  <text x="472" y="190" class="small">Share of bytes in public projects</text>
</svg>
"""


def main():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN or GH_TOKEN to query GitHub GraphQL.")

    now = datetime.now(timezone.utc).replace(microsecond=0)
    variables = {
        "login": LOGIN,
        "from": (now - timedelta(days=365)).isoformat(),
        "to": now.isoformat(),
    }
    result = github("/graphql", token=token, payload={"query": QUERY, "variables": variables})
    if result.get("errors"):
        raise SystemExit(f"GitHub GraphQL errors: {result['errors']}")
    contributions = result["data"]["user"]["contributionsCollection"]
    calendar = contributions["contributionCalendar"]
    weeks = [
        sum(day["contributionCount"] for day in week["contributionDays"])
        for week in calendar["weeks"][-12:]
    ]
    projects = list(public_projects())
    language_bytes = Counter()
    for repo in projects:
        language_bytes.update(github(f"/repos/{LOGIN}/{quote(repo, safe='')}/languages"))

    metrics = {
        "Contributions (12m)": calendar["totalContributions"],
        "Commits (12m)": contributions["totalCommitContributions"],
        "Public Projects": len(projects),
        "Pull Requests (12m)": contributions["totalPullRequestContributions"],
    }
    cards = {theme: render(theme, now.date(), metrics, weeks, language_bytes) for theme in THEMES}
    for svg in cards.values():
        ElementTree.fromstring(svg)
    ASSETS.mkdir(exist_ok=True)
    for theme, svg in cards.items():
        (ASSETS / f"telemetry-{theme}.svg").write_text(svg, encoding="utf-8")

    print(f"Rendered both themes for {LOGIN}: {metrics}; {len(language_bytes)} languages.")


if __name__ == "__main__":
    main()
