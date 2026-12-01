"""Generate profile cards (stats, languages, activity, pinned repos) as static SVGs.

Usage: GITHUB_TOKEN=... python scripts/generate_cards.py <username> <repo1,repo2,...>
"""
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape

USER = sys.argv[1]
PINS = sys.argv[2].split(",") if len(sys.argv) > 2 else []
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = os.path.join(os.path.dirname(__file__), "..", "cards")

BG, TITLE, TEXT, ICON, MUTED, LINE = "#1a1b27", "#70a5fd", "#38bdae", "#bf91f3", "#a9b1d6", "#2b2d42"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', sans-serif"


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise RuntimeError(body["errors"])
    return body["data"]


DATA = gql(
    """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name description stargazerCount forkCount
        primaryLanguage { name color }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
    }
  }
}""",
    {"login": USER},
)["user"]


def card(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
<style>
  .t {{ font: 600 18px {FONT}; fill: {TITLE}; }}
  .l {{ font: 600 14px {FONT}; fill: {MUTED}; }}
  .v {{ font: 700 14px {FONT}; fill: {TEXT}; }}
  .s {{ font: 400 12px {FONT}; fill: {MUTED}; }}
  .fade {{ opacity: 0; animation: fade .6s ease-in-out forwards; }}
  @keyframes fade {{ to {{ opacity: 1; }} }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
</style>
<rect x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}" fill="{BG}"/>
{f'<text x="25" y="35" class="t">{escape(title)}</text>' if title else ''}
{body}
</svg>
"""


def write(name, svg):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(svg)


# ---------- stats ----------
cc = DATA["contributionsCollection"]
stars = sum(r["stargazerCount"] for r in DATA["repositories"]["nodes"])
rows = [
    (f"Commits ({date.today().year})", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
    ("Pull requests", DATA["pullRequests"]["totalCount"]),
    ("Followers", DATA["followers"]["totalCount"]),
    ("Public repositories", DATA["repositories"]["totalCount"]),
    ("Contributed to", DATA["repositoriesContributedTo"]["totalCount"]),
]
body = "".join(
    f'<g class="fade" style="animation-delay:{150 * (i + 1)}ms" transform="translate(25,{65 + i * 25})">'
    f'<circle cx="5" cy="-5" r="4" fill="{ICON}"/><text x="18" class="l">{label}:</text>'
    f'<text x="200" class="v">{value}</text></g>'
    for i, (label, value) in enumerate(rows)
)
write("stats.svg", card(400, 195, "GitHub Stats", body))

# ---------- languages ----------
totals = {}
for repo in DATA["repositories"]["nodes"]:
    for e in repo["languages"]["edges"]:
        n = e["node"]
        t = totals.setdefault(n["name"], [0, n["color"] or "#858585"])
        t[0] += e["size"]
top = sorted(totals.items(), key=lambda kv: -kv[1][0])[:8]
grand = sum(v[0] for _, v in top) or 1
bar, x = [], 0.0
for name, (size, color) in top:
    w = 350 * size / grand
    bar.append(f'<rect x="{x:.2f}" y="0" width="{w:.2f}" height="8" fill="{color}"/>')
    x += w
legend = "".join(
    f'<g class="fade" style="animation-delay:{150 * (i + 1)}ms" transform="translate({0 if i % 2 == 0 else 175},{25 + (i // 2) * 25})">'
    f'<circle cx="5" cy="6" r="5" fill="{color}"/>'
    f'<text x="15" y="10" class="s">{escape(name)} {100 * size / grand:.1f}%</text></g>'
    for i, (name, (size, color)) in enumerate(top)
)
body = (
    f'<g transform="translate(25,55)"><mask id="m"><rect width="350" height="8" rx="4" fill="#fff"/></mask>'
    f'<g mask="url(#m)" style="transform-origin:0 0;animation:grow 1s ease-out">{"".join(bar)}</g>{legend}</g>'
)
write("langs.svg", card(400, 195, "Most Used Languages", body))

# ---------- activity (last 31 days) ----------
days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]][-31:]
W, H, PADL, PADB, TOP = 850, 300, 50, 45, 60
pw, ph = W - PADL - 30, H - TOP - PADB
mx = max(1, max(d["contributionCount"] for d in days))
pts = [(PADL + i * pw / (len(days) - 1), TOP + ph - d["contributionCount"] / mx * ph) for i, d in enumerate(days)]
line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
area = f"{PADL},{TOP + ph} {line} {PADL + pw},{TOP + ph}"
grid = "".join(
    f'<line x1="{PADL}" x2="{PADL + pw}" y1="{TOP + ph - k * ph / 4:.1f}" y2="{TOP + ph - k * ph / 4:.1f}" stroke="{LINE}"/>'
    f'<text x="{PADL - 10}" y="{TOP + ph - k * ph / 4 + 4:.1f}" class="s" text-anchor="end">{round(mx * k / 4)}</text>'
    for k in range(5)
)
xl = "".join(
    f'<text x="{pts[i][0]:.1f}" y="{TOP + ph + 20}" class="s" text-anchor="middle">{days[i]["date"][8:]}/{days[i]["date"][5:7]}</text>'
    for i in range(0, len(days), 5)
)
dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{ICON}"/>' for x, y in pts)
body = (
    f"{grid}{xl}"
    f'<polygon points="{area}" fill="{TITLE}" opacity=".15"/>'
    f'<polyline points="{line}" stroke="{TITLE}" stroke-width="2.5" fill="none" '
    f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" style="animation:draw 2s ease-out forwards"/>'
    f'<g class="fade" style="animation-delay:1.5s">{dots}</g>'
    f"<style>@keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}</style>"
)
write("activity.svg", card(W, H, "Contributions in the last 31 days", body))

# ---------- pinned repos ----------
repos = {r["name"]: r for r in DATA["repositories"]["nodes"]}


def wrap(text, n=52):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        lines = lines[:2]
        lines[1] = lines[1][: n - 3] + "..."
    return lines


for name in PINS:
    r = repos[name]
    desc = wrap(r["description"] or "No description provided")
    lang = r["primaryLanguage"] or {"name": "", "color": "#858585"}
    body = (
        f'<g class="fade" style="animation-delay:150ms">'
        + "".join(f'<text x="25" y="{62 + i * 18}" class="s">{escape(l)}</text>' for i, l in enumerate(desc))
        + "</g>"
        f'<g class="fade" style="animation-delay:300ms" transform="translate(25,120)">'
        f'<circle cx="6" cy="-4" r="6" fill="{lang["color"] or "#858585"}"/>'
        f'<text x="18" class="s">{escape(lang["name"])}</text>'
        f'<text x="140" class="s">&#9733; {r["stargazerCount"]}</text>'
        f'<text x="200" class="s">&#5833; {r["forkCount"]}</text></g>'
    )
    write(f"pin-{name}.svg", card(400, 140, name, body))

print("cards written:", sorted(os.listdir(OUT)))
