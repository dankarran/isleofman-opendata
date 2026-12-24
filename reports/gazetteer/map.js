// Map and street list for one place in the gazetteer report.
// Expects a global DATA = {place, boundary, others, streets, roads} written by src/reports/gazetteer.py

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

const COLOUR = "#0b5cad";
const SELECTED = "#d7191c";
const MAJOR = ["trunk", "primary", "primary_link", "secondary", "tertiary"];
const PATHS = ["footway", "cycleway", "path", "steps", "bridleway"];
const weight = (p) => (MAJOR.includes(p.highway) ? 6 : PATHS.includes(p.highway) ? 2.5 : 4);
const dash = (p) => (PATHS.includes(p.highway) ? "4 4" : null);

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

// Markers for the other places, each a link to its page (as in the Manx street names report)
map.createPane("places");
map.getPane("places").style.zIndex = 640;  // above the roads, below the labels (Leaflet's tooltip pane, 650) and popups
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

const fmtLength = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${m} m`);

function popup(street, p) {
  const rows = [
    ["Manx name", street.name_gv.join(" / ")],
    ["Also known as", street.alt_name.join(" / ")],
    ["Road number", street.ref.join(", ")],
    ["Length", fmtLength(street.length_m)],
    ["OSM ways", street.ways + (street.parts > 1 ? ` (in ${street.parts} separate parts)` : "")],
  ].filter(([, v]) => v).map(([k, v]) => `<tr><th>${k}</th><td>${esc(v)}</td></tr>`).join("");
  return `<strong>${esc(street.name)}</strong><table>${rows}</table>
    <p class="links">This way (${esc(p.highway)}):
      <a href="https://www.openstreetmap.org/way/${p.osm_id}" target="_blank" rel="noopener">OSM</a> ·
      <a href="https://www.openstreetmap.org/edit?way=${p.osm_id}" target="_blank" rel="noopener">Edit</a></p>`;
}

// One list of layers per street
const layersByStreet = DATA.streets.map(() => []);
L.geoJSON(DATA.roads, {
  renderer: L.canvas({tolerance: 6}),
  style: (f) => ({color: COLOUR, weight: weight(f.properties), dashArray: dash(f.properties), opacity: 0.85}),
  onEachFeature: (f, layer) => {
    layersByStreet[f.properties.street].push(layer);
    layer.on("click", (e) => {
      select(f.properties.street, false);
      L.popup().setLatLng(e.latlng).setContent(popup(DATA.streets[f.properties.street], f.properties)).openOn(map);
    });
  },
}).addTo(map);

const list = document.getElementById("streets");
const items = DATA.streets.map((s, i) => {
  const li = document.createElement("li");
  li.id = `street-${s.id}`;
  li.dataset.search = [s.name, ...s.name_gv, ...s.alt_name, ...s.ref].join(" ").toLowerCase();
  const extra = [s.ref.join(", "), s.path ? "path" : "", fmtLength(s.length_m)].filter(Boolean).join(" · ");
  li.innerHTML = `<span><strong>${esc(s.name)}</strong>` +
    (s.name_gv.length ? `<br><span class="gv">${esc(s.name_gv.join(" / "))}</span>` : "") +
    (s.parts > 1 ? `<br><span class="muted">In ${s.parts} separate parts</span>` : "") +
    `</span><span class="muted">${esc(extra)}</span>`;
  li.addEventListener("click", () => select(i, true));
  list.appendChild(li);
  return li;
});

let selected = null;
function select(i, zoom) {
  if (selected !== null) {
    layersByStreet[selected].forEach((l) => l.setStyle({color: COLOUR, weight: weight(l.feature.properties)}));
    items[selected].classList.remove("selected");
  }
  selected = i;
  const layers = layersByStreet[i];
  layers.forEach((l) => {
    l.setStyle({color: SELECTED, weight: weight(l.feature.properties) + 3});
    l.bringToFront();
  });
  items[i].classList.add("selected");
  items[i].scrollIntoView({block: "nearest"});
  pageHash.setMain(DATA.streets[i].id);
  if (zoom) {
    const [s, w, n, e] = DATA.streets[i].bounds;
    map.fitBounds([[s, w], [n, e]], {maxZoom: 18, padding: [30, 30]});
  }
}

// Open at a street given after # in the address, e.g. ramsey.html#poyll-dooey-road. The filter text (q=) and
// the map view are kept there too (see assets/hash.js); any other text after # is the filter text.
const linked = pageHash.search((v) => DATA.streets.some((s) => s.id === v));
const fromHash = DATA.streets.findIndex((s) => s.id === linked);
if (fromHash >= 0) select(fromHash, true);

document.getElementById("filter").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  items.forEach((li) => {
    li.hidden = q && !li.dataset.search.includes(q);
  });
});
pageHash.input("q", document.getElementById("filter"));
pageHash.map(map);
