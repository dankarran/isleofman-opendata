"""
Publish CONTRIBUTING.md as a page of the site (contributing.html), which every page's header links to.

On the page, the list of links to its sections becomes a row of cards, each with a picture of someone it might suit, and
the links to report a problem on GitHub start with the address of the report or list the visitor came from.

Usage: python3 contributing_page.py <main checkout> <site directory>
Needs the markdown package.
"""

import html
import os
import re
import sys

import markdown

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.page_layout import page_title, site_footer, site_header

# The picture on the card for each section, in reports/assets/personas/
PERSONAS = {
    "i-know-something": "local.webp",
    "i-spotted-a-mistake": "spotter.webp",
    "i-have-10-minutes-at-home": "home-mapper.webp",
    "im-going-for-a-walk": "walker.webp",
}
# An item in the list of sections: a link to one, and any text after it
SECTION_ITEM = r'<li><a href="#([^"]+)">(.*?)</a>(.*?)</li>'

# The report, or list of reports or datasets, someone came from, for the page's line in a new GitHub issue
SCRIPT = """
  <script>
    if (["reports/", "datasets/"].some((dir) => document.referrer.startsWith(new URL(dir, location.href).href))) {
      document.querySelectorAll('a[href*="/issues/new?"]').forEach((a) => {
        const url = new URL(a.href);
        const body = url.searchParams.get("body") || "";
        url.searchParams.set("body", body.replace("Page or dataset: ", () => `Page or dataset: ${document.referrer}`));
        a.href = url.href;
      });
    }
  </script>"""


def section_card(match):
    section, name, rest = match.groups()
    rest = rest.lstrip(" ,")
    picture = PERSONAS.get(section)
    # the picture is only decoration, so it has no alt text
    image = f'<img src="reports/assets/personas/{picture}" alt="" width="480" height="398">' if picture else ""
    detail = f" <span>{rest}</span>" if rest else ""
    return f'<li><a href="#{section}">{image}<strong>{name}</strong>{detail}</a></li>'


def section_cards(body):
    """Make cards of the list where every item starts with a link to a section."""
    return re.sub(
        rf"<ul>(\s*(?:{SECTION_ITEM}\s*)+)</ul>",
        lambda m: f'<ul class="personas">{re.sub(SECTION_ITEM, section_card, m.group(1))}</ul>',
        body,
        count=1,
    )


def page_html(text):
    # the reports are on the same site, so link to them relatively
    body = markdown.markdown(text, extensions=["toc", "sane_lists"])
    body = body.replace('href="https://dankarran.github.io/isleofman-opendata/', 'href="')
    body = section_cards(body)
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
  {site_header(root="", section="Help")}
  <main class="page prose">
{body}
  </main>
  {site_footer(root="")}{SCRIPT}
</body>
</html>
"""


def main(main_dir, site_dir):
    with open(os.path.join(main_dir, "CONTRIBUTING.md"), encoding="utf-8") as fp:
        text = fp.read()
    with open(os.path.join(site_dir, "contributing.html"), "w", encoding="utf-8") as fp:
        fp.write(page_html(text))


if __name__ == "__main__":
    main(*sys.argv[1:3])
