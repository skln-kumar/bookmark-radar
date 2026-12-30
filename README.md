# bookmark-radar

A small static site with one compiled list of my bookmarks, sorted by topic and explained in one line each. A daily job reads my interests from that list, explores Hacker News, GitHub and Dev.to for new matching pages, and adds the strong ones to the list.

- **Site:** https://skln-kumar.github.io/bookmark-radar/
- `data/curated.json` – the bookmark store, the single source of truth: url, title, category, description, tags, and a `radar` block for links found by the job.
- `data/skipped.json` – links I removed by hand. The radar never adds them again.
- `data/review.json` – weak finds that match but wait for my look (max 45 days).
- `scripts/find_similar.py` – the radar job. It builds search queries from the tags of my own bookmarks (per category), searches Hacker News (Algolia API), GitHub and Dev.to, drops links that are already saved, skipped or close to one, and appends the best 12 per run (max 2 per category). Strong links go in at once; weak links go to `data/review.json`.
- `scripts/build_site_data.py` – builds `site/data/bookmarks.json` and `site/data/findings.json` from `curated.json`.
- `scripts/manage_links.py` – handles links by hand: skip, unskip, list skipped, list review, accept, reject.
- `scripts/import_brave.py` – merges a Brave bookmarks export (HTML or JSON) into `data/curated.json`.
- `.github/workflows/radar.yml` – runs the radar daily at 04:30 UTC, commits new bookmarks, builds the data files and deploys `site/` to GitHub Pages.

Run locally:

```
python3 scripts/find_similar.py --dry-run   # show what would be added
python3 scripts/find_similar.py             # add new links to data/curated.json
python3 scripts/build_site_data.py
python3 -m http.server -d site 8080
```

Manage links by hand:

```
python3 scripts/manage_links.py skip "some title or url"   # remove + block
python3 scripts/manage_links.py review                     # show review list
python3 scripts/manage_links.py accept 1 3
python3 scripts/manage_links.py reject 2
python3 scripts/manage_links.py unskip "url part"
python3 scripts/build_site_data.py
```
