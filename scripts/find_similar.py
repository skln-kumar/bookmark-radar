#!/usr/bin/env python3
"""Radar job: read my interests from the bookmarks, find fresh links that match
them on Hacker News, GitHub and Dev.to, and add the strong ones to the bookmark
store (data/curated.json).

Rules:
- Links already saved, skipped, or close to one are never added again.
- Strong links (good score, good age) go straight into the store.
- Weak links that still match go into data/review.json for a later look.
- data/skipped.json holds links I removed. The radar never adds them again.

Run with --dry-run to print what would be added without saving it.
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURATED = os.path.join(ROOT, "data", "curated.json")
SKIPPED = os.path.join(ROOT, "data", "skipped.json")
REVIEW = os.path.join(ROOT, "data", "review.json")
LAST_RUN = os.path.join(ROOT, "data", "last_run.json")
TODAY = datetime.now(timezone.utc)
DATE = TODAY.strftime("%Y-%m-%d")
MAX_NEW_PER_RUN = 12
MAX_PER_CAT = 2
MAX_PER_CAT_SOURCE = 1
MAX_REVIEW = 10
REVIEW_DAYS = 45

# Quality bar. Links above the strong bar go in at once. Links between the
# low bar and the strong bar wait in the review list.
HN_LOW, HN_STRONG = 40, 80
GH_LOW, GH_STRONG = 200, 800
DEV_LOW, DEV_STRONG = 10, 40
HN_AGE_DAYS = 21
GH_PUSH_DAYS = 45
DEV_AGE_DAYS = 30

# Tags that say nothing about an interest. They are skipped when the radar
# builds search queries from the bookmarks.
GENERIC_TAGS = {"github", "directory", "awesome", "open-source"}
# Tags that make a weak search partner (too broad on their own).
WEAK_PARTNERS = {"ai", "fun", "api", "trending", "startpages", "macos", "windows"}
BAD_HOSTS = (
    "youtube.com", "youtu.be", "x.com", "twitter.com", "facebook.com",
    "instagram.com", "tiktok.com", "reddit.com",
)
JUNK_PATH = re.compile(r"(privacy|terms|legal|cookies?|login|signin|sign-in)", re.I)
STOP = {
    "a", "an", "the", "to", "of", "for", "and", "or", "in", "on", "with",
    "how", "make", "your", "you", "is", "are", "it", "that", "this", "my",
    "from", "by", "at", "as", "new", "best", "app", "apps",
}
UA = {
    "User-Agent": "bookmark-radar/1.2 (+https://github.com/skln-kumar/bookmark-radar)",
    "Accept": "application/json",
}


def norm_url(u):
    p = urllib.parse.urlsplit((u or "").strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    if host == "github.com":
        path = "/".join(path.split("/")[:3])
    return urllib.parse.urlunsplit(("https", host, path, "", ""))


def title_tokens(title):
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if w not in STOP and len(w) > 1}


def similar_titles(a, b):
    """True when two titles use mostly the same words (near-duplicates)."""
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return False
    common = len(ta & tb)
    return common >= 3 and common / min(len(ta), len(tb)) >= 0.65


def matches(query, text):
    """True only when every word of the query is in the title/description."""
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in STOP]
    if not words:
        return False
    tokens = set(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())

    def has(w):
        return w in tokens or (w + "s") in tokens or (w.endswith("s") and w[:-1] in tokens)

    return all(has(w) for w in words)


def build_interests(curated):
    """Read the interests from the hand-picked bookmarks: for each category,
    take the tags that appear most often and pair the top tag with the next
    ones to make search queries."""
    counters = {}
    for e in curated:
        if isinstance(e.get("radar"), dict):
            continue  # interests come from my own bookmarks, not from radar finds
        tags = [t.strip().lower() for t in e.get("g", []) if t.strip()]
        tags = [t for t in tags if t not in GENERIC_TAGS]
        if tags:
            counters.setdefault(e["c"], Counter()).update(tags)
    interests = []
    for cat, cnt in counters.items():
        ranked = [t for t, _ in cnt.most_common(8)]
        if len(ranked) < 2:
            continue
        head = ranked[0]
        partners = [t for t in ranked[1:] if t not in WEAK_PARTNERS and t != head][:3]
        if not partners:
            partners = ranked[1:4]
        queries = []
        for t in partners:
            q = f"{head} {t}"
            if head == "ai":
                q = f"{t} ai" if t in {"local", "offline", "private"} else f"ai {t}"
            key = tuple(sorted(q.split()))
            if all(tuple(sorted(old.split())) != key for old in queries):
                queries.append(q)
        if len(queries) >= 2:
            interests.append({"name": cat, "head": head, "queries": queries})
    return interests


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
        f"&numericFilters=points%3E%3D{HN_LOW},created_at_i%3E{since}"
    )
    data = get_json(url) or {}
    out = []
    for h in data.get("hits", []):
        u = h.get("url")
        if not u or not h.get("title"):
            continue
        out.append({
            "title": html.unescape(h["title"]).strip(),
            "url": u,
            "source": "Hacker News",
            "points": int(h.get("points") or 0),
            "comments": int(h.get("num_comments") or 0),
            "text": h["title"],
        })
    return out


def gh_search(query, since_date):
    token = os.environ.get("GITHUB_TOKEN")
    q = urllib.parse.quote(f"{query} stars:>{GH_LOW} pushed:>{since_date}")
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
        topics = " ".join(r.get("topics") or [])
        out.append({
            "title": r["full_name"],
            "url": r["html_url"],
            "source": "GitHub",
            "stars": int(r.get("stargazers_count") or 0),
            "desc": desc,
            "text": f"{r['full_name']} {desc} {topics}",
        })
    return out


def devto_search(tag, since_date):
    """Dev.to articles for one tag. Only recent posts with enough reactions."""
    tag = re.sub(r"[^a-z0-9]", "", (tag or "").lower())
    if len(tag) < 3:
        return []
    url = f"https://dev.to/api/articles?tag={urllib.parse.quote(tag)}&top={DEV_AGE_DAYS}&per_page=15"
    data = get_json(url) or []
    out = []
    for a in data if isinstance(data, list) else []:
        u = a.get("url")
        title = (a.get("title") or "").strip()
        if not u or not title:
            continue
        if (a.get("published_at") or "")[:10] < since_date:
            continue
        reactions = int(a.get("public_reactions_count") or 0)
        if reactions < DEV_LOW:
            continue
        desc = (a.get("description") or "").strip()
        tags = a.get("tag_list") or a.get("tags") or ""
        if isinstance(tags, list):
            tags = " ".join(tags)
        out.append({
            "title": title,
            "url": u,
            "source": "Dev.to",
            "reactions": reactions,
            "desc": desc,
            "text": f"{title} {desc} {tags}",
        })
    return out


def meta_description(url):
    """Best-effort read of the page description for a Hacker News link."""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": UA["User-Agent"],
            "Accept": "text/html,application/xhtml+xml",
        })
        with urllib.request.urlopen(req, timeout=8) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            charset = r.headers.get_content_charset() or "utf-8"
            body = r.read(300000).decode(charset, "ignore")
    except Exception:
        return ""
    best = ""
    for tag in re.findall(r"<meta\b[^>]*>", body, re.I | re.S):
        if not re.search(
            r"(?:name|property)\s*=\s*[\"'](?:og:description|twitter:description|description)[\"']",
            tag, re.I,
        ):
            continue
        m = re.search(r"content\s*=\s*(\"([^\"]*)\"|'([^']*)')", tag, re.I | re.S)
        if not m:
            continue
        value = m.group(2) if m.group(2) is not None else m.group(3)
        text = re.sub(r"\s+", " ", html.unescape(value)).strip()
        if re.search(r"og:description|twitter:description", tag, re.I) and len(text) >= 25:
            return text
        if not best and len(text) >= 25:
            best = text
    return best


def tidy_desc(text, limit=170):
    text = re.sub(r"\s+", " ", html.unescape(text or "")).strip()
    text = re.sub(r"^[^\w(]+", "", text)
    # drop words that are not written in Latin letters (mixed-language repos)
    text = " ".join(w for w in text.split() if all(ord(ch) < 128 for ch in w))
    text = re.sub(r"\s+", " ", text).strip(" ,;:-")
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    if text and text[-1] not in ".!?…":
        text += "."
    return text


def make_desc(c):
    """A one-line note for a new link: the page/repo description when there is
    one, otherwise a short factual fallback."""
    q = c["via"]
    if c["source"] == "GitHub":
        desc = tidy_desc(c.get("desc"))
        return desc if len(desc) >= 20 else f"Open-source project on GitHub with a focus on {q}."
    if c["source"] == "Dev.to":
        desc = tidy_desc(c.get("desc"))
        if len(desc) >= 20:
            return desc
        return f"Popular Dev.to article about {q}, with {c['reactions']} reactions."
    desc = tidy_desc(meta_description(c["url"]))
    if len(desc) >= 25:
        return desc
    return f"Popular link on Hacker News about {q}, with {c['points']} points."


def quality(c):
    """'strong' or 'weak' against the quality bar."""
    if c["source"] == "Hacker News":
        return "strong" if c["points"] >= HN_STRONG else "weak"
    if c["source"] == "GitHub":
        return "strong" if c["stars"] >= GH_STRONG else "weak"
    return "strong" if c["reactions"] >= DEV_STRONG else "weak"


def load_list(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("items", [])
    return data if isinstance(data, list) else []


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="print new links but do not save them")
    args = ap.parse_args()

    curated = json.load(open(CURATED, encoding="utf-8"))
    interests = build_interests(curated)
    if not interests:
        print("Radar: no interests found in the bookmarks")
        return

    skipped = load_list(SKIPPED)
    old_review = load_list(REVIEW)

    known_urls = {norm_url(e["u"]) for e in curated}
    known_urls |= {norm_url(s.get("u") or s.get("url")) for s in skipped}
    known_titles = [e["t"] for e in curated] + [s.get("t") or s.get("title") or "" for s in skipped]
    review_urls = {norm_url(r.get("url")) for r in old_review}

    since_ts = int((TODAY - timedelta(days=HN_AGE_DAYS)).timestamp())
    gh_since = (TODAY - timedelta(days=GH_PUSH_DAYS)).strftime("%Y-%m-%d")
    dev_since = (TODAY - timedelta(days=DEV_AGE_DAYS)).strftime("%Y-%m-%d")

    candidates = []
    seen_q = set()
    for topic in interests:
        for q in topic["queries"]:
            key = "hn:" + q
            if key in seen_q:
                continue
            seen_q.add(key)
            for h in hn_search(q, since_ts):
                h["topic"] = topic["name"]
                h["via"] = q
                h["score"] = min(h["points"], 300) / 60.0 + h["comments"] / 80.0
                candidates.append(h)
        for q in topic["queries"][:2]:
            key = "gh:" + q
            if key in seen_q:
                continue
            seen_q.add(key)
            for g in gh_search(q, gh_since):
                g["topic"] = topic["name"]
                g["via"] = q
                g["score"] = min(g["stars"], 30000) / 8000.0 + 1.0
                candidates.append(g)
            time.sleep(1.2)  # stay under the GitHub search rate limit
        for tag in dict.fromkeys([topic.get("head", ""), topic["queries"][0].split()[-1]]):
            key = "dev:" + tag
            if key in seen_q:
                continue
            seen_q.add(key)
            for d in devto_search(tag, dev_since):
                d["topic"] = topic["name"]
                d["via"] = tag
                d["score"] = min(d["reactions"], 400) / 100.0
                candidates.append(d)
            time.sleep(0.5)

    candidates.sort(key=lambda c: -c["score"])
    new, seen_urls, per_topic, review_new = [], set(), {}, []
    for c in candidates:
        nu = norm_url(c["url"])
        if not nu or nu in known_urls or nu in seen_urls:
            continue
        host = urllib.parse.urlsplit(c["url"]).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        if any(host == b or host.endswith("." + b) for b in BAD_HOSTS):
            continue
        if JUNK_PATH.search(urllib.parse.urlsplit(c["url"]).path or ""):
            continue
        if not matches(c["via"], c["text"]):
            continue
        if any(similar_titles(c["title"], t) for t in known_titles) or \
                any(similar_titles(c["title"], n["title"]) for n in new) or \
                any(similar_titles(c["title"], r["title"]) for r in review_new):
            continue
        c["tags"] = sorted(set(re.findall(r"[a-z0-9]+", c["via"].lower())))
        c["desc"] = make_desc(c)
        if quality(c) == "weak":
            if len(review_new) < MAX_REVIEW and nu not in review_urls:
                seen_urls.add(nu)
                review_new.append({
                    "title": c["title"],
                    "url": c["url"],
                    "topic": c["topic"],
                    "source": c["source"],
                    "via": c["via"],
                    "desc": c["desc"],
                    "tags": c["tags"],
                    "found": DATE,
                    **{k: c[k] for k in ("points", "comments", "stars", "reactions") if k in c},
                })
            continue
        key = (c["topic"], c["source"])
        if per_topic.get(c["topic"], 0) >= MAX_PER_CAT or per_topic.get(key, 0) >= MAX_PER_CAT_SOURCE:
            if len(review_new) < MAX_REVIEW and nu not in review_urls:
                seen_urls.add(nu)
                review_new.append({
                    "title": c["title"],
                    "url": c["url"],
                    "topic": c["topic"],
                    "source": c["source"],
                    "via": c["via"],
                    "desc": c["desc"],
                    "tags": c["tags"],
                    "found": DATE,
                    **{k: c[k] for k in ("points", "comments", "stars", "reactions") if k in c},
                })
            continue
        seen_urls.add(nu)
        per_topic[c["topic"]] = per_topic.get(c["topic"], 0) + 1
        per_topic[key] = per_topic.get(key, 0) + 1
        c["radar"] = {"src": c["source"], "found": DATE}
        for k in ("points", "comments", "stars", "reactions"):
            if k in c:
                c["radar"][k] = c[k]
        new.append(c)
        if len(new) >= MAX_NEW_PER_RUN:
            break

    if args.dry_run:
        for c in new:
            print(f"DRY [{c['topic']}] {c['via']} | {c['title']} | {c['url']}\n    {c['desc']}")
        for r in review_new:
            print(f"REVIEW [{r['topic']}] {r['source']} | {r['title']} | {r['url']}")
        print(f"Radar: {len(candidates)} candidates, {len(new)} would be added, {len(review_new)} to review")
        return

    if new:
        for c in new:
            curated.append({
                "u": c["url"],
                "t": c["title"],
                "c": c["topic"],
                "d": c["desc"],
                "g": c["tags"],
                "s": ["Radar"],
                "radar": c["radar"],
            })
        with open(CURATED, "w", encoding="utf-8") as f:
            json.dump(curated, f, ensure_ascii=False, indent=1)
            f.write("\n")

    keep = [r for r in old_review if (r.get("found") or "") >= (TODAY - timedelta(days=REVIEW_DAYS)).strftime("%Y-%m-%d")]
    keep += review_new
    with open(REVIEW, "w", encoding="utf-8") as f:
        json.dump({"updated": DATE, "items": keep}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(LAST_RUN, "w", encoding="utf-8") as f:
        json.dump({"date": DATE, "added": len(new), "review": len(review_new), "total": len(curated)}, f, indent=1)
        f.write("\n")

    print(
        f"Radar: {len(candidates)} candidates, {len(new)} new links added, "
        f"{len(review_new)} to review ({len(keep)} waiting), {len(curated)} bookmarks now"
    )


if __name__ == "__main__":
    main()
