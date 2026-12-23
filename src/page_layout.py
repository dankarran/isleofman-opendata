"""
Header, footer and form of title shared by every page of the site

Used by the report pages (src/reports/page.py), and by the publish workflow for the site's other pages
(.github/scripts/site_pages.py and contributing_page.py), so this has no dependencies.
"""

SITE_NAME = "Isle of Man open data"


def page_title(title):
    """The <title> of any page but the home page, which has only the site's name. title is already escaped."""
    return f"{title} - {SITE_NAME}"


def site_header(root="../../", section="Reports", index=False, home=False):
    """
    Header with the site's name, linked to the home page, and links to the site's sections.

    root: path from the page to the top of the site. section: the one the page is in (Reports, Datasets or Help), which
    is highlighted, and index: whether it's the section's own page. home: whether this is the home page, which is in no
    section, and where the name is the heading.
    """
    tag = "h1" if home else "p"

    def link(name, path, text, page):
        current = "" if home or name != section else ' aria-current="page"' if page else ' aria-current="true"'
        return f'<a href="{root}{path}"{current}>{text}</a>'

    links = "\n      ".join([
        link("Reports", "reports/index.html", "Reports", index),
        link("Datasets", "datasets/index.html", "Datasets", index),
        link("Help", "contributing.html", 'Help<span class="wide"> improve this</span>', True),
    ])
    return f"""<header class="site-header">
    <{tag} class="site-name"><a href="{root}index.html">{SITE_NAME}</a></{tag}>
    <nav>
      {links}
    </nav>
  </header>"""


def site_footer(root="../../", updated=""):
    """Footer with when the page was last updated (HTML), if given, and a link to the providers and licences."""
    return f"""<footer class="site-footer">
    <span>{updated}</span>
    <a href="{root}index.html#sources"><span class="wide">Data providers and licences</span><span class="narrow">Data sources</span></a>
  </footer>"""
