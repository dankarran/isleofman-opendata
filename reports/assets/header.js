// The header, legend and locate button of a full-screen map page, shared by every map report (see map_header in src/reports/page.py).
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

// Adds a button under a map's zoom control that shows where you are: a dot, with a circle for how accurate it is. The
// browser asks for permission the first time. Called by each map's own script once it has made its map, as Leaflet is
// loaded after this.
function addLocateControl(map) {
  var ISLAND = L.latLngBounds([53.95, -5.0], [54.5, -4.2]);
  var control = L.control({position: "topleft"});
  var here = L.layerGroup().addTo(map);
  var button, message, timer;

  function say(text) {
    clearTimeout(timer);
    message.textContent = text;
    if (text) timer = setTimeout(function () { say(""); }, 6000);
  }
  function busy(on) {
    button.classList.toggle("locating", on);
    button.setAttribute("aria-busy", on);
  }

  control.onAdd = function () {
    var box = L.DomUtil.create("div", "leaflet-bar locate");
    button = L.DomUtil.create("a", "", box);
    button.href = "#";
    button.title = "Show my location";
    button.setAttribute("role", "button");
    button.setAttribute("aria-label", "Show my location");
    button.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" ' +
      'stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="6.5"/>' +
      '<circle cx="12" cy="12" r="2" fill="currentColor"/><path d="M12 1.5v4M12 18.5v4M1.5 12h4M18.5 12h4"/></svg>';
    message = L.DomUtil.create("span", "locate-message", box);
    message.setAttribute("role", "status");
    L.DomEvent.disableClickPropagation(box);
    L.DomEvent.on(button, "click", function (e) {
      L.DomEvent.preventDefault(e);
      if (button.classList.contains("locating")) return;
      say("");
      busy(true);
      map.locate({enableHighAccuracy: true, timeout: 15000, maximumAge: 30000});
    });
    return box;
  };
  control.addTo(map);

  map.on("locationfound", function (e) {
    busy(false);
    here.clearLayers();
    if (!ISLAND.contains(e.latlng)) {
      say("You don’t seem to be on the Isle of Man");
      return;
    }
    L.circle(e.latlng, {radius: e.accuracy, color: "#1a73e8", weight: 1, fillOpacity: 0.12, interactive: false}).addTo(here);
    L.circleMarker(e.latlng, {radius: 7, color: "#fff", weight: 2, fillColor: "#1a73e8", fillOpacity: 1, interactive: false}).addTo(here);
    pageHash.keepOut(map, e.latlng);
    // Close enough to see the streets around, or all of the circle if that's larger, without zooming out
    map.setView(e.latlng, Math.max(map.getZoom(), Math.min(16, map.getBoundsZoom(e.bounds))));
  });
  map.on("locationerror", function (e) {
    busy(false);
    say(e.code === 1 ? "Location is blocked in your browser’s settings" : "Couldn’t find your location");
  });
}
