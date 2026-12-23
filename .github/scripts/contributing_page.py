"""
Publish CONTRIBUTING.md as a page of the site (contributing.html), and link to it from the home page.
Also puts the site's header, which every page has (src/page_layout.py) and which links to it, on the home page.

On the page, the links to report a problem on GitHub start with the address of the report the visitor came from.

Usage: python3 contributing_page.py <main checkout> <site directory>
Needs the markdown package.
"""

import html
import os
import re
import sys

import markdown

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.page_layout import SITE_NAME, page_title, site_footer, site_header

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
  <title>{page_title(title)}</title>
  <meta name="description" content="How to help improve the Isle of Man open data maps and reports, and OpenStreetMap.">
  <link rel="stylesheet" href="reports/assets/style.css">
</head>
<body>
  {site_header(root="")}
  <main class="page prose">
{body}
  </main>
  {site_footer(root="")}{SCRIPT}
</body>
</html>
"""


def update_home(path):
    with open(path, encoding="utf-8") as fp:
        page = fp.read()
    if '<p class="help">' not in page:
        # after the introduction
        page, count = re.subn(r'(<p class="lede">.*?</p>\n)', lambda m: m.group(1) + HOME_LINK, page, count=1, flags=re.S)
        if not count:
            raise SystemExit("Introduction not found in index.html")
    # the site's header, in place of any from before; the name in it is the page's heading, so it needs no other
    page = re.sub(r'\n  <header class="site-header">.*?</header>', "", page, flags=re.S)
    page, count = re.subn(r"<body>", lambda m: f'<body>\n  {site_header(root="", home=True)}', page, count=1)
    if not count:
        raise SystemExit("Body not found in index.html")
    page = page.replace(f"    <h1>{SITE_NAME}</h1>\n", "")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(page)


def main(main_dir, site_dir):
    with open(os.path.join(main_dir, "CONTRIBUTING.md"), encoding="utf-8") as fp:
        text = fp.read()
    with open(os.path.join(site_dir, "contributing.html"), "w", encoding="utf-8") as fp:
        fp.write(page_html(text))
    update_home(os.path.join(site_dir, "index.html"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
