import json
import math
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from xml.sax.saxutils import escape

SVG_NS = "http://www.w3.org/2000/svg"
API_URL = "https://api.github.com/graphql"
DISPLAY_NAME = "Kurtis"
CARD_W = 420
CARD_H = 210
CARD_PAD = 24
MAX_LANGS = 6

QUERY = """
query($login: String!, $from: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from) { totalCommitContributions }
    pullRequests(first: 1) { totalCount }
    issues(first: 1) { totalCount }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def fetch_github_data(login, token):
    year = datetime.now(timezone.utc).year
    body = json.dumps({"query": QUERY, "variables": {"login": login, "from": f"{year}-01-01T00:00:00Z"}}).encode()
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-3d-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.load(res)
    if payload.get("errors") or not (payload.get("data") or {}).get("user"):
        raise RuntimeError(f"GitHub GraphQL error: {payload.get('errors')}")
    user = payload["data"]["user"]
    repos = user["repositories"]["nodes"]
    sizes, colors = defaultdict(int), {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] += edge["size"]
            colors[name] = edge["node"]["color"] or "#8b8b8b"
    top = sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)[:MAX_LANGS]
    total = sum(s for _, s in top) or 1
    return {
        "year": year,
        "stars": sum(r["stargazerCount"] for r in repos),
        "commits": user["contributionsCollection"]["totalCommitContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "languages": [(name, size / total * 100, colors[name]) for name, size in top],
    }


def _css_color(css, cls, default):
    m = re.search(r"\.%s \{ fill: (#[0-9a-fA-F]{6}); \}" % cls, css)
    return m.group(1) if m else default


def _luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def palette(css):
    fg = _css_color(css, "fill-fg", "#eeeeff")
    bg = _css_color(css, "fill-bg", "#07090e")
    dark = _luminance(bg) < 0.5
    return {"fg": fg, "accent": "#60a5fa" if dark else "#2563eb", "dark": dark}


def _short(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def _possessive(name):
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _icon(kind, color):
    s = f'fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"'
    if kind == "star":
        pts = []
        for i in range(10):
            r = 7.5 if i % 2 == 0 else 3.2
            a = -math.pi / 2 + i * math.pi / 5
            pts.append(f"{8 + r * math.cos(a):.2f},{8.5 + r * math.sin(a):.2f}")
        return f'<polygon points="{" ".join(pts)}" {s}/>'
    if kind == "commit":
        return f'<circle cx="8" cy="8" r="3" {s}/><path d="M0.5 8H5M11 8H15.5" {s}/>'
    if kind == "pr":
        return (
            f'<circle cx="4" cy="3.5" r="1.8" {s}/><circle cx="4" cy="12.5" r="1.8" {s}/>'
            f'<circle cx="12" cy="12.5" r="1.8" {s}/><path d="M4 5.3V10.7M12 10.7V6.5A2.5 2.5 0 0 0 9.5 4H7" {s}/>'
        )
    if kind == "issue":
        return f'<circle cx="8" cy="8" r="6.3" {s}/><circle cx="8" cy="8" r="1.2" fill="{color}"/>'
    return f'<path d="M3 12.5V3.5A1.5 1.5 0 0 1 4.5 2H13V11H4.5A1.5 1.5 0 0 0 3 12.5ZM3 12.5A1.5 1.5 0 0 0 4.5 14H13V11" {s}/>'


def _card(x, y, pal, inner):
    fg = pal["fg"]
    opacity = "0.05" if pal["dark"] else "0.04"
    return (
        f'<g xmlns="{SVG_NS}" transform="translate({x},{y})">'
        f'<rect x="0.5" y="0.5" width="{CARD_W - 1}" height="{CARD_H - 1}" rx="12" fill="{fg}" fill-opacity="{opacity}" '
        f'stroke="{fg}" stroke-opacity="0.2"/>'
        f'<text x="{CARD_PAD}" y="38" font-size="18" font-weight="600" fill="{pal["accent"]}">{inner["title"]}</text>'
        f'{inner["body"]}</g>'
    )


def _stats_card(x, y, pal, data):
    fg, accent = pal["fg"], pal["accent"]
    rows = [
        ("star", "Total Stars Earned", data["stars"]),
        ("commit", f"Total Commits ({data['year']})", data["commits"]),
        ("pr", "Total PRs", data["prs"]),
        ("issue", "Total Issues", data["issues"]),
        ("repo", "Contributed to (last year)", data["contributed"]),
    ]
    body = []
    for i, (kind, label, value) in enumerate(rows):
        ry = 72 + i * 30
        body.append(
            f'<g transform="translate({CARD_PAD},{ry - 12})">{_icon(kind, accent)}</g>'
            f'<text x="{CARD_PAD + 28}" y="{ry}" font-size="14" fill="{fg}" fill-opacity="0.85">{escape(label)}</text>'
            f'<text x="{CARD_W - CARD_PAD}" y="{ry}" font-size="14" font-weight="700" text-anchor="end" fill="{fg}">{_short(value)}</text>'
        )
    title = escape(f"{_possessive(DISPLAY_NAME)} GitHub Stats")
    return _card(x, y, pal, {"title": title, "body": "".join(body)})


def _langs_card(x, y, pal, data):
    fg = pal["fg"]
    langs = data["languages"]
    bar_w = CARD_W - 2 * CARD_PAD
    body = [f'<clipPath id="lang-bar-clip"><rect x="{CARD_PAD}" y="58" width="{bar_w}" height="10" rx="5"/></clipPath>']
    body.append(f'<rect x="{CARD_PAD}" y="58" width="{bar_w}" height="10" rx="5" fill="{fg}" fill-opacity="0.1"/>')
    body.append('<g clip-path="url(#lang-bar-clip)">')
    offset = CARD_PAD
    for _, pct, color in langs:
        seg = bar_w * pct / 100
        body.append(f'<rect x="{offset:.2f}" y="58" width="{seg:.2f}" height="10" fill="{color}"/>')
        offset += seg
    body.append("</g>")
    col_w = bar_w / 2
    for i, (name, pct, color) in enumerate(langs):
        cx = CARD_PAD + (i % 2) * col_w
        cy = 108 + (i // 2) * 34
        body.append(
            f'<circle cx="{cx + 5:.2f}" cy="{cy - 4}" r="5" fill="{color}"/>'
            f'<text x="{cx + 18:.2f}" y="{cy}" font-size="14" fill="{fg}" fill-opacity="0.9">{escape(name)}</text>'
            f'<text x="{cx + col_w - 14:.2f}" y="{cy}" font-size="13" text-anchor="end" fill="{fg}" fill-opacity="0.7">{pct:.1f}%</text>'
        )
    return _card(x, y, pal, {"title": "Most Used Languages", "body": "".join(body)})


def build_cards(data, css, x0, y0, w, h):
    pal = palette(css)
    top_right = (x0 + w - CARD_PAD - CARD_W, y0 + CARD_PAD)
    bottom_left = (x0 + CARD_PAD, y0 + h - CARD_PAD - CARD_H)
    return [
        ET.fromstring(_stats_card(round(top_right[0]), round(top_right[1]), pal, data)),
        ET.fromstring(_langs_card(round(bottom_left[0]), round(bottom_left[1]), pal, data)),
    ]


def load_data():
    token = os.environ.get("GITHUB_TOKEN")
    login = os.environ.get("USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "Kurtis-Lam"
    if not token:
        print("no GITHUB_TOKEN set; skipping stats cards")
        return None
    return fetch_github_data(login, token)