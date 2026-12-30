# bookmark-radar

A small static site that lists my browser bookmarks, sorted by topic with a one-line description each, and a daily job that finds new links with similar content.

- **Site:** https://skln-kumar.github.io/bookmark-radar/
- `data/curated.json` – the bookmarks: url, title, category, description, tags, source browsers.
- `scripts/build_site_data.py` – builds `site/data/bookmarks.json` from `curated.json`.
- `scripts/find_similar.py` – the radar job. It searches Hacker News (Algolia API) and GitHub for fresh links that match the bookmark topics, dedups them, and adds the best to `site/data/findings.json`.
- `scripts/import_brave.py` – merges a Brave bookmarks export (HTML or JSON) into `data/curated.json`.
- `.github/workflows/radar.yml` – runs the radar daily at 04:30 UTC, commits changes and deploys `site/` to GitHub Pages.

Run locally:

```
python3 scripts/build_site_data.py
python3 scripts/find_similar.py
python3 -m http.server -d site 8080
```
