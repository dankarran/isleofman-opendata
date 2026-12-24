"""
Add links to the site's icon (reports/assets/favicon) to the published site's pages.

Pages that already link to an icon are left alone.

Usage: python3 favicon_links.py <site directory>
"""

import os
import re
import sys

from sitemap import pages

FOLDER = "reports/assets/favicon/"

TITLE = re.compile(r"<title>.*?</title>", re.S)
ICON = re.compile(r'<link rel="icon"')


def favicon_links(page):
    folder = "../" * page.count("/") + FOLDER
    return "".join(f"\n  <link {attributes}>" for attributes in [
        f'rel="icon" href="{folder}favicon-32.png" sizes="32x32" type="image/png"',
        f'rel="icon" href="{folder}favicon.svg" type="image/svg+xml"',
        f'rel="apple-touch-icon" href="{folder}apple-touch-icon.png"',
    ])


def main(site_dir):
    changed = 0
    for page in pages(site_dir):
        path = os.path.join(site_dir, page)
        with open(path, encoding="utf-8") as fp:
            text = fp.read()
        title = TITLE.search(text)
        if not title or ICON.search(text):
            continue
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(text[:title.end()] + favicon_links(page) + text[title.end():])
        changed += 1
    print(f"Added icon links to {changed} pages")


if __name__ == "__main__":
    main(sys.argv[1])
