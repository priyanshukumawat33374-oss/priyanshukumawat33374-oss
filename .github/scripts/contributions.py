"""Refresh the profile's contribution chart using GitHub's contribution calendar."""

import json
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen


LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
COLORS = ("#193639", "#24605b", "#348c7d", "#49bba4", "#82efcb")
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
    week_count = (end - sunday).days // 7 + 1
    step = min(20, 876 / week_count)
    total = sum(count for count, _ in days.values())
    active = sum(count > 0 for count, _ in days.values())
    start_label = start.strftime("%d %b %Y")
    end_label = end.strftime("%d %b %Y")
    contributions = "contribution" if total == 1 else "contributions"
    active_days = "active day" if active == 1 else "active days"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="245" viewBox="0 0 1000 245" role="img" aria-labelledby="title desc">',
        f'<title id="title">GitHub contribution activity for {escape(login)}</title>',
        f'<desc id="desc">{total} {contributions} on {active} {active_days}, {start_label} to {end_label}. Brighter squares indicate more activity.</desc>',
        '<style>',
        'text {font-family:ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace}',
        '.minor {font-size:13px;fill:#a3c3bb} .jet {animation:fly 16s ease-in-out infinite}',
        '@keyframes fly {0%,5%{transform:translateX(0)} 89%,100%{transform:translateX(808px)}}',
        '@media(prefers-reduced-motion:reduce){.jet{animation:none}}',
        '</style>',
        '<rect x="1" y="1" width="998" height="243" rx="13" fill="#07191b" stroke="#275155"/>',
        '<text x="31" y="37" fill="#ecf8eb" font-size="23" font-weight="bold">Contribution flight</text>',
        f'<text x="967" y="36" text-anchor="end" class="minor">{total} {contributions} · {active} {active_days}</text>',
        '<path d="M88 67H966" fill="none" stroke="#2f5757" stroke-dasharray="2 7"/>',
        '<g transform="translate(101 67)"><g class="jet">',
        '<path fill="none" stroke="#ffc576" stroke-width="2" d="M-17 -2h7m-12 4h12"/>',
        '<path fill="#72eacd" d="M-9 -3l-5 -6h4l7 5 8 -1 -11 -11h5L14 -5l9 1 6 4 -6 3 -9 1L-1 15h-5L5 4l-8 -1 -7 5h-4l5 -7z"/>',
        '<path fill="#07191b" d="M13 -2h6l3 2h-9z"/>',
        '</g></g>',
    ]
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        svg.append(f'<text x="30" y="{121 + 13 * row}" class="minor">{label}</text>')

    previous_month_x = -100
    for day, (count, level) in days.items():
        since_sunday = (day - sunday).days
        x = 88 + (since_sunday // 7) * step
        y = 112 + (since_sunday % 7) * 13
        if (day == start or day.day == 1) and x >= previous_month_x + 47 and x < 935:
            svg.append(f'<text x="{x:.1f}" y="99" class="minor">{day:%b}</text>')
            previous_month_x = x
        noun = "contribution" if count == 1 else "contributions"
        svg.append(f'<rect x="{x:.1f}" y="{y}" width="12" height="10" rx="2" fill="{COLORS[level]}"><title>{day}: {count} {noun}</title></rect>')

    svg.append(f'<text x="30" y="227" class="minor">{start_label} — {end_label}</text>')
    svg.append('<text x="771" y="227" class="minor">Less</text>')
    for index, color in enumerate(COLORS):
        svg.append(f'<rect x="{812 + 17 * index}" y="217" width="12" height="10" rx="2" fill="{color}"/>')
    svg.append('<text x="905" y="227" class="minor">More</text>')
    return "\n".join([*svg, "</svg>", ""])


def main():
    login = os.environ["GITHUB_REPOSITORY_OWNER"]
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=364)
    weeks = fetch_weeks(login, os.environ["GITHUB_TOKEN"], start, end)
    content = chart(login, calendar_days(weeks, start, end))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(OUTPUT)


if __name__ == "__main__":
    main()
