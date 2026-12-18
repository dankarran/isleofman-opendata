from src.reports.updated import updated_html

"""
Shared parts of the report pages

"""


def map_header(crumbs, title, updated, intro):
    """
    Header of a full-screen map page.

    crumbs and intro are HTML; title is already escaped. On wide screens the intro shows under the
    heading. On narrow screens it folds away behind an 'i' button and opens over the map, leaving
    the room for the map and its list.
    """
    return f"""<header>
    <div class="head">
      <div>
        <p class="crumbs">{crumbs}</p>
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
  <script>
    document.querySelector(".info-toggle").addEventListener("click", function () {{
      this.setAttribute("aria-expanded", document.body.classList.toggle("show-intro"));
    }});
  </script>"""
