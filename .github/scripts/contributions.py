"""Refresh the profile's contribution chart using GitHub's contribution calendar."""

import json
import os
import re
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
    # Keep the first flyby close to the most active dates, even on a sparse calendar.
    targets = sorted((day for day in days if days[day][0]), key=lambda day: (-days[day][0], day))[:12]
    def column_center(day):
        return 94 + ((day - sunday).days // 7) * step

    period = 8
    flight_width = 930
    phase = max(0, min((column_center(day) for day in targets), default=150) - 150) / flight_width * period
    shots = []
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="245" viewBox="0 0 1000 245" role="img" aria-labelledby="title desc">',
        f'<title id="title">GitHub contribution activity for {escape(login)}</title>',
        f'<desc id="desc">{total} {contributions} on {active} {active_days}, {start_label} to {end_label}. Brighter squares indicate more activity.</desc>',
        '<style>',
        'text {font-family:ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace}',
        '.minor{font-size:13px;fill:#accdc5}.flight{animation:fly 8s linear infinite}',
        '@keyframes fly{from{transform:translateX(0)}to{transform:translateX(930px)}}',
        '.bolt{animation:fire 8s linear infinite;opacity:0}.impact{animation:hit 8s ease-out infinite;opacity:0}',
        '@keyframes fire{0%{opacity:0;stroke-dashoffset:1}0.1%{opacity:1}2.6%{opacity:1;stroke-dashoffset:0}3.2%,100%{opacity:0;stroke-dashoffset:0}}',
        '@keyframes hit{0%,2%{opacity:0;transform:scale(.28)}2.7%{opacity:1}8%,100%{opacity:0;transform:scale(1.6)}}',
        '.impact{transform-box:fill-box;transform-origin:center}.glide{animation:glow .42s ease-in-out infinite alternate}',
        '@keyframes glow{from{opacity:.45}to{opacity:1}}',
        '@media(prefers-reduced-motion:reduce){.flight,.glide,.bolt,.impact{animation:none!important}.bolt,.impact{display:none}}',
        '</style>',
        '<defs><linearGradient id="rim"><stop stop-color="#1e7167"/><stop offset=".45" stop-color="#174d49"/><stop offset="1" stop-color="#0b3536"/></linearGradient><clipPath id="grid"><rect x="48" y="101" width="928" height="105" rx="4"/></clipPath></defs>',
        '<rect width="1000" height="245" rx="13" fill="url(#rim)"/><rect x="8" y="8" width="984" height="229" rx="9" fill="#0a2326" stroke="#459388"/>',
        '<text x="31" y="43" fill="#ecf8eb" font-size="25" font-weight="bold">Contribution Activity</text>',
        f'<text x="31" y="69" class="minor">{total} {contributions} · {active} {active_days}</text>',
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

        if day in targets:
            cx, cy = column_center(day), y + 5
            # The jet nose reaches the start of this tracer at the same instant it fires.
            launch_x = cx - 34
            instant = (launch_x - 48 - 19) / flight_width * period
            delay = -((phase - instant) % period)
            timing = f'style="animation-delay:{delay:.4f}s"'
            shots.extend([
                f'<path class="bolt" {timing} d="M{launch_x:.1f} 151L{cx:.1f} {cy}" pathLength="1" stroke-dasharray="0.32 1" stroke-linecap="round" stroke="#ffe09c" stroke-width="2.8"/>',
                f'<g transform="translate({cx:.1f} {cy})"><g class="impact" {timing}><circle r="8" stroke="#96ffdb" fill="none" stroke-width="1.6"/><path d="M-11 0h5m12 0h5M0 -11v5m0 12v5" fill="none" stroke="#fff3b2"/></g></g>',
            ])

    svg.extend([
        '<g clip-path="url(#grid)">', *shots,
        f'<g transform="translate(48 151)"><g class="flight" style="animation-delay:-{phase:.4f}s">',
        '<path class="glide" d="M-8 -3l-22 3 22 3z" fill="#ffa84f"/><path d="M-7 -1.5l-12 1.5 12 1.5z" fill="#fff4c6"/>',
        '<path d="M-11 -4l-6 -7h4l8 5 6 1 -8 -13h4L11 -5l8 2 7 3 -7 3 -8 1L-3 17h-4L1 4l-6 1 -8 5h-4l6 -8z" fill="#a5ffdf" stroke="#193d42" stroke-width="1.2"/>',
        '<path d="M4 -2h10l4 2 -4 1H4z" fill="#21777d"/></g></g></g>',
    ])
    svg.append(f'<text x="30" y="227" class="minor">{start_label} — {end_label}</text>')
    svg.append('<text x="771" y="227" class="minor">Less</text>')
    for index, color in enumerate(COLORS):
        svg.append(f'<rect x="{812 + 17 * index}" y="217" width="12" height="10" rx="2" fill="{color}"/>')
    svg.append('<text x="905" y="227" class="minor">More</text>')
    return "\n".join([*svg, "</svg>", ""])


def refresh_profile_scan(login, days):
    # Only public REST endpoints are used for the profile counters.
    def public_json(route):
        request = Request(f"https://api.github.com/users/{login}{route}",
                          headers={"User-Agent": "github-profile-scan",
                                   "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"})
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    account = public_json("")
    total_stars = 0
    page = 1
    while True:
        repos = public_json(f"/repos?type=owner&per_page=100&page={page}&sort=full_name")
        total_stars += sum(repo["stargazers_count"] for repo in repos if not repo["private"])
        if len(repos) < 100:
            break
        page += 1
    stats = {
        "repos": account["public_repos"],
        "followers": account["followers"],
        "stars": total_stars,
        "contributions": sum(count for count, _ in days.values()),
        "days": sum(count > 0 for count, _ in days.values()),
    }
    path = OUTPUT.with_name("profile-scan.svg")
    svg = path.read_text(encoding="utf-8")
    for name, value in stats.items():
        pattern = rf'(<text id="stat-{name}"[^>]*>)[0-9,]+(</text>)'
        svg, matches = re.subn(pattern, lambda m: f"{m[1]}{value:,}{m[2]}", svg)
        if matches != 1:
            raise ValueError(f"Missing or duplicate scan field: {name}")
    temp = path.with_suffix(".tmp")
    temp.write_text(svg, encoding="utf-8")
    temp.replace(path)


def main():
    login = os.environ["GITHUB_REPOSITORY_OWNER"]
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=364)
    weeks = fetch_weeks(login, os.environ["GITHUB_TOKEN"], start, end)
    days = calendar_days(weeks, start, end)
    content = chart(login, days)
    refresh_profile_scan(login, days)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(OUTPUT)


if __name__ == "__main__":
    main()
