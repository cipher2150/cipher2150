"""Fetch live GitHub stats for a user and write two themed SVG cards.
Usage: python3 stats.py <login> <out_dir>     (GITHUB_TOKEN optional; it raises the API rate limit)
       python3 stats.py --sample <out_dir>    (offline render + self-check)
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

RED, BG, FG, DIM = "#FF1E3C", "#0A0A0A", "#E6E6E6", "#8A8A92"
LANG_COLORS = ["#FF1E3C", "#FF5A6E", "#FF8C5A", "#FFC24B", "#E6E6E6", "#B0B0B8", "#7A7A84", "#F74C00"]


def get(url, raw=False):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "readme-stats"}
    if os.environ.get("GITHUB_TOKEN") and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        body = r.read().decode()
    return body if raw else json.loads(body)


def fetch(login):
    api = "https://api.github.com"
    user = get(f"{api}/users/{login}")
    # shortcut: first 100 owned repos only; paginate if the account passes 100 repos.
    repos = [r for r in get(f"{api}/users/{login}/repos?type=owner&per_page=100") if not r["fork"]]
    langs = {}
    for r in repos:
        for name, size in get(f"{api}/repos/{r['full_name']}/languages").items():
            langs[name] = langs.get(name, 0) + size
    since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
    count = lambda kind, q: get(f"{api}/search/{kind}?q={q}&per_page=1")["total_count"]
    html = get(f"https://github.com/users/{login}/contributions", raw=True)
    m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    return {
        "contributions": int(m.group(1).replace(",", "")) if m else 0,
        "commits": count("commits", f"author:{login}+committer-date:>{since}"),
        "prs": count("issues", f"author:{login}+type:pr"),
        "issues": count("issues", f"author:{login}+type:issue"),
        "stars": sum(r["stargazers_count"] for r in repos),
        "repos": user["public_repos"],
        "followers": user["followers"],
        "langs": langs,
    }


PINNED = ["Rust"]  # always listed (with its real share) even when too small for the top 8


def summarize(raw):
    total = sum(raw["langs"].values()) or 1
    ranked = sorted(raw["langs"].items(), key=lambda kv: -kv[1])
    pinned = [kv for kv in ranked if kv[0] in PINNED]
    top = [kv for kv in ranked if kv[0] not in PINNED][:8 - len(pinned)] + pinned
    return {
        "stats": [
            ("Contributions (last year)", raw["contributions"]),
            ("Commits (last year)", raw["commits"]),
            ("Pull requests", raw["prs"]),
            ("Issues", raw["issues"]),
            ("Stars earned", raw["stars"]),
            ("Public repos", raw["repos"]),
            ("Followers", raw["followers"]),
        ],
        "langs": [(n, LANG_COLORS[i], 100 * s / total) for i, (n, s) in enumerate(top)],
    }


def card(w, h, title, body, stamp):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>
  text {{ font-family: 'Fira Code', Menlo, Consolas, monospace; }}
  .in {{ animation: in .6s ease both; }}
  @keyframes in {{ from {{ opacity: 0; }} }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} }}
</style>
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="10" fill="{BG}" stroke="{RED}" stroke-width="2"/>
<text x="24" y="38" fill="{RED}" font-size="18" font-weight="700">{escape(title)}</text>
{body}
<text x="{w - 18}" y="{h - 14}" fill="{DIM}" font-size="10" text-anchor="end">updated {stamp}</text>
</svg>"""


def stats_svg(rows, stamp):
    body = ""
    for i, (label, value) in enumerate(rows):
        y = 72 + i * 28
        body += (f'<g class="in" style="animation-delay:{i * 0.12:.2f}s">'
                 f'<rect x="24" y="{y - 10}" width="8" height="8" fill="{RED}"/>'
                 f'<text x="42" y="{y}" fill="{FG}" font-size="14">{escape(label)}</text>'
                 f'<text x="456" y="{y}" fill="#FFFFFF" font-size="15" font-weight="700" text-anchor="end">{value:,}</text></g>')
    return card(480, 92 + len(rows) * 28, "GitHub Stats", body, stamp)


def langs_svg(langs, stamp):
    x, bar = 24.0, ""
    for i, (name, color, pct) in enumerate(langs):
        wpx = 432 * pct / 100
        bar += (f'<rect x="{x:.1f}" y="56" width="{wpx:.1f}" height="12" fill="{color}" '
                f'style="transform-origin:{x:.1f}px 0;animation:grow .8s ease {i * 0.1:.1f}s both"/>')
        x += wpx
    rows = ""
    for i, (name, color, pct) in enumerate(langs):
        cx, cy = 24 + (i % 2) * 220, 100 + (i // 2) * 30
        rows += (f'<g class="in" style="animation-delay:{0.4 + i * 0.1:.1f}s">'
                 f'<rect x="{cx}" y="{cy - 10}" width="10" height="10" fill="{color}"/>'
                 f'<text x="{cx + 18}" y="{cy}" fill="{FG}" font-size="14">{escape(name)}</text>'
                 f'<text x="{cx + 200}" y="{cy}" fill="{DIM}" font-size="13" text-anchor="end">'
                 f'{"&lt;0.1" if pct < 0.1 else f"{pct:.1f}"}%</text></g>')
    if not langs:
        rows = f'<text x="24" y="100" fill="{DIM}" font-size="14">No public code yet</text>'
    h = 100 + ((len(langs) + 1) // 2) * 30 + 6
    return card(480, max(h, 288), "Most Used Languages", bar + rows, stamp)


def write(out, data):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "stats.svg"), "w") as f:
        f.write(stats_svg(data["stats"], stamp))
    with open(os.path.join(out, "languages.svg"), "w") as f:
        f.write(langs_svg(data["langs"], stamp))


if __name__ == "__main__":
    if sys.argv[1] == "--sample":
        s = summarize({"contributions": 520, "commits": 410, "prs": 30, "issues": 4, "stars": 4, "repos": 2,
                       "followers": 12, "langs": {"TypeScript": 800, "CSS": 199, "Rust": 1,
                                                  **{f"L{i}": 1000 + i for i in range(10)}}})
        names = [n for n, *_ in s["langs"]]
        assert len(names) == 8 and names[-1] == "Rust" and "CSS" not in names, names
        assert abs(s["langs"][-1][2] - 100 / 11045) < 1e-9
        write(sys.argv[2], s)
        import xml.dom.minidom
        for name in ("stats.svg", "languages.svg"):
            xml.dom.minidom.parse(os.path.join(sys.argv[2], name))  # a broken SVG shows as a broken image on GitHub
        print("self-check ok")
    else:
        # any network/API failure raises before write(), so the last good SVGs are kept
        write(sys.argv[2], summarize(fetch(sys.argv[1])))
