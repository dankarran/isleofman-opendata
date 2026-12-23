"""
Write sitemap.xml for the published site, listing its HTML pages.

Pages that only send visitors on to another address are left out. Report pages are dated from
reports/reports.json, and the list of them from the most recently updated report.

Usage: python3 sitemap.py <site directory>
"""

import json
import os
import re
import sys
from urllib.parse import quote
from xml.sax.saxutils import escape

OWNER, NAME = os.environ.get("GITHUB_REPOSITORY", "dankarran/isleofman-opendata").split("/")
BASE_URL = f"https://{OWNER.lower()}.github.io/{NAME}/"

REDIRECT = re.compile(r'<meta\s+http-equiv="refresh"', re.I)


def pages(site_dir):
    """Paths of the site's pages, relative to its directory."""
    for root, dirs, files in os.walk(site_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.endswith(".html"):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8") as fp:
                if REDIRECT.search(fp.read()):
                    continue
            yield os.path.relpath(path, site_dir).replace(os.sep, "/")


def last_modified(page, updated):
    if page == "reports/index.html":
        return max(updated.values(), default=None)
    parts = page.split("/")
    return updated.get(parts[1]) if parts[0] == "reports" and len(parts) > 2 else None


def main(site_dir):
    with open(os.path.join(site_dir, "reports", "reports.json"), encoding="utf-8") as fp:
        updated = {r["slug"]: r["updated"] for r in json.load(fp) if r.get("updated")}

    entries = []
    for page in pages(site_dir):
        # index.html is served at its directory's address
        url = BASE_URL + quote(re.sub(r"(^|/)index\.html$", r"\1", page))
        date = last_modified(page, updated)
        lastmod = f"<lastmod>{escape(date)}</lastmod>" if date else ""
        entries.append((url, f"  <url><loc>{escape(url)}</loc>{lastmod}</url>\n"))

    with open(os.path.join(site_dir, "sitemap.xml"), "w", encoding="utf-8") as fp:
        fp.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                 + "".join(entry for _, entry in sorted(entries))
                 + "</urlset>\n")
    print(f"Listed {len(entries)} pages in sitemap.xml")


if __name__ == "__main__":
    main(sys.argv[1])
