"""Refresh the profile's contribution chart using GitHub's contribution calendar."""

import json
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

from profile_stats import api, refresh


LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
COLORS = ("#141e32", "#223c86", "#783ced", "#26cce5", "#10b981")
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


def sprite(rows, palette):
    """Combine pixel runs by color so the SVG stays small."""
    paths = {}
    for y, row in enumerate(rows):
        for x, pixel in enumerate(row):
            if pixel != ".":
                paths.setdefault(pixel, []).append(f"M{x} {y}h1v1h-1z")
    return "".join(f'<path fill="{palette[key]}" d="{"".join(path)}"/>' for key, path in paths.items())


def arcade():
    palette = dict(w="#fff9e9", s="#bfbcd3", b="#242043", p="#ec4584",
                   c="#58e5ef", v="#7651ce", r="#c43553", o="#ff7820", y="#ffe365")
    pilot = sprite([
        ".....pp.....", ".....ss.....", "..swwwwws...", ".swwwwwwws..",
        ".wwbbbbbbws.", ".wwbcb bcbws.".replace(" ", "b"), ".swbbbbbbws.", "..sswwwwss..",
        "....vvvv....", ".ppsvvvvspp.", ".ppbbbbbbpp.", "....byyb....",
        "...ss..ss...", "..ppp..ppp..", ".pppp..pppp.",
    ], palette)
    drone = sprite([
        "..r......r..", "..rr....rr..", ".rrrroorrrr.", ".rbbbbbbbbr.",
        "rrbyybbyybrr", "rrbbbbbbbbrr", ".rroooooorr.", "..rroyyorr..",
        "...rrrrrr...", ".rr..oo..rr.", ".o...yy...o.", ".....oo.....",
    ], palette)
    bomb = sprite([
        ".........y.", ".......oyoy", "......s..y.", "....bbb....", "..vvbbbb...",
        ".vsbbbbbb..", ".vsbbbbbbv.", ".vbbbbbbbv.", "..vbbbbvv..", "...vvvv....",
    ], palette)
    flame = sprite([
        "....r....", "...ror...", ".r.oor.r.", "..royor..", ".rooyoor.", "..oywyo..",
        ".roywyor.", "rooywyor.", ".roywyor.", "..oywyo..", "rooywyoor",
        ".roywyor.", "..oywyo..", ".roywyor.", ".ooywyoo.", "rooywyoor",
    ], palette)
    arms = "".join(f'<use xlink:href="#arm" transform="rotate({angle})"/>' for angle in range(0,360,90))
    return f"""
<defs>
  <g id="arm" transform="translate(-4.5 -16)">{flame}</g>
  <g id="burst">{arms}<rect x="-2" y="-2" width="4" height="4" fill="#fff9cf"/></g>
  <g id="pilot" transform="translate(-6 -8)">{pilot}</g>
  <g id="drone" transform="translate(-6 -6)">{drone}</g>
  <g id="bomb" transform="translate(-5 -5)">{bomb}</g>
</defs>
<style>
.runner{{animation:run 14s linear infinite}}
.enemy{{animation:patrol 14s linear infinite}}
.walk{{animation:bob .25s steps(2) infinite alternate}}
@keyframes bob{{to{{transform:translateY(-2px)}}}}
@keyframes run{{
  0%,9%{{transform:translate(1278px,179px)}} 17%{{transform:translate(1278px,210px)}}
  33%{{transform:translate(1402px,210px)}} 40%{{transform:translate(1402px,148px)}}
  47%,56%{{transform:translate(1464px,148px)}} 64%{{transform:translate(1464px,86px)}}
  83%{{transform:translate(1247px,86px)}} 90%{{transform:translate(1247px,117px)}}
  94%{{transform:translate(1216px,117px)}} 96%{{transform:translate(1216px,179px)}}
  100%{{transform:translate(1278px,179px)}}
}}
@keyframes patrol{{
  0%{{transform:translate(1247px,55px)}} 21%{{transform:translate(1464px,55px)}}
  37%{{transform:translate(1464px,179px)}} 51%{{transform:translate(1557px,179px)}}
  60%{{transform:translate(1557px,241px)}} 81%{{transform:translate(1340px,241px)}}
  89%{{transform:translate(1340px,55px)}} 100%{{transform:translate(1247px,55px)}}
}}
.fuse{{animation:fuse 14s linear infinite}}
@keyframes fuse{{0%,92%{{opacity:0}}93%,98%{{opacity:1}}99%,100%{{opacity:0}}}}
.blast{{animation:explode 14s ease-out infinite}}
@keyframes explode{{0%{{transform:scale(.6);opacity:1}}2%,5%{{transform:scale(1.12);opacity:1}}7%,97%{{opacity:0;transform:scale(.2)}}98%{{opacity:1;transform:scale(.2)}}}}
.later .blast,.later .fuse{{animation-delay:-7.7s}}
@media(prefers-reduced-motion:reduce){{.scene{{display:none}}}}
</style>
<g class="scene" shape-rendering="crispEdges">
  <g class="enemy"><g class="walk"><use xlink:href="#drone" transform="scale(2)"/></g></g>
  <g transform="translate(1216 117) scale(2)"><g class="fuse"><use xlink:href="#bomb"/></g><g class="blast"><use xlink:href="#burst"/></g></g>
  <g transform="translate(1216 148) scale(2)"><g class="blast"><use xlink:href="#burst"/></g></g>
  <g class="later" transform="translate(1402 148) scale(2)"><g class="fuse"><use xlink:href="#bomb"/></g><g class="blast"><use xlink:href="#burst"/></g></g>
  <g class="runner"><g class="walk"><use xlink:href="#pilot" transform="scale(2)"/></g></g>
</g>"""


def chart(login, days):
    end = max(days)
    start = end - timedelta(days=364 + (end.weekday() + 1) % 7)
    total = sum(count for day, (count, _) in days.items() if day >= start)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1692" height="286" viewBox="0 0 1692 286" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(login)} · {total} contributions</title>',
        f'<desc id="desc">Public activity from {start} to {end}. A pixel pilot dodges blasts across the calendar.</desc>',
        '<rect x="1" y="1" width="1690" height="284" rx="23" fill="#0a101f" stroke="#163e4f" stroke-width="2"/>',
    ]
    for index in range(53 * 7):
        day = start + timedelta(days=index)
        column, row = divmod(index, 7)
        x, y = 24 + column * 31, 41 + row * 31
        if row == 0 and (index == 0 or day.day <= 7):
            svg.append(f'<text x="{x+2}" y="34" font-family="Georgia,serif" font-size="14" fill="#a9b9d0">{day:%b}</text>')
        count, level = days.get(day, (0, 0))
        caption = f"{day}: {count} contributions" if day <= end else str(day)
        svg.append(f'<rect x="{x}" y="{y}" width="28" height="28" rx="4" fill="{COLORS[level]}"><title>{caption}</title></rect>')
    svg.extend([arcade(), "</svg>", ""])
    return "\n".join(svg)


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
    content = chart(login, history)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(OUTPUT)


if __name__ == "__main__":
    main()
