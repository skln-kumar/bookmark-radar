#!/usr/bin/env python3
"""Merge a Brave bookmarks export (HTML or JSON) into data/curated.json.

Usage:
  python scripts/import_brave.py brave_bookmarks.html [--fetch]

New URLs are added with category "Unsorted" and a description taken from the
page's meta description (with --fetch) or its bookmark title. URLs that already
exist only get "Brave" added to their source list.
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURATED = os.path.join(ROOT, "data", "curated.json")
TRACK = re.compile(r"^(utm_.*|fbclid|gclid|igshid|si|ref|ocid|cgfrom|mcp_token)$")


def norm(u):
    p = urllib.parse.urlsplit((u or "").strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/") or "/"
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=False) if not TRACK.match(k)]
    query = urllib.parse.urlencode(q)
    scheme = p.scheme or "https"
    return (scheme, host, path, query)


def canon(u):
    s, h, pa, q = norm(u)
    return urllib.parse.urlunsplit((s, h, pa, q, ""))


def parse_html(text):
    out = []
    cur_folder = ""
    for m in re.finditer(r"<DT><H3[^>]*>(.*?)</H3>|<A\s+HREF=\"([^\"]+)\"[^>]*>(.*?)</A>", text, re.S | re.I):
        if m.group(1) is not None:
            cur_folder = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        else:
            out.append((html.unescape(m.group(2)), html.unescape(re.sub(r"<[^>]+>", "", m.group(3))).strip(), cur_folder))
    return out


def parse_json(text):
    d = json.loads(text)
    out = []

    def walk(n, folder=""):
        if n.get("type") == "url":
            out.append((n.get("url") or "", n.get("name") or "", folder))
        for c in n.get("children", []):
            f = folder + "/" + c.get("name", "") if c.get("type") == "folder" else folder
            walk(c, f)

    for v in d.get("roots", {}).values():
        walk(v)
    return out


def fetch_meta(url):
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "en",
        })
        data = urllib.request.urlopen(req, timeout=12).read(250000).decode("utf-8", "ignore")
        m = re.search(r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)', data, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)=["\'](?:description|og:description)["\']', data, re.I)
        if m:
            d = html.unescape(m.group(1)).strip()
            d = re.sub(r"\s+", " ", d)
            if len(d) > 170:
                d = d[:167].rsplit(" ", 1)[0] + "…"
            return d
    except Exception:
        pass
    return ""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    do_fetch = "--fetch" in sys.argv[2:]
    raw = open(path, encoding="utf-8", errors="ignore").read()
    entries = parse_json(raw) if raw.lstrip().startswith("{") else parse_html(raw)
    print(f"Read {len(entries)} bookmarks from {path}")

    curated = json.load(open(CURATED, encoding="utf-8"))
    by_url = {canon(e["u"]): e for e in curated}
    added, marked = [], 0
    for url, title, folder in entries:
        if not url.startswith("http"):
            continue
        key = canon(url)
        if key in by_url:
            e = by_url[key]
            src = e.setdefault("s", ["Vivaldi"])
            if "Brave" not in src:
                src.append("Brave")
                marked += 1
            continue
        e = {"u": key, "t": (title or key)[:110], "c": "Unsorted", "d": "", "g": [], "s": ["Brave"]}
        curated.append(e)
        by_url[key] = e
        added.append(e)

    if do_fetch and added:
        with ThreadPoolExecutor(12) as ex:
            metas = list(ex.map(lambda e: fetch_meta(e["u"]), added))
        for e, m in zip(added, metas):
            e["d"] = m or "Saved from Brave. Description not added yet."

    for e in added:
        if not e["d"]:
            e["d"] = "Saved from Brave. Description not added yet."

    json.dump(curated, open(CURATED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Matched {marked} existing links, added {len(added)} new ones.")
    for e in added:
        print("  NEW", e["t"], "|", e["u"])


if __name__ == "__main__":
    main()
