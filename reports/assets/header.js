// The header and legend of a full-screen map page, shared by every map report (see map_header in src/reports/page.py).
// Loaded straight after the header, before the rest of the page.

// On narrow screens the report's intro is folded away behind the 'i' button
document.querySelector(".info-toggle").addEventListener("click", function () {
  this.setAttribute("aria-expanded", document.body.classList.toggle("show-intro"));
});
// A long legend folds, with a button under it to show it all, to leave room for the list below. On narrow screens it
// folds to its first three lines, unless it is only a little longer, as folding it would hide next to nothing. On
// wider ones, where there is a row for each entry, it folds to its first few rows if it takes more than a third of
// the side panel. A folded legend scrolls, and has its ticked entries first.
document.addEventListener("DOMContentLoaded", function () {
  var narrow = window.matchMedia("(max-width: 700px)");
  document.querySelectorAll("aside .legend").forEach(function (legend) {
    var aside = legend.closest("aside");
    var button = document.createElement("button");
    button.type = "button";
    button.className = "legend-toggle";
    button.setAttribute("aria-expanded", "false");
    legend.after(button);
    // The height of the rows that fit whole within a height, so none is cut through
    function wholeRows(height) {
      var top = legend.getBoundingClientRect().top - legend.scrollTop;
      var ends = Array.from(legend.querySelectorAll("label, :scope > *"))
        .filter(function (row) { return row.tagName === "LABEL" || !row.querySelector("label"); })
        .map(function (row) { return Math.ceil(row.getBoundingClientRect().bottom - top) + 2; });
      return Math.max.apply(null, ends.filter(function (end) { return end <= height; }).concat(Math.min.apply(null, ends)));
    }
    // Puts the ticked entries first while folded, between any heading and note. Only done as the legend folds or is
    // redrawn, not as entries are ticked, so they don't move from under the pointer.
    var ordered = null;
    function order(folded) {
      var first = folded ? legend.querySelector("label") : null;
      if (first === ordered) return;
      ordered = first;
      var entries = false;
      Array.from(legend.children).forEach(function (row) {
        var box = row.querySelector("input[type=checkbox]");
        entries = entries || !!box;
        row.style.order = !folded ? "" : box ? (box.checked ? 1 : 2) : entries ? 3 : 0;
      });
      legend.scrollTop = 0;
    }
    function check() {
      var style = getComputedStyle(legend);
      var folded = parseFloat(style.fontSize) * 4.6 + parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
      var foldable = legend.scrollHeight > (narrow.matches ? folded * 1.6 : aside.clientHeight / 3);
      var open = legend.classList.contains("open");
      legend.classList.toggle("folded", foldable && !open);
      legend.classList.toggle("unfolded", foldable && open);
      order(foldable && !open);
      legend.style.maxHeight = foldable && !open && !narrow.matches ? wholeRows(aside.clientHeight / 5) + "px" : "";
      button.hidden = !foldable;
      button.textContent = open ? "Show fewer ▴" : "Show all ▾";
    }
    button.addEventListener("click", function () {
      button.setAttribute("aria-expanded", legend.classList.toggle("open"));
      check();
    });
    new MutationObserver(check).observe(legend, {childList: true, subtree: true, characterData: true});
    var resized = new ResizeObserver(check);
    resized.observe(legend);
    resized.observe(aside);
    narrow.addEventListener("change", check);
    check();
  });
});
