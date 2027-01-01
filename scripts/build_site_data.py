#!/usr/bin/env python3
"""Build site/data/bookmarks.json and site/data/findings.json from data/curated.json."""
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURATED = os.path.join(ROOT, "data", "curated.json")
LAST_RUN = os.path.join(ROOT, "data", "last_run.json")
OUT = os.path.join(ROOT, "site", "data", "bookmarks.json")
OUT_FINDINGS = os.path.join(ROOT, "site", "data", "findings.json")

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
    findings = []
    seen = set()
    for i, e in enumerate(curated):
        url = clean_url(e["u"])
        if url in seen:
            continue
        seen.add(url)
        tags = [t.strip().lower() for t in e.get("g", []) if t.strip()]
        radar = e.get("radar") if isinstance(e.get("radar"), dict) else None
        b = {
            "id": f"b{i:03d}",
            "title": e["t"],
            "url": url,
            "domain": domain_of(url),
            "desc": e["d"],
            "cat": e["c"],
            "tags": tags,
        }
        if radar:
            b["radar"] = True
            b["found"] = radar.get("found", "")
        bookmarks.append(b)
        if radar:
            f = {
                "url": url,
                "title": e["t"],
                "topic": e["c"],
                "source": radar.get("src", ""),
                "found": radar.get("found", ""),
                "desc": e["d"],
            }
            for k in ("points", "comments", "stars", "reactions"):
                if k in radar:
                    f[k] = radar[k]
            findings.append(f)

    counts = {}
    for b in bookmarks:
        counts[b["cat"]] = counts.get(b["cat"], 0) + 1
    categories = [{"name": k, "count": counts[k]} for k in sorted(counts, key=lambda k: (-counts[k], k))]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    payload = {
        "generated": today,
        "count": len(bookmarks),
        "categories": categories,
        "bookmarks": bookmarks,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write("\n")

    findings.sort(
        key=lambda x: (x.get("found") or "", x.get("points") or x.get("stars") or 0),
        reverse=True,
    )
    newest = max([x.get("found") or "" for x in findings] or [today])
    try:
        last_run = json.load(open(LAST_RUN, encoding="utf-8"))
    except Exception:
        last_run = {}
    fpayload = {
        "updated": newest,
        "count": len(findings),
        "last_run": last_run,
        "note": "Links added by scripts/find_similar.py from Hacker News, GitHub and Dev.to, using the bookmark interests.",
        "findings": findings,
    }
    with open(OUT_FINDINGS, "w", encoding="utf-8") as f:
        json.dump(fpayload, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(
        f"Wrote {len(bookmarks)} bookmarks in {len(categories)} categories "
        f"({len(findings)} from the radar) -> {OUT}"
    )


if __name__ == "__main__":
    main()
