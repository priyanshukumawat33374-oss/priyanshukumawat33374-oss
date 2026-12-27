"""Refresh the profile's contribution chart using GitHub's contribution calendar."""

import json
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

from profile_stats import api, refresh


LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
COLORS = ("#292938", "#57536c", "#777295", "#9a98b9", "#d5b78f")
OUTPUT = Path(__file__).resolve().parents[2] / "assets" / "contributions.svg"
QUERY = """
query Calendar($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""


def fetch_weeks(login, token, start, end):
    variables = {"login": login, "from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"}
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "github-profile-contribution-chart"},
    )
    with urlopen(request, timeout=45) as response:
        payload = json.load(response)
    if payload.get("errors") or not payload.get("data", {}).get("user"):
        raise ValueError("GitHub could not return the requested public contribution calendar.")
    return payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


def calendar_days(weeks, start, end):
    days = {}
    for week in weeks:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            if not start <= day <= end:
                continue
            count = item["contributionCount"]
            level = LEVELS.index(item["contributionLevel"])
            if type(count) is not int or count < 0 or day in days or (count == 0) != (level == 0):
                raise ValueError(f"Invalid contribution data for {day}.")
            days[day] = count, level
    if len(days) != (end - start).days + 1:
        raise ValueError("The calendar is incomplete. Keeping the previous chart.")
    return dict(sorted(days.items()))


def chart(login, days):
    start, end = min(days), max(days)
    sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    last_column = (date(end.year, 12, 31) - sunday).days // 7
    step = 874 / max(1, last_column)
    stop = (end - sunday).days // 7
    total = sum(count for count, _ in days.values())
    active = sum(count > 0 for count, _ in days.values())
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="303" viewBox="0 0 1000 303" role="img" aria-labelledby="title desc">',
        f'<title id="title">{end.year} contributions by {escape(login)}</title>',
        f'<desc id="desc">A traveling crane builds the calendar one column at a time. {total} contributions across {active} active days through {end:%B %d}.</desc>',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;fill:#aaa5b9}',
        '.crane{animation:track 16s linear infinite}',
        f'@keyframes track{{0%,5%{{transform:translateX(0)}}65%,84%{{transform:translateX({step * stop:.2f}px)}}98%,100%{{transform:translateX(0)}}}}',
        '.cell{animation-duration:16s;animation-timing-function:linear;animation-iteration-count:infinite}',
        '.grid{animation:clear 16s linear infinite}@keyframes clear{0%,84%{opacity:1}91%,99.9%{opacity:0}100%{opacity:1}}',
        '@media(prefers-reduced-motion:reduce){*{animation:none!important}}',
        '</style><defs><linearGradient id="bg" x2="1" y2=".5"><stop stop-color="#151515"/><stop offset="1" stop-color="#0b0b0b"/></linearGradient>',
        '<clipPath id="field"><rect x="69" y="118" width="884" height="129"/></clipPath></defs>',
        '<rect x="1" y="1" width="998" height="301" rx="20" fill="url(#bg)" stroke="#303030"/>',
        f'<text x="30" y="48" fill="#efeaf1" font-size="30" font-weight="700">{end.year} contributions</text>',
        f'<text x="966" y="46" text-anchor="end" class="mono">{total:,} contributions · {active} active days</text>',
        '<path d="M30 66H969" stroke="#34313f"/>',
    ]
    # Use one shared clock so each column falls as the trolley passes overhead.
    keyframes = []
    for column in range(stop + 1):
        drop = 5 + 60 * column / max(1, stop)
        keyframes.append(
            f'@keyframes col{column}{{0%,{drop:.2f}%{{opacity:0;transform:translateY(var(--lift))}}'
            f'{drop + .2:.2f}%{{opacity:.9}}{drop + 2.2:.2f}%{{opacity:1;transform:translateY(2px)}}'
            f'{drop + 3:.2f}%,100%{{opacity:1;transform:none}}}}'
        )
    svg.append('<style>' + '\n'.join(keyframes) + '</style>')
    for month in range(1, 13):
        first = date(end.year, month, 1)
        x = 70 + ((first - sunday).days // 7) * step
        svg.append(f'<text x="{x:.1f}" y="90" class="mono">{first:%b}</text>')
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        svg.append(f'<text x="26" y="{148 + 15 * row}" class="mono">{label}</text>')
    svg.append('<path d="M76 104H949" stroke="#645a66" stroke-width="3"/>')
    blocks = []
    for day, (count, level) in days.items():
        column, row = divmod((day - sunday).days, 7)
        x, y = 70 + column * step, 137 + row * 15
        rect = f'x="{x:.1f}" y="{y}" width="12" height="12" rx="2.6"'
        svg.append(f'<rect {rect} fill="#171923" stroke="#2b2936" stroke-width=".7"/>')
        style = f'animation-name:col{column};--lift:{118 - y}px'
        blocks.append(f'<rect {rect} class="cell" fill="{COLORS[level]}" style="{style}"><title>{day}: {count} contributions</title></rect>')
    svg.extend(['<g clip-path="url(#field)"><g class="grid">', *blocks, '</g></g>'])
    svg.extend([
        '<g transform="translate(76 104)"><g class="crane"><circle cx="-6" cy="-2" r="3" fill="#a19ab0"/><circle cx="6" cy="-2" r="3" fill="#a19ab0"/>',
        '<rect x="-11" y="0" width="22" height="7" rx="2" fill="#c4a880"/><path d="M0 7v8m-5 5 2-5h6l2 5" stroke="#b1a8bd" stroke-width="1.8" fill="none"/>',
        '<rect x="-3.5" y="18" width="7" height="6" rx="1.5" fill="#a6a2c8"/></g></g>',
        '<path d="M30 252H969" stroke="#34313f"/>',
        f'<text x="30" y="280" class="mono">Jan 1 – {end:%b} {end.day}, {end.year}</text>',
        '<text x="789" y="280" class="mono">Less</text>',
    ])
    for i, color in enumerate(COLORS):
        svg.append(f'<rect x="{832 + 16 * i}" y="269" width="12" height="12" rx="2" fill="{color}"/>')
    svg.append('<text x="920" y="280" class="mono">More</text></svg>')
    return "\n".join(svg) + "\n"


def main():
    login = os.environ["GITHUB_REPOSITORY_OWNER"]
    end = datetime.now(timezone.utc).date()
    start = date(end.year, 1, 1)
    weeks = fetch_weeks(login, os.environ["GITHUB_TOKEN"], start, end)
    days = calendar_days(weeks, start, end)
    created = date.fromisoformat(api(f"/users/{login}")["created_at"][:10])
    history = {day: value for day, value in days.items() if day >= created}
    for year in range(created.year, end.year):
        first = max(created, date(year, 1, 1))
        last = date(year, 12, 31)
        prior = fetch_weeks(login, os.environ["GITHUB_TOKEN"], first, last)
        history.update(calendar_days(prior, first, last))
    refresh(login, history)
    content = chart(login, days)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(OUTPUT)


if __name__ == "__main__":
    main()
