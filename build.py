"""Build the test site from site.json into docs/ (GitHub Pages serves docs/).

    python build.py              check site.json, then build docs/
    python build.py --check F    only check file F (used by the site editor before saving a change)

All content lives in site.json. Pages, links and layout live here.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "docs"

TEXT_LIMITS = {"notice": 300, "headline": 120, "intro": 600, "name": 80, "note": 120, "condition": 40, "unit": 20}

# The pages run no JavaScript, so the browser is told to run none at all and load styles only from this site.
# A meta tag works on any host (GitHub Pages can't send real headers). Security review 2026-12-14.
CSP = "default-src 'none'; style-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'"

ALLOWED_KEYS = {
    "site": {"business", "notice", "home", "categories"},
    "business": {"name", "tagline", "phone", "email", "address", "office_hours", "pickup_hours"},
    "home": {"headline", "intro"},
    "category": {"slug", "name", "intro", "products"},
}


def fail(msg):
    raise ValueError(msg)


def check_text(value, where, limit):
    if not isinstance(value, str):
        fail(f"{where} must be text")
    if len(value) > limit:
        fail(f"{where} is too long ({len(value)} characters, limit {limit})")


def check_keys(obj, kind, where):
    if not isinstance(obj, dict):
        fail(f"{where} must be an object")
    extra = set(obj) - ALLOWED_KEYS[kind]
    if extra:
        fail(f"{where} has unknown fields: {', '.join(sorted(extra))}")


def validate(data):
    """Raise ValueError with a plain reason if site.json is not usable."""
    check_keys(data, "site", "site.json")
    for key in ("business", "notice", "home", "categories"):
        if key not in data:
            fail(f"missing '{key}'")
    check_keys(data["business"], "business", "business")
    check_keys(data["home"], "home", "home")
    biz = data["business"]
    for key in ("name", "tagline", "phone", "email", "address", "office_hours", "pickup_hours"):
        check_text(biz.get(key), f"business.{key}", 150)
    check_text(data["notice"], "notice", TEXT_LIMITS["notice"])
    check_text(data["home"].get("headline"), "home.headline", TEXT_LIMITS["headline"])
    check_text(data["home"].get("intro"), "home.intro", TEXT_LIMITS["intro"])
    cats = data["categories"]
    if not isinstance(cats, list) or not cats:
        fail("categories must be a non-empty list")
    slugs, ids = set(), set()
    for ci, cat in enumerate(cats):
        where = f"categories[{ci}]"
        check_keys(cat, "category", where)
        slug = cat.get("slug")
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
            fail(f"{where}.slug must be lowercase words joined by dashes")
        if slug in slugs:
            fail(f"two categories use the slug '{slug}'")
        slugs.add(slug)
        check_text(cat.get("name"), f"{where}.name", TEXT_LIMITS["name"])
        check_text(cat.get("intro"), f"{where}.intro", TEXT_LIMITS["intro"])
        products = cat.get("products")
        if not isinstance(products, list):
            fail(f"{where}.products must be a list")
        for pi, p in enumerate(products):
            pw = f"{where}.products[{pi}]"
            pid = p.get("id")
            if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", pid):
                fail(f"{pw}.id must be lowercase words joined by dashes")
            if pid in ids:
                fail(f"two products use the id '{pid}'")
            ids.add(pid)
            for key in ("name", "condition", "unit", "note"):
                check_text(p.get(key), f"{pw}.{key}", TEXT_LIMITS[key])
            price = p.get("price")
            if isinstance(price, bool) or not isinstance(price, (int, float)) or price < 0 or price > 100000:
                fail(f"{pw}.price must be a number from 0 to 100000")
            if not isinstance(p.get("in_stock"), bool):
                fail(f"{pw}.in_stock must be true or false")
            extra = set(p) - {"id", "name", "condition", "price", "unit", "in_stock", "note"}
            if extra:
                fail(f"{pw} has unknown fields: {', '.join(sorted(extra))}")


def e(text):
    return html.escape(str(text), quote=True)


def json_for_script(value):
    """JSON that can't end the <script> tag it sits in: < > & become \\u escapes, which JSON readers decode back."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def money(value):
    return f"${value:,.2f}".replace(".00", "")


def page(data, title, description, body, depth, extra_head=""):
    up = "../" * depth
    biz = data["business"]
    nav = "".join(f'<a href="{up}{c["slug"]}/">{e(c["name"])}</a>' for c in data["categories"])
    notice = f'<div class="notice">{e(data["notice"])}</div>' if data["notice"].strip() else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="stylesheet" href="{up}style.css">
{extra_head}
</head>
<body>
<div class="testbar">Test site for a demo. Not a real business.</div>
{notice}
<header class="top">
  <a class="brand" href="{up or './'}">{e(biz["name"])}</a>
  <nav>{nav}</nav>
  <a class="call" href="tel:{re.sub(r'[^0-9+]', '', biz['phone'])}">Call {e(biz["phone"])}</a>
</header>
<main>
{body}
</main>
<footer>
  <div><strong>{e(biz["name"])}</strong><br>{e(biz["address"])}</div>
  <div><strong>Office</strong><br>{e(biz["office_hours"])}</div>
  <div><strong>Pickup</strong><br>{e(biz["pickup_hours"])}</div>
  <div><strong>Contact</strong><br><a href="tel:{re.sub(r'[^0-9+]', '', biz['phone'])}">{e(biz["phone"])}</a><br><a href="mailto:{e(biz["email"])}">{e(biz["email"])}</a></div>
</footer>
</body>
</html>
"""


def home(data):
    biz = data["business"]
    cards = []
    for c in data["categories"]:
        prices = [p["price"] for p in c["products"] if p["in_stock"]]
        price_line = f"From {money(min(prices))}" if prices else "Call for availability"
        cards.append(
            f'<a class="card" href="{c["slug"]}/"><h2>{e(c["name"])}</h2>'
            f'<p>{e(c["intro"])}</p><span class="from">{price_line}</span></a>'
        )
    schema = {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": biz["name"],
        "telephone": biz["phone"],
        "email": biz["email"],
        "address": biz["address"],
        "description": biz["tagline"],
    }
    body = f"""<section class="hero">
  <p class="kicker">{e(biz["tagline"])}</p>
  <h1>{e(data["home"]["headline"])}</h1>
  <p class="lead">{e(data["home"]["intro"])}</p>
</section>
<section class="cards">{''.join(cards)}</section>
<section class="hours">
  <div><h3>Office hours</h3><p>{e(biz["office_hours"])}</p></div>
  <div><h3>Pickup hours</h3><p>{e(biz["pickup_hours"])}</p></div>
  <div><h3>Order ahead</h3><p>Call <a href="tel:{re.sub(r'[^0-9+]', '', biz['phone'])}">{e(biz["phone"])}</a> and we'll have it ready.</p></div>
</section>"""
    head = f'<script type="application/ld+json">{json_for_script(schema)}</script>'
    title = f'{biz["name"]} | Drums, totes and pails in Albany, NY'
    return page(data, title, data["home"]["intro"][:155], body, 0, head)


def category(data, c):
    rows = []
    for p in c["products"]:
        stock = '<span class="in">In stock</span>' if p["in_stock"] else '<span class="out">Out of stock</span>'
        note = f'<div class="note">{e(p["note"])}</div>' if p["note"].strip() else ""
        rows.append(
            f'<tr><td><strong>{e(p["name"])}</strong>{note}</td><td>{e(p["condition"])}</td>'
            f'<td class="price">{money(p["price"])} <small>{e(p["unit"])}</small></td><td>{stock}</td></tr>'
        )
    table = (
        '<table><thead><tr><th>Item</th><th>Condition</th><th>Price</th><th>Availability</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
        if rows else "<p>Nothing listed right now. Call us to ask what's coming in.</p>"
    )
    biz = data["business"]
    body = f"""<section class="hero small">
  <p class="kicker"><a href="../">Home</a> / {e(c["name"])}</p>
  <h1>{e(c["name"])} for sale in Albany</h1>
  <p class="lead">{e(c["intro"])}</p>
</section>
<section class="list">{table}</section>
<section class="hours"><div><h3>Pickup</h3><p>{e(biz["pickup_hours"])}. Call <a href="tel:{re.sub(r'[^0-9+]', '', biz['phone'])}">{e(biz["phone"])}</a> to order ahead.</p></div></section>"""
    title = f'{c["name"]} for sale in Albany, NY | {biz["name"]}'
    return page(data, title, c["intro"][:155], body, 1)


def build(data):
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT / "index.html").write_text(home(data), encoding="utf-8")
    for c in data["categories"]:
        (OUT / c["slug"]).mkdir()
        (OUT / c["slug"] / "index.html").write_text(category(data, c), encoding="utf-8")
    shutil.copy(ROOT / "assets" / "style.css", OUT / "style.css")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        path = Path(sys.argv[2])
    else:
        path = ROOT / "site.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        validate(data)
    except (ValueError, json.JSONDecodeError) as err:
        print(f"NOT OK: {err}")
        sys.exit(1)
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        print("OK")
        return
    build(data)
    print(f"Built {1 + len(data['categories'])} pages into {OUT}")


if __name__ == "__main__":
    main()
