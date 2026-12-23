from src.page_layout import page_title, site_header, site_footer
from src.reports.updated import updated_html

"""
Shared parts of the report pages

"""


def breadcrumbs(short_title):
    """
    Breadcrumbs of a page under a report's main page, which is linked by its short title. The main pages don't have
    any, as the site's header links to the list of reports, and highlights it.
    """
    return f'<p class="crumbs"><a href="../index.html">Reports</a> / <a href="index.html">{short_title}</a></p>'


def page_footer(updated):
    """The site's footer, with when the report was last updated."""
    return site_footer(updated=updated_html(updated))


def map_header(title, intro, crumbs=""):
    """
    Headers of a full-screen map page: the site's, then the report's.

    intro and crumbs (from breadcrumbs(), for a page under a report's main page) are HTML; title is already escaped.
    On wide screens the intro shows under the heading. On narrow screens it folds away behind an 'i' button and opens
    over the map, leaving the room for the map and its list. A long legend in the side panel also folds to its first few
    lines, on any screen, with a button to show the rest (both in assets/header.js). The page's state (filters and map
    view) is kept after # in its address by assets/hash.js, for the report's own script to use.
    """
    crumbs = f"{crumbs}\n        " if crumbs else ""
    return f"""{site_header()}
  <div class="report-header">
    <div class="head">
      <div>
        {crumbs}<h1>{title}</h1>
      </div>
      <button type="button" class="info-toggle" aria-expanded="false" aria-controls="intro"
              title="About this report" aria-label="About this report">i</button>
    </div>
    <div class="intro" id="intro">
      {intro}
    </div>
  </div>
  <script src="../assets/hash.js"></script>
  <script src="../assets/header.js"></script>"""
