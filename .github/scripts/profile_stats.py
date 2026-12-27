"""Render public-repository stats and lifetime contribution streaks."""

from collections import Counter
from datetime import timedelta
from html import escape
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ASSETS = Path(__file__).resolve().parents[2] / "assets"


def api(route, params=None):
    url = "https://api.github.com" + route
    if params:
        url += "?" + urlencode(params)
    headers = {"User-Agent": "profile-stats-cards", "Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def pages(route, **params):
    page = 1
    while True:
        items = api(route, dict(params, per_page=100, page=page))
        yield from items
        if len(items) < 100:
            return
        page += 1


def public_stats(login, end):
    repos = list(pages(f"/users/{login}/repos", type="owner"))
    languages = Counter()
    contributed = set()
    cutoff = (end - timedelta(days=364)).isoformat()
    commits = 0
    for repo in repos:
        if repo["fork"] or repo["private"]:
            continue
        route = "/repos/" + repo["full_name"]
        languages.update(api(route + "/languages"))
        try:
            for item in pages(route + "/commits", author=login):
                commits += 1
                if item["commit"]["author"]["date"][:10] >= cutoff:
                    contributed.add(repo["url"])
        except HTTPError as error:
            if error.code != 409:
                raise

    def opened(kind):
        query = f"is:public author:{login} is:{kind}"
        page = 1
        while True:
            result = api("/search/issues", dict(q=query, per_page=100, page=page))
            if result["incomplete_results"]:
                raise ValueError("Incomplete GitHub search")
            for item in result["items"]:
                if item["created_at"][:10] >= cutoff:
                    contributed.add(item["repository_url"])
            if len(result["items"]) < 100 or page == 10:
                return result["total_count"]
            page += 1

    stars = sum(repo["stargazers_count"] for repo in repos if not repo["private"])
    return [stars, commits, opened("pr"), opened("issue"), len(contributed)], languages


def card(width, height, title, parts):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">',
        f'<title id="title">{escape(title)}</title>',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;fill:#a3b1c6;font-size:14px}'
        '.heading{font-weight:700;font-size:21px;fill:#22d3ee}.stat{font-weight:600;font-size:15px}'
        '.number{font-weight:700;font-size:29px;fill:#f8fafc}.current{font-weight:700;fill:#22d3ee}'
        '.date{font-size:13px;fill:#8596ae}</style>',
        f'<rect width="{width}" height="{height}" rx="14" fill="#0a101f"/>',
        *parts, '</svg>', ''
    ])


def label(x, y, value, style="", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(str(value))}</text>'


def stats_card(values):
    title = "Priyanshu Kumawat’s GitHub Stats"
    parts = [label(26, 37, title, "heading")]
    rows = [
        ("Total Stars Earned", "M0 -8 2 -3 8 -2 4 2 5 8 0 5 -5 8 -4 2 -8 -2 -2 -3Z"),
        ("Total Commits", "M-7 -2A8 8 0 1 1-7 3 M-8 -7v6h5 M0 -4v4l3 2"),
        ("Total PRs", "M-5 -3V4 M-5 -7a2 2 0 1 0 .01 0 M-5 4a2 2 0 1 0 .01 0 M5 4a2 2 0 1 0 .01 0 M5 4v-6q0-3-4-3l2-2 M1 -5l2 2"),
        ("Total Issues", "M0 -8a8 8 0 1 0 .01 0 M0 -4v5 M0 4v.2"),
        ("Contributed to (last year)", "M-6 6V-6q0-1 2-1H6V7H-5a2 2 0 0 1 0-4H6 M-2 6v3"),
    ]
    for index, ((name, path), value) in enumerate(zip(rows, values)):
        y = 71 + 28 * index
        parts.extend([
            f'<path transform="translate(35 {y-5})" d="{path}" stroke="#a78bfa" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>',
            label(54, y, name + ":", "stat"), label(299, y, f"{value:,}", "stat")
        ])
    return card(520, 211, title, parts)


def language_card(languages):
    colors = {"HTML": "#e47b51", "JavaScript": "#f1e05a", "Python": "#3776ab", "CSS": "#8b6adf"}
    totals = Counter(languages)
    for name in colors:
        totals.setdefault(name, 0)
    total = sum(totals.values())
    ranked = totals.most_common()
    if len(ranked) > 8:
        ranked = ranked[:7] + [("Other", sum(size for _, size in ranked[7:]))]
    parts = [label(26, 37, "Most Used Languages", "heading"),
             '<clipPath id="bar"><rect x="26" y="60" width="468" height="9" rx="5"/></clipPath>']
    x = 26
    for i, (name, size) in enumerate(ranked):
        share = size / total if total else 0
        color = colors.get(name, ("#14b8a6", "#d09cf6", "#5885c8", "#bb974b")[i % 4])
        if share:
            width = 468 * share
            parts.append(f'<rect clip-path="url(#bar)" x="{x:.3f}" y="60" width="{width:.3f}" height="9" fill="{color}"/>')
            x += width
        left = 32 + 235 * (i % 2)
        y = 99 + 24 * (i // 2)
        parts.extend([f'<circle cx="{left}" cy="{y-5}" r="5" fill="{color}"/>',
                      label(left+13, y, f"{name} {share:.2%}")])
    parts.append(label(26, 195, "By code size in public, non-fork repositories", "date"))
    return card(520, 211, "Most Used Languages", parts)


def streak_card(days):
    runs = []
    for day in sorted(days):
        if not days[day][0]:
            continue
        if runs and day - runs[-1][1] == timedelta(days=1):
            runs[-1] = (runs[-1][0], day)
        else:
            runs.append((day, day))
    current = runs[-1] if runs and (max(days) - runs[-1][1]).days <= 1 else None
    longest = max(runs, key=lambda run: run[1] - run[0], default=None)

    def streak(run):
        if not run:
            return 0, "—"
        first, last = run
        dates = f"{first:%b %d}"
        if first != last:
            dates += f" – {last:%b %d}"
        return (last-first).days + 1, dates

    total = sum(count for count, _ in days.values())
    parts = [
        '<path d="M393 28v140 M787 28v140" stroke="#22d3ee" stroke-width="1.5"/>',
        '<circle cx="590" cy="75" r="41" stroke="#a78bfa" stroke-width="5" fill="none"/>',
        '<circle cx="590" cy="33" r="16" fill="#0a101f"/>',
        '<path fill="#10b981" d="M590 18c4 8-5 11 0 16 4-2 5-6 4-10 13 11 6 22-4 22-10 0-15-11-7-19-1 6 2 7 2 7-1-7 6-9 5-16"/>',
    ]
    entries = [(197, "Total Contributions", (total, f"{min(days):%b %d, %Y} – Present")),
               (590, "Current Streak", streak(current)), (983, "Longest Streak", streak(longest))]
    for x, name, (value, dates) in entries:
        middle = x == 590
        parts.extend([label(x, 85, f"{value:,}", "number", "middle"),
                      label(x, 145 if middle else 122, name, "current" if middle else "", "middle"),
                      label(x, 170 if middle else 149, dates, "date", "middle")])
    return card(1180, 196, "GitHub contribution streaks", parts)


def refresh(login, days):
    values, languages = public_stats(login, max(days))
    images = {"stats": stats_card(values), "languages": language_card(languages), "streaks": streak_card(days)}
    for name, svg in images.items():
        (ASSETS / (name + ".svg")).write_text(svg, encoding="utf-8")
