"""
Header, footer and form of title shared by every page of the site

Used by the report pages (src/reports/page.py), and by the publish workflow for the home page and contributing.html
(.github/scripts/contributing_page.py), so this has no dependencies.
"""

SITE_NAME = "Isle of Man open data"


def page_title(title):
    """The <title> of any page but the home page, which has only the site's name. title is already escaped."""
    return f"{title} - {SITE_NAME}"


def site_header(root="../../", home=False):
    """
    Header with the site's name, linked to the home page, and the link to help improve the reports.

    root: path from the page to the top of the site. home: whether this is the home page, where the name is the heading.
    """
    tag = "h1" if home else "p"
    return f"""<header class="site-header">
    <{tag} class="site-name"><a href="{root}index.html">{SITE_NAME}</a></{tag}>
    <a class="help-link" href="{root}contributing.html">Help <span class="wide">improve this</span><span class="narrow">out</span></a>
  </header>"""


def site_footer(root="../../", updated=""):
    """Footer with when the page was last updated (HTML), if given, and a link to the providers and licences."""
    return f"""<footer class="site-footer">
    <span>{updated}</span>
    <a href="{root}index.html#sources"><span class="wide">Data providers and licences</span><span class="narrow">Data sources</span></a>
  </footer>"""
