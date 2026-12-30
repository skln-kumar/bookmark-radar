#!/usr/bin/env python3
"""Build site/data/bookmarks.json from data/curated.json."""
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURATED = os.path.join(ROOT, "data", "curated.json")
OUT = os.path.join(ROOT, "site", "data", "bookmarks.json")

TRACK = re.compile(r"^(utm_.*|fbclid|gclid|igshid|si|ref|ocid|cgfrom|mcp_token)$")


def clean_url(u):
    p = urllib.parse.urlsplit(u.strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/") or "/"
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=False) if not TRACK.match(k)]
    query = urllib.parse.urlencode(q)
    return urllib.parse.urlunsplit((p.scheme or "https", host, path, query, ""))


def domain_of(u):
    host = urllib.parse.urlsplit(u).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def main():
    curated = json.load(open(CURATED, encoding="utf-8"))
    bookmarks = []
    seen = set()
    for i, e in enumerate(curated):
        url = clean_url(e["u"])
        if url in seen:
            continue
        seen.add(url)
        tags = [t.strip().lower() for t in e.get("g", []) if t.strip()]
        sources = e.get("s", ["Vivaldi"])
        bookmarks.append({
            "id": f"b{i:03d}",
            "title": e["t"],
            "url": url,
            "domain": domain_of(url),
            "desc": e["d"],
            "cat": e["c"],
            "tags": tags,
            "sources": sources,
        })

    counts = {}
    for b in bookmarks:
        counts[b["cat"]] = counts.get(b["cat"], 0) + 1
    categories = [{"name": k, "count": counts[k]} for k in sorted(counts, key=lambda k: (-counts[k], k))]

    payload = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "count": len(bookmarks),
        "categories": categories,
        "bookmarks": bookmarks,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Wrote {len(bookmarks)} bookmarks in {len(categories)} categories -> {OUT}")


if __name__ == "__main__":
    main()
