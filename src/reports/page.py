from src.reports.updated import updated_html

"""
Shared parts of the report pages

"""


# To the page made from CONTRIBUTING.md by the publish workflow, in the breadcrumbs of every report page
HELP_LINK = '<a class="help-link" href="../../contributing.html">Help <span class="wide">improve this</span><span class="narrow">out</span></a>'


def breadcrumbs(short_title=""):
    """
    Breadcrumbs of a page that isn't a map, with the link to help improve the reports.

    short_title: the report's, linked to its main page, for any page other than that one.
    """
    report = f' / <a href="index.html">{short_title}</a>' if short_title else ""
    return f'<p class="crumbs"><a href="../../index.html">Isle of Man open data</a>{report} {HELP_LINK}</p>'


def map_header(crumbs, title, updated, intro):
    """
    Header of a full-screen map page.

    crumbs and intro are HTML; title is already escaped. On wide screens the intro shows under the
    heading. On narrow screens it folds away behind an 'i' button and opens over the map, leaving
    the room for the map and its list. A long legend in the side panel also folds to its first few
    lines, on any screen, with a button to show the rest (both in assets/header.js). The page's state (filters and map
    view) is kept after # in its address by assets/hash.js, for the report's own script to use.
    """
    return f"""<header>
    <div class="head">
      <div>
        <p class="crumbs">{crumbs} {HELP_LINK}</p>
        <h1>{title}</h1>
      </div>
      <button type="button" class="info-toggle" aria-expanded="false" aria-controls="intro"
              title="About this report" aria-label="About this report">i</button>
    </div>
    <div class="intro" id="intro">
      {updated_html(updated)}
      {intro}
    </div>
  </header>
  <script src="../assets/hash.js"></script>
  <script src="../assets/header.js"></script>"""
