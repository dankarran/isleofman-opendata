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

// Adds a button under a map's zoom control that shows where you are: a dot, with a circle for how accurate it is, which
// keeps up as you move until the button is pressed again. The map follows the dot until you drag it or go to something
// else on it. The dot then still moves, and if it's out of view the button goes back to it instead of turning it off.
// The browser asks for permission the first time. While it's on, the page's address has locate=on, and a page opened
// with that turns it on. If the address has a view or an open popup too, the map stays there. Called by each map's own script once it has made its map, as Leaflet
// is loaded after this.
function addLocateControl(map) {
  var ISLAND = L.latLngBounds([53.95, -5.0], [54.5, -4.2]);
  var control = L.control({position: "topleft"});
  var here = L.layerGroup();
  var circle = L.circle([0, 0], {radius: 0, color: "#1a73e8", weight: 1, fillOpacity: 0.12, interactive: false});
  var dot = L.circleMarker([0, 0], {radius: 7, color: "#fff", weight: 2, fillColor: "#1a73e8", fillOpacity: 1, interactive: false});
  var button, message, timer;
  var on = false;         // watching for the position
  var position = null;    // the last one found since it was turned on
  var following = false;  // the map moves with it
  var ownMove = false;    // the map is being moved from here

  function say(text) {
    clearTimeout(timer);
    message.textContent = text;
    if (text) timer = setTimeout(function () { say(""); }, 6000);
  }
  function outOfView() {
    return !!position && !map.getBounds().contains(position);
  }
  function show() {
    var label = !on ? "Show my location" : outOfView() ? "Go back to my location" : "Stop showing my location";
    button.classList.toggle("locating", on && !position);
    button.classList.toggle("on", on && !!position);
    button.classList.toggle("following", on && !!position && following);
    button.setAttribute("aria-busy", on && !position);
    button.setAttribute("aria-label", label);
    button.title = label;
  }
  function start(stay) {
    on = true;
    following = !stay;
    position = null;
    pageHash.set("locate", "on");
    say("");
    show();
    map.locate({watch: true, enableHighAccuracy: true, timeout: 15000, maximumAge: 5000});
  }
  function stop(why) {
    map.stopLocate();
    pageHash.release(map);
    pageHash.set("locate", "");
    on = following = false;
    position = null;
    here.clearLayers().remove();
    say(why || "");
    show();
  }
  function unfollow() {
    if (!following || !position) return;
    following = false;
    show();
  }
  function goTo(latlng, zoom) {
    ownMove = true;
    map.setView(latlng, zoom);
    ownMove = false;
  }

  control.onAdd = function () {
    var box = L.DomUtil.create("div", "leaflet-bar locate");
    button = L.DomUtil.create("a", "", box);
    button.href = "#";
    button.setAttribute("role", "button");
    button.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" ' +
      'stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="6.5"/>' +
      '<circle cx="12" cy="12" r="2" fill="currentColor"/><path d="M12 1.5v4M12 18.5v4M1.5 12h4M18.5 12h4"/></svg>';
    message = L.DomUtil.create("span", "locate-message", box);
    message.setAttribute("role", "status");
    L.DomEvent.disableClickPropagation(box);
    L.DomEvent.on(button, "click", function (e) {
      L.DomEvent.preventDefault(e);
      if (!on) start();
      else if (outOfView()) {
        following = true;
        goTo(position, map.getZoom());
        show();
      } else stop();
    });
    show();
    return box;
  };
  control.addTo(map);

  map.on("locationfound", function (e) {
    if (!on) return;
    if (!ISLAND.contains(e.latlng)) {
      stop("You don’t seem to be on the Isle of Man");
      return;
    }
    var first = !position;
    position = e.latlng;
    circle.setLatLng(position).setRadius(e.accuracy);
    dot.setLatLng(position);
    if (first) here.addLayer(circle).addLayer(dot).addTo(map);
    pageHash.keepOut(map, position);
    // At first, close enough to see the streets around, or all of the circle if that's larger, without zooming out.
    // After that at whatever zoom you choose, and not for the small shifts there are while standing still.
    if (first && following) goTo(position, Math.max(map.getZoom(), Math.min(16, map.getBoundsZoom(e.bounds))));
    else if (following && map.latLngToContainerPoint(position).distanceTo(map.getSize().divideBy(2)) > 20) {
      goTo(position, map.getZoom());
    }
    show();
  });
  map.on("locationerror", function (e) {
    if (!on) return;
    // Once found, a gap in the signal is waited out
    if (e.code === 1) stop("Location is blocked in your browser’s settings");
    else if (!position) stop("Couldn’t find your location");
  });

  map.once("pagehashready", function () {
    if (on || pageHash.get("locate") !== "on") return;
    start(!!pageHash.view() || pageHash.has("open") || !!(map._popup && map._popup.isOpen()));
  });

  // Leave the map alone once you drag it, open something or go somewhere else, such as by choosing from the list
  map.on("dragstart popupopen", unfollow);
  map.on("moveend", function () {
    if (!position || ownMove) return;
    var size = map.getSize();
    if (map.latLngToContainerPoint(position).distanceTo(size.divideBy(2)) > Math.min(size.x, size.y) / 4) unfollow();
    show();
  });
}
