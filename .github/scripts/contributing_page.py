"""
Publish CONTRIBUTING.md as a page of the site (contributing.html), and link to it from the home page.
The reports link to it from their headers (help_link in src/reports/page.py).

On the page, the links to report a problem on GitHub start with the address of the report the visitor came from.

Usage: python3 contributing_page.py <main checkout> <site directory>
Needs the markdown package.
"""

import html
import os
import re
import sys

import markdown

HOME_LINK = """    <p class="help"><a href="contributing.html">Help improve this</a>: share what you know, tell us about a mistake,
      or add to the map.</p>
"""

# The report someone came from, for the page's line in a new GitHub issue
SCRIPT = """
  <script>
    if (document.referrer.startsWith(new URL("reports/", location.href).href)) {
      document.querySelectorAll('a[href*="/issues/new?"]').forEach((a) => {
        const url = new URL(a.href);
        const body = url.searchParams.get("body") || "";
        url.searchParams.set("body", body.replace("Page or dataset: ", () => `Page or dataset: ${document.referrer}`));
        a.href = url.href;
      });
    }
  </script>"""


def page_html(text):
    # the reports are on the same site, so link to them relatively
    body = markdown.markdown(text, extensions=["toc", "sane_lists"])
    body = body.replace('href="https://dankarran.github.io/isleofman-opendata/', 'href="')
    title = html.escape(re.search(r"^# (.+)$", text, re.M).group(1))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}: Isle of Man open data</title>
  <meta name="description" content="How to help improve the Isle of Man open data maps and reports, and OpenStreetMap.">
  <link rel="stylesheet" href="reports/assets/style.css">
</head>
<body>
  <main class="page prose">
    <p class="crumbs"><a href="index.html">Isle of Man open data</a></p>
{body}
  </main>{SCRIPT}
</body>
</html>
"""


def link_home(path):
    with open(path, encoding="utf-8") as fp:
        page = fp.read()
    if 'href="contributing.html"' in page:
        return
    # after the introduction
    page, count = re.subn(r'(<p class="lede">.*?</p>\n)', lambda m: m.group(1) + HOME_LINK, page, count=1, flags=re.S)
    if not count:
        raise SystemExit("Introduction not found in index.html")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(page)


def main(main_dir, site_dir):
    with open(os.path.join(main_dir, "CONTRIBUTING.md"), encoding="utf-8") as fp:
        text = fp.read()
    with open(os.path.join(site_dir, "contributing.html"), "w", encoding="utf-8") as fp:
        fp.write(page_html(text))
    link_home(os.path.join(site_dir, "index.html"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
