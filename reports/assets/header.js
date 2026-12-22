// The header and legend of a full-screen map page, shared by every map report (see map_header in src/reports/page.py).
// Loaded straight after the header, before the rest of the page.

// On narrow screens the report's intro is folded away behind the 'i' button
document.querySelector(".info-toggle").addEventListener("click", function () {
  this.setAttribute("aria-expanded", document.body.classList.toggle("show-intro"));
});
// On narrow screens a long legend folds to its first three lines, with a button under it to show it all.
// One that is only a little longer stays open, as folding it would hide next to nothing.
document.addEventListener("DOMContentLoaded", function () {
  var narrow = window.matchMedia("(max-width: 700px)");
  document.querySelectorAll("aside .legend").forEach(function (legend) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "legend-toggle";
    button.setAttribute("aria-expanded", "false");
    legend.after(button);
    function check() {
      var style = getComputedStyle(legend);
      var folded = parseFloat(style.fontSize) * 4.6 + parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
      var foldable = narrow.matches && legend.scrollHeight > folded * 1.6;
      var open = legend.classList.contains("open");
      legend.classList.toggle("folded", foldable && !open);
      button.hidden = !foldable;
      button.textContent = open ? "Show fewer ▴" : "Show all ▾";
    }
    button.addEventListener("click", function () {
      button.setAttribute("aria-expanded", legend.classList.toggle("open"));
      check();
    });
    new MutationObserver(check).observe(legend, {childList: true, subtree: true, characterData: true});
    new ResizeObserver(check).observe(legend);
    narrow.addEventListener("change", check);
    check();
  });
});
