from src.reports.updated import updated_html

"""
Shared parts of the report pages

"""


def map_header(crumbs, title, updated, intro):
    """
    Header of a full-screen map page.

    crumbs and intro are HTML; title is already escaped. On wide screens the intro shows under the
    heading. On narrow screens it folds away behind an 'i' button and opens over the map, leaving
    the room for the map and its list. A long legend in the side panel also folds to three lines
    there, with a button to show the rest. The page's state (filters and map view) is kept after # in its
    address by assets/hash.js, for the report's own script to use.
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
  <script src="../assets/hash.js"></script>
  <script>
    document.querySelector(".info-toggle").addEventListener("click", function () {{
      this.setAttribute("aria-expanded", document.body.classList.toggle("show-intro"));
    }});
    // On narrow screens a long legend folds to its first three lines, with a button under it to show it all.
    // One that is only a little longer stays open, as folding it would hide next to nothing.
    document.addEventListener("DOMContentLoaded", function () {{
      var narrow = window.matchMedia("(max-width: 700px)");
      document.querySelectorAll("aside .legend").forEach(function (legend) {{
        var button = document.createElement("button");
        button.type = "button";
        button.className = "legend-toggle";
        button.setAttribute("aria-expanded", "false");
        legend.after(button);
        function check() {{
          var style = getComputedStyle(legend);
          var folded = parseFloat(style.fontSize) * 4.6 + parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
          var foldable = narrow.matches && legend.scrollHeight > folded * 1.6;
          var open = legend.classList.contains("open");
          legend.classList.toggle("folded", foldable && !open);
          button.hidden = !foldable;
          button.textContent = open ? "Show fewer \u25B4" : "Show all \u25BE";
        }}
        button.addEventListener("click", function () {{
          button.setAttribute("aria-expanded", legend.classList.toggle("open"));
          check();
        }});
        new MutationObserver(check).observe(legend, {{childList: true, subtree: true, characterData: true}});
        new ResizeObserver(check).observe(legend);
        narrow.addEventListener("change", check);
        check();
      }});
    }});
  </script>"""
