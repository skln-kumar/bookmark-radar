#!/usr/bin/env python3
"""Manage radar links by hand.

Commands:
  skip <url or title part>     remove a link from the bookmarks and block it
  unskip <url or title part>   allow a blocked link again
  skipped                      list blocked links
  review                       list links waiting in data/review.json
  accept <number...>           move review links into the bookmarks
  reject <number...>           move review links to the skipped list

After any change, run scripts/build_site_data.py to update the site data.
"""
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURATED = os.path.join(ROOT, "data", "curated.json")
SKIPPED = os.path.join(ROOT, "data", "skipped.json")
REVIEW = os.path.join(ROOT, "data", "review.json")
DATE = datetime.now(timezone.utc).strftime("%Y-%m-%d")


def norm_url(u):
    p = urllib.parse.urlsplit((u or "").strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    if host == "github.com":
        path = "/".join(path.split("/")[:3])
    return urllib.parse.urlunsplit(("https", host, path, "", ""))


def read_json(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def load_list(path):
    data = read_json(path, [])
    if isinstance(data, dict):
        data = data.get("items", [])
    return data if isinstance(data, list) else []


def find_one(items, needle, url_key="u", title_key="t"):
    n = needle.strip().lower()
    nu = norm_url(needle)
    hits = []
    for i, e in enumerate(items):
        u = e.get(url_key) or e.get("url") or ""
        t = e.get(title_key) or e.get("title") or ""
        if norm_url(u) == nu or n in u.lower() or n in t.lower():
            hits.append(i)
    if not hits:
        sys.exit(f"No link matches: {needle}")
    if len(hits) > 1:
        print(f"{len(hits)} links match '{needle}':")
        for i in hits:
            e = items[i]
            print(f"  - {e.get(title_key) or e.get('title')} | {e.get(url_key) or e.get('url')}")
        sys.exit("Use a more exact URL.")
    return hits[0]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    curated = read_json(CURATED, [])
    skipped = load_list(SKIPPED)
    review = load_list(REVIEW)

    if cmd == "skip":
        if not args:
            sys.exit("Give a URL or a part of the title.")
        i = find_one(curated, " ".join(args))
        e = curated.pop(i)
        skipped.append({"u": e["u"], "t": e["t"], "on": DATE})
        write_json(CURATED, curated)
        write_json(SKIPPED, {"items": skipped})
        print(f"Skipped: {e['t']} (blocked for the radar)")

    elif cmd == "unskip":
        if not args:
            sys.exit("Give a URL or a part of the title.")
        i = find_one(skipped, " ".join(args), "u", "t")
        e = skipped.pop(i)
        write_json(SKIPPED, {"items": skipped})
        print(f"Unskipped: {e['t']} (the radar may add it again)")

    elif cmd == "skipped":
        if not skipped:
            print("No skipped links.")
        for e in skipped:
            print(f"{e.get('on', '')}  {e.get('t', '')}  {e.get('u', '')}")

    elif cmd == "review":
        if not review:
            print("No links in the review list.")
        for n, r in enumerate(review, 1):
            print(f"{n}. [{r.get('topic')}] {r.get('title')} ({r.get('source')})")
            print(f"   {r.get('url')}")
            print(f"   {r.get('desc', '')}")
        print("Use: manage_links.py accept 1 3   or   manage_links.py reject 2")

    elif cmd in ("accept", "reject"):
        if not args:
            sys.exit("Give the review numbers, e.g. accept 1 3")
        nums = sorted({int(a) for a in args}, reverse=True)
        for n in nums:
            if n < 1 or n > len(review):
                sys.exit(f"Review number out of range: {n}")
        for n in nums:
            r = review.pop(n - 1)
            if cmd == "accept":
                curated.append({
                    "u": r["url"],
                    "t": r["title"],
                    "c": r.get("topic", "Misc"),
                    "d": r.get("desc", ""),
                    "g": r.get("tags", []),
                    "s": ["Radar"],
                    "radar": {
                        "src": r.get("source", ""),
                        "found": r.get("found", DATE),
                        **{k: r[k] for k in ("points", "comments", "stars", "reactions") if k in r},
                    },
                })
                print(f"Accepted: {r['title']}")
            else:
                skipped.append({"u": r["url"], "t": r["title"], "on": DATE})
                print(f"Rejected: {r['title']}")
        if cmd == "accept":
            write_json(CURATED, curated)
        else:
            write_json(SKIPPED, {"items": skipped})
        write_json(REVIEW, {"updated": DATE, "items": review})
    else:
        sys.exit(__doc__)

    print("Now run: python3 scripts/build_site_data.py")


if __name__ == "__main__":
    main()
