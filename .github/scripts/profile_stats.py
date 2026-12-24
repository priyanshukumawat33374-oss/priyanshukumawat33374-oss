"""Render public-repository stats and year-to-date contribution streaks."""

from collections import Counter
from datetime import timedelta
from html import escape
import json
import math
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ASSETS = Path(__file__).resolve().parents[2] / "assets"
PALETTE = ("#b594ce", "#cb9c74", "#83ac9e", "#b88fa3", "#889ec1", "#b9ad83")
STYLE = """
text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;fill:#eeeaf2}
.title{font-size:23px;font-weight:650}.label{fill:#bcb6c9;font-size:13px}
.note{font:11px ui-monospace,Menlo,Consolas,monospace;fill:#a6a0b2}
.num{font-size:17px;font-weight:650}
.bar{transform-box:fill-box;transform-origin:center bottom;animation:grow 9s ease-in-out infinite}
@keyframes grow{0%,100%{transform:scaleY(.72)}16%,88%{transform:scaleY(1)}}
.coin{transform-box:fill-box;transform-origin:center;animation:flip 8s ease-in-out infinite}
@keyframes flip{0%,75%,100%{transform:scaleX(1)}87%{transform:scaleX(.10)}}
.wheel{transform-origin:119px 153px;animation:settle 10s ease-in-out infinite}
@keyframes settle{0%,100%{transform:translateY(-2px) rotate(-4deg)}20%,85%{transform:none}}
.flame{transform-box:fill-box;transform-origin:center bottom;animation:flicker 1.6s ease-in-out infinite alternate}
@keyframes flicker{to{transform:scale(.91,1.09)}}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}
"""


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


def public_stats(login, start, end):
    repos = list(pages(f"/users/{login}/repos", type="owner"))
    languages = Counter()
    commits = 0
    for repo in repos:
        if repo["fork"] or repo["private"]:
            continue
        route = "/repos/" + repo["full_name"]
        languages.update(api(route + "/languages"))
        try:
            commits += sum(1 for _ in pages(route + "/commits", author=login,
                since=f"{start}T00:00:00Z", until=f"{end}T23:59:59Z"))
        except HTTPError as error:
            if error.code != 409:  # An empty repository has no default-branch history.
                raise
    def opened(kind):
        result = api("/search/issues", {"q": f"is:public author:{login} is:{kind} created:{start}..{end}", "per_page": 1})
        if result["incomplete_results"]:
            raise ValueError("GitHub returned incomplete issue search results")
        return result["total_count"]
    return [sum(r["stargazers_count"] for r in repos), commits, opened("pr"), opened("issue"), len(repos)], languages


def card(width, height, title, description, parts):
    return '\n'.join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
        f'<style>{STYLE}</style>',
        '<defs><linearGradient id="bg" x2="1" y2=".65"><stop stop-color="#1d1c2a"/><stop offset="1" stop-color="#101119"/></linearGradient>',
        '<linearGradient id="metal" x2=".8" y2="1"><stop stop-color="#e2c9a0"/><stop offset=".48" stop-color="#b99972"/><stop offset="1" stop-color="#735e53"/></linearGradient></defs>',
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="18" fill="url(#bg)" stroke="#363444"/>',
        *parts, '</svg>', ''
    ])


def label(x, y, value, style="label", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(str(value))}</text>'


def stats_card(values, active, year):
    parts = [label(24, 38, "GitHub stats", "title"), label(24, 60, f"Public activity · {year}", "note")]
    high = max(1, *values)
    for i, (value, name, color) in enumerate(zip(values, ("Stars", "Commits", "PRs", "Issues", "Repos"), PALETTE)):
        x = 31 + 62*i
        h = 1 if not value else 8 + math.log1p(value)/math.log1p(high)*81
        y = 196-h
        parts.extend([
            f'<g class="bar"><path d="M{x} {y:.1f}l10 -5 23 4 -9 6z" fill="{color}"/>',
            f'<path d="M{x} {y:.1f}l24 5v{h:.1f}l-24 -5z" fill="{color}" opacity=".80"/>',
            f'<path d="M{x+24} {y+5:.1f}l9 -6v{h:.1f}l-9 6z" fill="{color}" opacity=".49"/></g>',
            label(x+14, round(y-11), value, "num", "middle"), label(x+15, 225, name, anchor="middle")])
    # Use a verifiable activity medal in place of an invented GitHub rank.
    parts.extend(['<g class="coin"><ellipse cx="411" cy="148" rx="35" ry="38" fill="#615244"/>',
                  '<ellipse cx="407" cy="146" rx="35" ry="38" fill="url(#metal)"/><ellipse cx="407" cy="146" rx="30" ry="33" fill="none" stroke="#ebd5ae"/>',
                  f'<text x="407" y="155" text-anchor="middle" style="fill:#302820;font-size:26px;font-weight:bold">{active}</text></g>',
                  label(407, 205, "Active days", anchor="middle")])
    return card(490, 249, "GitHub stats", "Stars and repositories are current totals. Commits are authored on default branches of owned public non-forks. Issues and PRs are opened this year. The medal counts active days this year.", parts)


def language_card(languages):
    ranked = sorted(((n,b) for n,b in languages.items() if b>0), key=lambda p:(-p[1],p[0]))
    total = sum(b for _,b in ranked)
    parts = [label(24,38,"Most used languages","title"),label(24,60,"By code size · public non-fork repositories","note")]
    rings = ranked[:5]
    if len(ranked)>5:
        rings.append(("Other",sum(b for _,b in ranked[5:])))
    parts.append('<g transform="translate(0 -12)"><g class="wheel"><g transform="translate(119 153) scale(1 .76)">')
    for depth in (10, 0):
        angle = 0
        for i, (_,size) in enumerate(rings):
            share = size/total
            # pathLength normalizes the arc to percentages, including a single full circle.
            parts.append(f'<circle cy="{depth}" r="61" fill="none" stroke="{PALETTE[i]}" stroke-width="30" opacity="{.45 if depth else 1}" pathLength="100" stroke-dasharray="{100*share:.7f} 100" transform="rotate({angle-90:.5f} 0 {depth})"/>')
            angle += 360*share
    parts.append('</g></g></g>')
    parts.append(label(119,148,len(ranked),"num","middle"))
    if not ranked:
        parts.append(label(221,150,"No language data available"))
    for i,(name,size) in enumerate(rings):
        y=143 - (len(rings)-1)*12 + i*24
        parts.extend([f'<circle cx="223" cy="{y-4}" r="5" fill="{PALETTE[i]}"/>',
                      label(237,y,name),label(465,y,f"{100*size/total:.1f}%","note","end")])
    description = ", ".join(f"{name}: {size} bytes" for name, size in ranked)
    chart_labels = {name for name, _ in rings}
    also_using = [name for name in ("Python", "JavaScript") if name not in chart_labels]
    if also_using:
        parts.extend(['<path d="M24 211H466" stroke="#363444"/>',
                      label(24, 234, "Also using", "note"),
                      label(111, 234, "  ·  ".join(also_using))])
        description += ". Also using " + " and ".join(also_using) + "."
    return card(490, 249, "Most used languages", description, parts)


def streak_card(days):
    start,end=min(days),max(days)
    runs=[]
    for d in sorted(days):
        if days[d][0]:
            if runs and d-runs[-1][1]==timedelta(days=1):
                runs[-1]=(runs[-1][0],d)
            else:
                runs.append((d,d))
    current = runs[-1] if runs and (end-runs[-1][1]).days<=1 else None
    longest = max(runs,key=lambda r:r[1]-r[0],default=None)
    def run_info(run):
        if not run:
            return 0,"—"
        first,last=run
        display=first.strftime("%b %d")
        if last!=first:
            display+=" – "+last.strftime("%b %d")
        return (last-first).days+1,display
    total=sum(c for c,_ in days.values())
    parts=[label(26,38,f"Contribution streaks · {end.year}","title"),'<path d="M332 68v88m335 -88v88" stroke="#3c3848"/>']
    for x,title,(value,dates) in zip((166,500,834),("Total contributions","Current streak","Longest streak"),
        ((total,f"{start:%b %d} – {end:%b %d}"),run_info(current),run_info(longest))):
        parts.extend([label(x,103,value,"title","middle"),label(x,132,title,anchor="middle"),label(x,153,dates,"note","middle")])
    parts.extend(['<circle cx="500" cy="92" r="28" fill="none" stroke="#443e4a" stroke-width="2"/>',
                  '<path d="M477 107a28 28 0 0 0 45 1" fill="none" stroke="#c5a17e" stroke-width="2"/>'])
    parts.append('<path class="flame" d="M498 74c-9-2-9-10-3-15-1 5 2 6 3 6 0-4 4-7 3-12 10 9 10 17 4 21 1-4-1-6-3-8 0 4-4 5-4 8z" fill="#cca57e"/>')
    return card(1000,176,"Contribution streaks",f"Year to date. Current streak remains active until the end of the next UTC day. {total} contributions.",parts)


def refresh(login, days):
    values,languages=public_stats(login,min(days),max(days))
    active=sum(count>0 for count,_ in days.values())
    images={"stats":stats_card(values,active,max(days).year),"languages":language_card(languages),"streaks":streak_card(days)}
    for name,svg in images.items():
        (ASSETS/(name+".svg")).write_text(svg,encoding="utf-8")
