"""
Add tags to the published site's pages for the preview shown where a link to one is shared: its title, a description,
and a picture of the site's name under the home page's photo (reports/assets/hero/share.jpg).

The description is the page's own, or for a report's pages without one, the report's summary from reports/reports.json.
Pages that already have tags are left alone, such as the gazetteer's, which have pictures of their own.

Usage: python3 share_tags.py <site directory>
"""

import html
import json
import os
import re
import sys
from urllib.parse import quote

from sitemap import BASE_URL, pages

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.page_layout import SITE_NAME

IMAGE = "reports/assets/hero/share.jpg"
IMAGE_ALT = f"{SITE_NAME}, under a photo of a cottage, path and shore traced over like shapes on a map"

TITLE = re.compile(r"<title>(.*?)</title>", re.S)
DESCRIPTION = re.compile(r'<meta name="description" content="([^"]*)">')


def share_tags(page, title, description):
    """title and description are already escaped"""
    # index.html is served at its directory's address
    url = BASE_URL + quote(re.sub(r"(^|/)index\.html$", r"\1", page))
    tags = [
        ("property", "og:type", "website"),
        ("property", "og:site_name", SITE_NAME),
        ("property", "og:title", title),
        ("property", "og:description", description),
        ("property", "og:url", url),
        ("property", "og:image", BASE_URL + IMAGE),
        ("property", "og:image:width", "1200"),
        ("property", "og:image:height", "630"),
        ("property", "og:image:alt", IMAGE_ALT),
        ("name", "twitter:card", "summary_large_image"),
    ]
    return "".join(f'\n  <meta {kind}="{name}" content="{value}">' for kind, name, value in tags if value)


def main(site_dir):
    with open(os.path.join(site_dir, "reports", "reports.json"), encoding="utf-8") as fp:
        # the summaries are HTML
        summaries = {r["slug"]: html.escape(html.unescape(re.sub(r"<[^>]+>", "", r["summary"]))) for r in json.load(fp)}

    changed = 0
    for page in pages(site_dir):
        path = os.path.join(site_dir, page)
        with open(path, encoding="utf-8") as fp:
            text = fp.read()
        title = TITLE.search(text)
        if not title or 'property="og:' in text:
            continue
        parts = page.split("/")
        summary = summaries.get(parts[1], "") if parts[0] == "reports" and len(parts) > 2 else ""
        own = DESCRIPTION.search(text)
        tags = share_tags(page, title.group(1).strip(), own.group(1) if own else summary)
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(text[:title.end()] + tags + text[title.end():])
        changed += 1
    print(f"Added share tags to {changed} pages")


if __name__ == "__main__":
    main(sys.argv[1])
