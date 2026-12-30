# bookmark-radar

A small static site with one compiled list of my bookmarks, sorted by topic and explained in one line each. A daily job reads my interests from that list, explores Hacker News and GitHub for new matching pages, and adds the good ones to the list.

- **Site:** https://skln-kumar.github.io/bookmark-radar/
- `data/curated.json` – the bookmark store, the single source of truth: url, title, category, description, tags, and a `radar` block for links found by the job.
- `scripts/find_similar.py` – the radar job. It builds search queries from the tags of my own bookmarks (per category), searches Hacker News (Algolia API) and GitHub, drops links that are already saved or close to one, and appends the best 12 per run (max 2 per category) to `data/curated.json`.
- `scripts/build_site_data.py` – builds `site/data/bookmarks.json` and `site/data/findings.json` from `curated.json`.
- `scripts/import_brave.py` – merges a Brave bookmarks export (HTML or JSON) into `data/curated.json`.
- `.github/workflows/radar.yml` – runs the radar daily at 04:30 UTC, commits new bookmarks, builds the data files and deploys `site/` to GitHub Pages.

Run locally:

```
python3 scripts/find_similar.py --dry-run   # show what would be added
python3 scripts/find_similar.py             # add new links to data/curated.json
python3 scripts/build_site_data.py
python3 -m http.server -d site 8080
```
