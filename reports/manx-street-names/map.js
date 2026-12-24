// Map and street list for one place in the Manx street names report.
// Expects a global DATA = {place, boundary, others, roads} written by src/reports/manx_street_names.py

const STATUS = {
  "manx": {label: "Manx name in OSM", colour: "#1a9641"},
  "signed-missing": {label: "Manx name signed, not yet in OSM", colour: "#fdae61"},
  "missing": {label: "No Manx name in OSM", colour: "#d7191c"},
  "unsigned": {label: "No Manx name signed", colour: "#8c8c8c"},
};

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

const place = DATA.place;
document.getElementById("stats").textContent =
  `${place.manx_names} of ${place.names} streets have a Manx name in OSM ` +
  `(${place.manx_pct}% of ${place.length_km} km of road).`;

const map = L.map("map");
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

// The place's boundary or outline, if it has one in OpenStreetMap (null if its area is based on distance)
const bounds = L.geoJSON(DATA.roads).getBounds();
if (DATA.boundary) {
  const boundary = L.geoJSON(DATA.boundary, {
    style: {color: "#333", weight: 2, dashArray: "6 4", fill: false},
    interactive: false,
  }).addTo(map);
  bounds.extend(boundary.getBounds());
}
map.fitBounds(bounds, {maxZoom: 17, padding: [20, 20]});

// Markers for the other places in the report. Each dot is a plain link to the
// place's page, so a tap follows it natively on touch screens without relying
// on Leaflet's click handling.
map.createPane("places");
map.getPane("places").style.zIndex = 640;  // above the roads, below the labels (Leaflet's tooltip pane, 650) and popups
// Names show on hover only where the device can hover: on touch screens a hover
// label can make iOS treat the first tap as a hover.
const canHover = window.matchMedia("(hover: hover)").matches;
const dotSize = canHover ? 16 : 22;
(DATA.others || []).forEach((p) => {
  const label = p.name_gv && p.name_gv !== p.name ? `${p.name} / ${p.name_gv}` : p.name;
  const icon = L.divIcon({
    className: "place-dot",
    html: `<a href="${encodeURIComponent(p.slug)}.html" aria-label="${esc(label)}"></a>`,
    iconSize: [dotSize, dotSize],
  });
  const marker = L.marker([p.lat, p.lon], {icon, pane: "places", keyboard: false}).addTo(map);
  if (canHover) {
    marker.bindTooltip(esc(label), {direction: "right", offset: [dotSize / 2, 0], className: "place-label"});
  }
});

function popup(p) {
  const rows = ["name", "name:en", "name:gv", "name:gv:signed", "alt_name", "ref", "highway"]
    .filter((k) => p[k])
    .map((k) => `<tr><th>${k}</th><td>${esc(p[k])}</td></tr>`).join("");
  return `<strong>${esc(p.name)}</strong>
    <div class="status" style="color:${STATUS[p.status].colour}">${STATUS[p.status].label}</div>
    <table>${rows}</table>`;
}

function links(p, latlng) {
  const lat = latlng.lat.toFixed(6), lon = latlng.lng.toFixed(6);
  return `<p class="links">
    <a href="https://www.openstreetmap.org/way/${p.osm_id}" target="_blank" rel="noopener">OSM</a> ·
    <a href="https://www.openstreetmap.org/edit?way=${p.osm_id}" target="_blank" rel="noopener">Edit</a> ·
    <a href="https://www.mapillary.com/app/?lat=${lat}&lng=${lon}&z=18" target="_blank" rel="noopener">Mapillary</a> ·
    <a href="https://www.openstreetmap.org/note/new?lat=${lat}&lon=${lon}#map=19/${lat}/${lon}" target="_blank"
       rel="noopener" class="add-note" data-text="${esc(noteText(p))}">Add note</a></p>
    <p class="muted note-hint" hidden>Note text copied - paste it into the note.</p>`;
}

// OSM's new-note page can't be prefilled, so copy a starter text to paste in
function noteText(p) {
  return `${p.name} (https://osm.org/way/${p.osm_id}): Manx name on sign: `;
}

map.on("popupopen", (e) => {
  const el = e.popup.getElement();
  const link = el.querySelector(".add-note");
  if (!link) return;
  link.addEventListener("click", () => {
    if (!navigator.clipboard) return;  // not available on file:// pages
    navigator.clipboard.writeText(link.dataset.text).then(() => {
      el.querySelector(".note-hint").hidden = false;
    }).catch(() => {});
  });
});

const byName = new Map();
const roads = L.geoJSON(DATA.roads, {
  // canvas renderer copes well with many lines and lets clicks land near a road
  renderer: L.canvas({tolerance: 6}),
  style: (f) => ({color: STATUS[f.properties.status].colour, weight: 5, opacity: 0.85}),
  onEachFeature: (f, layer) => {
    layer.on("click", (e) => {
      L.popup().setLatLng(e.latlng).setContent(popup(f.properties) + links(f.properties, e.latlng)).openOn(map);
    });
    if (!byName.has(f.properties.name)) byName.set(f.properties.name, []);
    byName.get(f.properties.name).push(layer);
  },
}).addTo(map);

// Legend with counts by length
const lengthBy = {};
DATA.roads.features.forEach((f) => {
  lengthBy[f.properties.status] = (lengthBy[f.properties.status] || 0) + f.properties.length_m;
});
document.getElementById("legend").innerHTML = Object.entries(STATUS)
  .filter(([k]) => lengthBy[k])
  .map(([k, s]) => `<div><span class="swatch" style="background:${s.colour}"></span>${s.label}
    <span class="muted">${(lengthBy[k] / 1000).toFixed(1)} km</span></div>`).join("");

// Street list: one entry per name, with how many of its ways have name:gv
const list = document.getElementById("streets");
const streets = [...byName.entries()].sort((a, b) => a[0].localeCompare(b[0]));
streets.forEach(([name, layers]) => {
  const done = layers.filter((l) => ["manx", "unsigned"].includes(l.feature.properties.status)).length;
  const state = done === layers.length ? "complete" : done === 0 ? "none" : "partial";
  const gv = [...new Set(layers.map((l) => l.feature.properties["name:gv"]).filter(Boolean))].join(" / ");
  const li = document.createElement("li");
  li.className = state;
  li.dataset.search = `${name} ${gv}`.toLowerCase();
  li.innerHTML = `<span class="dot"></span><span><strong>${esc(name)}</strong>` +
    (gv ? `<br><span class="gv">${esc(gv)}</span>` : "") + `</span>` +
    (state === "partial" ? `<span class="muted">${done}/${layers.length}</span>` : "");
  li.addEventListener("click", () => {
    const group = L.featureGroup(layers);
    map.fitBounds(group.getBounds(), {maxZoom: 18, padding: [30, 30]});
    layers.forEach((l) => {
      l.setStyle({weight: 9});
      l.bringToFront();
      setTimeout(() => l.setStyle({weight: 5}), 2000);
    });
  });
  list.appendChild(li);
});

document.getElementById("filter").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  list.querySelectorAll("li").forEach((li) => {
    li.hidden = q && !li.dataset.search.includes(q);
  });
});

// The filter text (q=, or any text after #) and the map view are kept in the address (see assets/hash.js)
pageHash.search();
pageHash.input("q", document.getElementById("filter"));
pageHash.map(map);
