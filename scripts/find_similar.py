#!/usr/bin/env python3
"""Radar job: find fresh links that match the bookmark interests.

Sources: Hacker News (Algolia API) and GitHub search API. No API key is needed
for HN; GITHUB_TOKEN is used for GitHub when present.
Findings are appended to site/data/findings.json.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKMARKS = os.path.join(ROOT, "site", "data", "bookmarks.json")
FINDINGS = os.path.join(ROOT, "site", "data", "findings.json")
TODAY = datetime.now(timezone.utc)
MAX_FINDINGS = 90
MAX_NEW_PER_RUN = 14
MAX_PER_TOPIC = 3

TOPICS = [
    {"name": "Local & Private AI", "hn": ["local llm", "offline ai", "on-device model"], "gh": ["local llm", "offline ai"]},
    {"name": "AI Coding Agents", "hn": ["coding agent", "claude code", "agent skill"], "gh": ["ai agent", "coding agent"]},
    {"name": "AI Image & Video", "hn": ["open source ai image", "text to video"], "gh": ["text to video", "image generation"]},
    {"name": "Privacy & Security", "hn": ["privacy tool", "osint", "passkey"], "gh": ["privacy tools", "osint"]},
    {"name": "Free Tools", "hn": ["browser tools", "free online tools", "no signup"], "gh": ["online tools", "self-hosted"]},
    {"name": "Dev & GitHub", "hn": ["open source alternative", "developer tool", "rust cli"], "gh": ["developer tools", "cli"]},
    {"name": "Games & Fun", "hn": ["browser game", "indie game", "pixel art"], "gh": ["browser game", "pixel art"]},
    {"name": "Android", "hn": ["android app", "f-droid", "android emulator"], "gh": ["android app", "android mod"]},
    {"name": "Learning", "hn": ["system design", "free course", "interactive tutorial"], "gh": ["awesome list", "learning resources"]},
]

UA = {"User-Agent": "bookmark-radar/1.0 (+https://github.com/skln-kumar/bookmark-radar)", "Accept": "application/json"}
STOP = {"a", "an", "the", "to", "of", "for", "and", "or", "in", "on", "with", "how", "make"}


def relevant(query, text):
    """Keep a result only when enough words of the query appear in its title/description."""
    words = [w.strip("s") for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in STOP]
    if not words:
        return True
    hay = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    hits = sum(1 for w in words if w and w in hay)
    return hits >= (len(words) + 1) // 2
TRACK = re.compile(r"^(utm_.*|fbclid|gclid|igshid|si|ref|ocid|cgfrom|mcp_token)$")


def norm_url(u):
    p = urllib.parse.urlsplit((u or "").strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    if host == "github.com":
        path = "/".join(path.split("/")[:3])
    return urllib.parse.urlunsplit(("https" if p.scheme in ("http", "https") else p.scheme, host, path, "", ""))


def get_json(url, headers=None, tries=2):
    h = dict(UA)
    if headers:
        h.update(headers)
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception as e:
            if attempt + 1 == tries:
                print(f"WARN {url[:80]}: {e}", file=sys.stderr)
                return None
            time.sleep(1.5)


def hn_search(query, since):
    q = urllib.parse.quote(query)
    url = (
        "https://hn.algolia.com/api/v1/search?"
        f"query={q}&tags=story&hitsPerPage=12"
        f"&numericFilters=points%3E%3D40,created_at_i%3E{since}"
    )
    data = get_json(url) or {}
    out = []
    for h in data.get("hits", []):
        u = h.get("url")
        if not u or not h.get("title"):
            continue
        out.append({
            "title": h["title"].strip(),
            "url": u,
            "source": "Hacker News",
            "points": int(h.get("points") or 0),
            "comments": int(h.get("num_comments") or 0),
            "published": (h.get("created_at") or "")[:10],
            "hn_url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
        })
    return out


def gh_search(query, since_date):
    token = os.environ.get("GITHUB_TOKEN")
    q = urllib.parse.quote(f"{query} stars:>150 pushed:>{since_date}")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=8"
    hdr = {"Accept": "application/vnd.github+json"}
    if token:
        hdr["Authorization"] = f"Bearer {token}"
    data = get_json(url, headers=hdr) or {}
    out = []
    for r in data.get("items", []):
        if r.get("archived") or r.get("fork"):
            continue
        desc = (r.get("description") or "").strip()
        out.append({
            "title": r["full_name"],
            "url": r["html_url"],
            "source": "GitHub",
            "stars": int(r.get("stargazers_count") or 0),
            "published": (r.get("pushed_at") or "")[:10],
            "repo_desc": desc[:180],
        })
    return out


def main():
    marks = json.load(open(BOOKMARKS, encoding="utf-8"))
    known_urls = {norm_url(b["url"]) for b in marks["bookmarks"]}
    known_titles = {b["title"].strip().lower() for b in marks["bookmarks"]}

    existing = []
    if os.path.exists(FINDINGS):
        try:
            existing = json.load(open(FINDINGS, encoding="utf-8")).get("findings", [])
        except Exception:
            existing = []
    known_urls |= {norm_url(f["url"]) for f in existing}
    known_titles |= {f["title"].strip().lower() for f in existing}

    since_ts = int((TODAY - timedelta(days=21)).timestamp())
    since_date = (TODAY - timedelta(days=45)).strftime("%Y-%m-%d")

    candidates = []
    for topic in TOPICS:
        for q in topic["hn"]:
            for h in hn_search(q, since_ts):
                h["topic"] = topic["name"]
                h["via"] = q
                h["score"] = min(h["points"], 300) / 60.0 + h["comments"] / 80.0
                candidates.append(h)
        for q in topic["gh"]:
            for g in gh_search(q, since_date):
                g["topic"] = topic["name"]
                g["via"] = q
                g["score"] = min(g["stars"], 30000) / 8000.0 + 1.0
                candidates.append(g)

    candidates.sort(key=lambda c: -c["score"])
    new, seen, per_topic = [], set(), {}
    for c in candidates:
        if per_topic.get(c["topic"], 0) >= MAX_PER_TOPIC:
            continue
        nu = norm_url(c["url"])
        tl = c["title"].strip().lower()
        if not nu or nu in known_urls or nu in seen or tl in known_titles:
            continue
        host = urllib.parse.urlsplit(c["url"]).netloc.lower()
        if host.endswith("youtube.com") or host.endswith("x.com") or host.endswith("twitter.com"):
            continue
        if not relevant(c["via"], c["title"] + " " + c.get("repo_desc", "")):
            continue
        seen.add(nu)
        per_topic[c["topic"]] = per_topic.get(c["topic"], 0) + 1
        c["id"] = f"f{abs(hash(nu)) % 10**8:08d}"
        c["found"] = TODAY.strftime("%Y-%m-%d")
        new.append(c)
        if len(new) >= MAX_NEW_PER_RUN:
            break

    findings = existing + new
    findings = findings[-MAX_FINDINGS:]
    payload = {
        "updated": TODAY.strftime("%Y-%m-%d"),
        "note": "Links found automatically by scripts/find_similar.py from Hacker News and GitHub.",
        "findings": findings,
    }
    os.makedirs(os.path.dirname(FINDINGS), exist_ok=True)
    with open(FINDINGS, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Radar: {len(candidates)} candidates, {len(new)} new findings, {len(findings)} kept")


if __name__ == "__main__":
    main()
