#!/usr/bin/env python3
"""Draw a weekly contribution line graph (dark + light SVG) for a GitHub user.

Reads the public contribution calendar at github.com/users/<user>/contributions,
groups the last 12 months into weeks and writes:
    assets/activity-graph-dark.svg
    assets/activity-graph-light.svg

Standard library only. Usage:
    python scripts/activity_graph.py yashasvi0904
    python scripts/activity_graph.py yashasvi0904 --from-json days.json
"""
import argparse
import datetime as dt
import json
import os
import re
import urllib.request
from html import escape

THEMES = {
    "dark": {
        "bg": "#0d1117", "border": "#30363d", "title": "#e6edf3", "muted": "#8b949e",
        "grid": "#21262d", "axis": "#30363d", "line": "#2F81F7", "ring": "#0d1117",
    },
    "light": {
        "bg": "#ffffff", "border": "#d0d7de", "title": "#1f2328", "muted": "#59636e",
        "grid": "#eaeef2", "axis": "#d0d7de", "line": "#0969da", "ring": "#ffffff",
    },
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"


def fetch_days(user):
    url = f"https://github.com/users/{user}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "activity-graph"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    tips = {}
    for m in re.finditer(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', html):
        n = re.match(r"\s*(\d+) contribution", m.group(2))
        tips[m.group(1)] = int(n.group(1)) if n else 0
    days = {}
    for m in re.finditer(r"<td\b[^>]*>", html):
        tag = m.group(0)
        d = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        i = re.search(r'\bid="([^"]+)"', tag)
        if d:
            days[d.group(1)] = tips.get(i.group(1), 0) if i else 0
    if not days:
        raise SystemExit("No contribution data found - GitHub's page layout may have changed.")
    return days


def weekly(days):
    dates = sorted(days)
    start = dt.date.fromisoformat(dates[0])
    end = dt.date.fromisoformat(dates[-1])
    start -= dt.timedelta(days=start.weekday())  # Monday of the first week
    weeks = []
    cur = start
    while cur <= end:
        total = sum(days.get((cur + dt.timedelta(days=k)).isoformat(), 0) for k in range(7))
        weeks.append((cur, total))
        cur += dt.timedelta(days=7)
    return weeks, sum(days.values()), end


def nice_max(v):
    """Smallest 4 x (whole-number nice step) that fits v, so every tick is an integer."""
    mag = 1
    while True:
        for s in (1, 2, 5):
            if 4 * s * mag >= v:
                return 4 * s * mag
        mag *= 10


def svg(weeks, total, end, user, t):
    W, H = 900, 320
    L, R, T, B = 56, 28, 92, 44
    pw, ph = W - L - R, H - T - B
    ymax = nice_max(max(c for _, c in weeks))
    n = len(weeks)
    x = lambda i: L + pw * i / (n - 1)
    y = lambda v: T + ph * (1 - v / ymax)
    pts = [(x(i), y(c)) for i, (_, c) in enumerate(weeks)]

    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
             f'role="img" aria-labelledby="t d" font-family="{FONT}">')
    o.append(f'<title id="t">Contribution activity for {escape(user)}</title>')
    o.append(f'<desc id="d">Weekly contributions over the last 12 months: {total} in total.</desc>')
    o.append('<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{t["line"]}" stop-opacity="0.28"/>'
             f'<stop offset="1" stop-color="{t["line"]}" stop-opacity="0"/></linearGradient></defs>')
    o.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>')

    # Header: title left, headline number right
    o.append(f'<text x="{L-28}" y="40" font-size="18" font-weight="600" fill="{t["title"]}">Contribution activity</text>')
    o.append(f'<text x="{L-28}" y="62" font-size="13" fill="{t["muted"]}">Weekly contributions · last 12 months</text>')
    o.append(f'<text x="{W-R}" y="42" font-size="26" font-weight="600" text-anchor="end" fill="{t["title"]}">{total:,}</text>')
    o.append(f'<text x="{W-R}" y="62" font-size="13" text-anchor="end" fill="{t["muted"]}">contributions</text>')

    # Grid + y labels (recessive)
    for k in range(5):
        v = ymax * k / 4
        yy = y(v)
        o.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{W-R}" y2="{yy:.1f}" '
                 f'stroke="{t["axis"] if k == 0 else t["grid"]}" stroke-width="1"/>')
        lab = f"{v:g}"
        o.append(f'<text x="{L-10}" y="{yy+4:.1f}" font-size="11" text-anchor="end" fill="{t["muted"]}">{lab}</text>')

    # Month labels at the first week starting in each month (skip a cramped first label)
    seen = None
    for i, (wk, _) in enumerate(weeks):
        first_day = wk + dt.timedelta(days=6) if wk.day > 24 else wk
        mo = (first_day.year, first_day.month)
        if mo != seen:
            seen = mo
            if i < 2:
                continue
            o.append(f'<text x="{x(i):.1f}" y="{H-B+20}" font-size="11" text-anchor="middle" '
                     f'fill="{t["muted"]}">{first_day.strftime("%b")}</text>')

    # Area + line
    line_d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    area_d = line_d + f" L{pts[-1][0]:.1f},{y(0):.1f} L{pts[0][0]:.1f},{y(0):.1f} Z"
    o.append(f'<path d="{area_d}" fill="url(#fill)"/>')
    o.append(f'<path d="{line_d}" fill="none" stroke="{t["line"]}" stroke-width="2" '
             'stroke-linejoin="round" stroke-linecap="round"/>')

    # Selective labels: best week and latest week only
    bi = max(range(n), key=lambda i: weeks[i][1])
    bx, by = pts[bi]
    o.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="5" fill="{t["line"]}" stroke="{t["ring"]}" stroke-width="2"/>')
    anchor = "end" if bx > W - R - 90 else ("start" if bx < L + 90 else "middle")
    o.append(f'<text x="{bx:.1f}" y="{by-12:.1f}" font-size="12" font-weight="600" text-anchor="{anchor}" '
             f'fill="{t["title"]}">Best week: {weeks[bi][1]}</text>')
    if bi != n - 1:
        lx, ly = pts[-1]
        o.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="{t["line"]}" stroke="{t["ring"]}" stroke-width="2"/>')

    o.append(f'<text x="{W-R}" y="{H-10}" font-size="10" text-anchor="end" fill="{t["muted"]}">'
             f'Updated {end.strftime("%d %b %Y")}</text>')
    o.append("</svg>")
    return "\n".join(o)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("user")
    ap.add_argument("--from-json", help="JSON object of {date: count} instead of fetching")
    ap.add_argument("--out", default="assets")
    a = ap.parse_args()
    days = json.load(open(a.from_json)) if a.from_json else fetch_days(a.user)
    weeks, total, end = weekly(days)
    os.makedirs(a.out, exist_ok=True)
    for name, theme in THEMES.items():
        with open(os.path.join(a.out, f"activity-graph-{name}.svg"), "w", encoding="utf-8") as f:
            f.write(svg(weeks, total, end, a.user, theme))
    print(f"{len(weeks)} weeks, {total} contributions -> {a.out}/")


if __name__ == "__main__":
    main()
