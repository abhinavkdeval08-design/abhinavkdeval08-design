#!/usr/bin/env python3
"""Rebuild assets/stats.svg from live GitHub data plus a small static config.

Live (GitHub search API): merged PRs in other people's repos, how many of them
are in the Cloud-Native / CNCF ecosystem, and how many repos they span.
Static (.github/stats-static.json): GSSoC rank and problem-solving numbers,
which GitHub cannot tell us.

Set MOCK=/path/to/list.json (a JSON list of "owner/repo" strings, one per
merged PR) to run without network access.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from collections import Counter
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG = os.path.join(ROOT, ".github", "stats-static.json")
OUT = os.path.join(ROOT, "assets", "stats.svg")
README = os.path.join(ROOT, "README.md")
RECENT_START = "<!-- RECENT_PRS:START -->"
RECENT_END = "<!-- RECENT_PRS:END -->"
MERGED_START = "<!-- RECENT_MERGED:START -->"
MERGED_END = "<!-- RECENT_MERGED:END -->"


def merged_repos(user, token):
    """One 'owner/repo' entry per merged PR the user authored outside their own repos."""
    if os.environ.get("MOCK"):
        with open(os.environ["MOCK"], encoding="utf-8") as f:
            return json.load(f)
    query = f"author:{user} type:pr is:merged -user:{user}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    repos, page = [], 1
    while page <= 10:
        params = urllib.parse.urlencode({"q": query, "per_page": 100, "page": page})
        req = urllib.request.Request(f"https://api.github.com/search/issues?{params}", headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        for item in data["items"]:
            repos.append(item["repository_url"].split("/repos/", 1)[1])
        if len(data["items"]) < 100:
            break
        page += 1
    return repos


def short_name(repo):
    _, name = repo.split("/", 1)
    if repo.lower() == "meshery/meshery":
        return "Meshery"
    if repo.lower() == "blowhorn-ai/blowhorn-site":
        return "blowhorn"
    if repo.lower() == "runtimeconditions/backstage-plugin":
        return "backstage"
    if name.lower() in ("tells", "blowhorn-tells"):
        return "tells"
    return name


def fetch_cp_stats(cfg):
    """Fetch live LeetCode & Codeforces stats with fallback to stats-static.json."""
    total_solved = cfg["problems"]["value"]
    sub = cfg["problems"]["sub"]
    lc_rating, cf_rating = None, None
    try:
        req = urllib.request.Request(
            "https://codeforces.com/api/user.info?handles=abhinavkdeval29",
            headers={"User-Agent": "profile-stats"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            cf = json.load(resp)
        if cf.get("status") == "OK" and cf.get("result"):
            cf_rating = cf["result"][0].get("rating")
    except Exception:
        pass
    try:
        payload = json.dumps({
            "query": """query($u: String!) {
              matchedUser(username: $u) { submitStatsGlobal { acSubmissionNum { difficulty count } } }
              userContestRanking(username: $u) { rating }
            }""",
            "variables": {"u": "abhinav_deval07"},
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://leetcode.com/graphql",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "profile-stats"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            lc = json.load(resp).get("data", {})
        r = (lc.get("userContestRanking") or {}).get("rating")
        if r:
            lc_rating = round(r)
    except Exception:
        pass
    if lc_rating or cf_rating:
        parts = []
        if lc_rating:
            parts.append(f"LeetCode {lc_rating}")
        if cf_rating:
            parts.append(f"CF {cf_rating}")
        if parts:
            sub = " · ".join(parts)
    return total_solved, sub


def build_cards(cfg, repos):
    counts = Counter(repos)
    for extra in cfg.get("manual_extra_merged", []):
        if extra["repo"] not in counts:
            counts[extra["repo"]] += extra["count"]
            print(f"note: added manual extra for {extra['repo']}", file=sys.stderr)

    owners = {o.lower() for o in cfg["ecosystem_owners"]}
    eco = {r: n for r, n in counts.items() if r.split("/")[0].lower() in owners}
    top = sorted(eco.items(), key=lambda kv: (-kv[1], short_name(kv[0]).lower()))
    sub = " · ".join(f"{short_name(r)} ×{n}" for r, n in top[:3])
    if len(top) > 3:
        sub += f" · +{len(top) - 3}"

    solved_val, solved_sub = fetch_cp_stats(cfg)
    return [
        (str(sum(counts.values())), "Merged PRs", f"across {len(counts)} repos"),
        (str(sum(eco.values())), "Cloud-Native / CNCF", sub),
        (cfg["gssoc"]["value"], "GSSoC '26", cfg["gssoc"]["sub"]),
        (solved_val, "Problems solved", solved_sub),
    ]


def render(cards):
    aria = "Key numbers: " + ", ".join(f"{n} {l.lower()}" for n, l, _ in cards)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="140" viewBox="0 0 1000 140" role="img" aria-label="{escape(aria)}">',
        '<defs><linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#00D4FF"/><stop offset="1" stop-color="#00B39F"/></linearGradient></defs>',
        "<style>.sans{font-family:'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif}</style>",
    ]
    for i, (num, label, sub) in enumerate(cards):
        x = i * 254
        cx = x + 119
        parts += [
            f'<rect x="{x + 0.5}" y="8.5" width="238" height="123" rx="11" fill="#0d1117" stroke="#30363d"/>',
            f'<rect x="{cx - 18}" y="24" width="32" height="3" rx="1.5" fill="url(#accent)"/>',
            f'<text class="sans" x="{cx}" y="66" text-anchor="middle" fill="#ffffff" font-size="36" font-weight="700">{escape(num)}</text>',
            f'<text class="sans" x="{cx}" y="91" text-anchor="middle" fill="#e6edf3" font-size="13.5" font-weight="600">{escape(label)}</text>',
            f'<text class="sans" x="{cx}" y="111" text-anchor="middle" fill="#8b949e" font-size="9.5">{escape(sub)}</text>',
        ]
    parts.append("</svg>")
    return "\n".join(parts)


def search_prs_markdown(user, token, state, limit=8):
    if os.environ.get("MOCK"):
        return None
    query = f"author:{user} type:pr is:{state} -user:{user}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    params = urllib.parse.urlencode({"q": query, "sort": "updated", "order": "desc", "per_page": limit})
    req = urllib.request.Request(f"https://api.github.com/search/issues?{params}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    lines = []
    for item in data["items"]:
        repo = item["repository_url"].split("/repos/", 1)[1]
        num = item["number"]
        url = item["html_url"]
        title = item["title"].replace("\n", " ").strip()
        lines.append(f"- **{repo}** · [#{num}]({url}): {title}")
    return "\n".join(lines) if lines else "- None right now."


def replace_marker_block(text, start_marker, end_marker, block):
    if block is None or start_marker not in text or end_marker not in text:
        return text
    before, rest = text.split(start_marker, 1)
    _, after = rest.split(end_marker, 1)
    return f"{before}{start_marker}\n{block}\n{end_marker}{after}"


def update_readme_sections(open_block, merged_block):
    if not os.path.exists(README):
        return
    with open(README, encoding="utf-8") as f:
        text = f.read()
    updated = replace_marker_block(text, RECENT_START, RECENT_END, open_block)
    updated = replace_marker_block(updated, MERGED_START, MERGED_END, merged_block)
    if updated != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(updated)


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    token = os.environ.get("GITHUB_TOKEN")
    repos = merged_repos(cfg["user"], token)
    cards = build_cards(cfg, repos)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(render(cards) + "\n")
    update_readme_sections(
        search_prs_markdown(cfg["user"], token, "open", limit=8),
        search_prs_markdown(cfg["user"], token, "merged", limit=6),
    )
    print("wrote", OUT, [c[0] for c in cards])


if __name__ == "__main__":
    main()
