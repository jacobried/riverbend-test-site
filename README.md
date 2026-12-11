# Riverbend Drum & Tote (test site)

A made-up business used to test the site editor: an AI that changes a website when the owner texts it. Not a real business, and kept out of search engines (noindex, robots.txt).

- All content is in `site.json` (business info, notice banner, home text, categories, products and prices).
- `python build.py` checks `site.json` and builds the pages into `docs/`, which GitHub Pages serves.
- `python build.py --check some.json` only checks a file. The site editor runs this before saving any change.
