// Map and list for the registered buildings report.
// Expects a global DATA = {summary, buildings} written by src/reports/registered_buildings.py

const CATEGORY = {
  "wikidata": {label: "Mapped in OSM, with Wikidata", colour: "#1a9641"},
  "mapped": {label: "Mapped in OSM, no Wikidata", colour: "#fdae61"},
  "unmapped": {label: "Not yet mapped in OSM", colour: "#d7191c"},
  "deregistered": {label: "De-registered", colour: "#8c8c8c"},
  "osm-only": {label: "In OSM, not in the register", colour: "#7b3294"},
};
// building outlines are drawn from this zoom; below it, dots
const OUTLINE_ZOOM = 16;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const link = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const unique = (values) => [...new Set(values.filter(Boolean))];
// Base for links into the data directory; the publish workflow points this link at GitHub
const DATA_BASE = document.getElementById("data-base").getAttribute("href");

const map = L.map("map");
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
    'gov.im Protected Buildings Register · <a href="https://www.wikidata.org/">Wikidata</a>',
}).addTo(map);
map.setView([54.23, -4.55], 10);

function row(label, value) {
  if (!value || (Array.isArray(value) && !value.length)) return "";
  const text = Array.isArray(value) ? value.join(", ") : value;
  return `<tr><th>${esc(label)}</th><td>${esc(text)}</td></tr>`;
}

function commonsThumb(file, width) {
  return `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(file)}?width=${width}`;
}

function popup(b) {
  const c = CATEGORY[b.category];
  const names = unique(b.osm.map((f) => f.name_gv));
  let out = `<div class="rb-popup"><strong>RB ${esc(b.rb)}: ${esc(b.name)}</strong>`;
  if (names.length) out += `<div class="gv">${esc(names.join(" / "))}</div>`;
  out += `<div class="status" style="color:${c.colour}">${c.label}</div>`;

  const image = b.wikidata.map((w) => w.image).find(Boolean);
  if (image) {
    out += `<a href="https://commons.wikimedia.org/wiki/File:${encodeURIComponent(image)}" target="_blank" rel="noopener">` +
      `<img class="thumb" src="${commonsThumb(image, 320)}" alt="" loading="lazy"></a>`;
  }

  if (b.in_register) {
    out += `<h4>Register</h4><table>` +
      row("Parish", b.parish) +
      row("Status", b.status) +
      row("Registered", b.registered) +
      row("De-registered", b.deregistered) +
      row("Features", b.features) +
      row("Built", b.built) +
      row("Architect", b.architects) +
      row("Builder", b.builders) +
      row("Reasons", b.reasons) +
      `</table>`;
  }

  b.wikidata.forEach((w) => {
    out += `<h4>Wikidata ${link("https://www.wikidata.org/wiki/" + w.qid, w.qid)}</h4>`;
    if (w.label || w.description) {
      out += `<p class="desc">${esc(w.label || "")}${w.description ? ": " + esc(w.description) : ""}</p>`;
    }
    out += `<table>` +
      row("Instance of", w["instance of"]) +
      row("Inception", w.inception) +
      row("Architect", w.architect) +
      row("Style", w["architectural style"]) +
      row("Heritage", w["heritage designation"]) +
      row("Demolished", w.demolished) +
      `</table>`;
    const wl = [];
    if (w.enwiki) wl.push(link("https://en.wikipedia.org/wiki/" + w.enwiki.replace(/ /g, "_"), "Wikipedia"));
    if (w.gvwiki) wl.push(link("https://gv.wikipedia.org/wiki/" + w.gvwiki.replace(/ /g, "_"), "Wikipedia (Gaelg)"));
    if (w.commons) wl.push(link("https://commons.wikimedia.org/wiki/Category:" + w.commons.replace(/ /g, "_"), "Commons"));
    if (wl.length) out += `<p class="links">${wl.join(" · ")}</p>`;
  });

  const links = [];
  if (b.pdf) links.push(link(b.pdf, "Registration PDF"));
  if (b.md) links.push(link(DATA_BASE + b.md.replace(/^data\//, ""), "Extracted text"));
  b.osm.forEach((f) => links.push(link(`https://www.openstreetmap.org/${f.type}/${f.id}`, `OSM ${f.type} ${f.id}`)));
  if (b.lat) {
    const lat = b.lat.toFixed(6), lon = b.lon.toFixed(6);
    links.push(link(`https://www.mapillary.com/app/?lat=${lat}&lng=${lon}&z=18`, "Mapillary"));
  }
  if (links.length) out += `<p class="links">${links.join(" · ")}</p>`;
  return out + `</div>`;
}

// Map layers: a dot per building at low zoom, outlines when zoomed in
const dots = L.layerGroup().addTo(map);
const outlines = L.layerGroup();
const layersByRb = new Map();

DATA.buildings.filter((b) => b.osm.length).forEach((b) => {
  const colour = CATEGORY[b.category].colour;
  const open = (latlng) => L.popup({maxWidth: 360, maxHeight: 380}).setLatLng(latlng).setContent(popup(b)).openOn(map);

  const dot = L.circleMarker([b.lat, b.lon], {radius: 6, color: "#fff", weight: 1.5, fillColor: colour, fillOpacity: 0.9});
  dot.on("click", (e) => open(e.latlng));

  const shapes = b.osm.map((f) => f.outline
    ? L.polygon(f.outline, {color: colour, weight: 2, fillOpacity: 0.35})
    : L.circleMarker([f.lat, f.lon], {radius: 7, color: "#fff", weight: 1.5, fillColor: colour, fillOpacity: 0.9}));
  shapes.forEach((s) => s.on("click", (e) => open(e.latlng)));
  layersByRb.set(b.rb, {dot, shapes, open});
});

function updateLayers() {
  const zoomedIn = map.getZoom() >= OUTLINE_ZOOM;
  if (zoomedIn && map.hasLayer(dots)) { map.removeLayer(dots); map.addLayer(outlines); }
  if (!zoomedIn && map.hasLayer(outlines)) { map.removeLayer(outlines); map.addLayer(dots); }
}
map.on("zoomend", updateLayers);
// Building list: every building, including those not on the map
const items = new Map();
const list = document.getElementById("buildings");
DATA.buildings.forEach((b) => {
  const c = CATEGORY[b.category];
  const architects = unique([...(b.architects || []), ...b.wikidata.flatMap((w) => w.architect || [])]);
  const li = document.createElement("li");
  li.dataset.search = [b.rb, b.name, b.parish, ...architects, ...b.osm.map((f) => f.name_gv),
    ...b.wikidata.map((w) => w.label)].join(" ").toLowerCase();
  li.innerHTML = `<span class="dot" style="background:${c.colour}"></span>` +
    `<span><strong>${esc(b.name || "(no name)")}</strong><br>` +
    `<span class="muted">RB ${esc(b.rb)}${b.parish ? " · " + esc(b.parish) : ""}</span></span>`;
  const layers = layersByRb.get(b.rb);
  if (layers) {
    li.addEventListener("click", () => {
      const bounds = L.featureGroup(layers.shapes).getBounds();
      // not animated, as that would get in the way of the popup moving the map to fit itself in
      map.fitBounds(bounds, {maxZoom: 18, padding: [30, 30], animate: false});
      layers.open(bounds.getCenter());
    });
  } else {
    li.classList.add("no-location");
    li.title = "Not on the map: no OpenStreetMap feature has this RB number";
    li.addEventListener("click", () => {
      L.popup({maxWidth: 360, maxHeight: 380}).setLatLng(map.getCenter()).setContent(popup(b)).openOn(map);
    });
  }
  list.appendChild(li);
  items.set(b.rb, li);
});

const statusSelect = document.getElementById("status");
const filter = document.getElementById("filter");
const hasStatus = (b) => statusSelect.value === "all" || b.status === statusSelect.selectedOptions[0].text;

// The status applies to the map, legend and list
function updateStatus() {
  const shown = DATA.buildings.filter(hasStatus);
  dots.clearLayers();
  outlines.clearLayers();
  shown.map((b) => layersByRb.get(b.rb)).filter(Boolean).forEach((layers) => {
    dots.addLayer(layers.dot);
    layers.shapes.forEach((s) => outlines.addLayer(s));
  });

  const counts = {};
  shown.forEach((b) => { counts[b.category] = (counts[b.category] || 0) + 1; });
  document.getElementById("legend").innerHTML = Object.entries(CATEGORY)
    .filter(([k]) => counts[k])
    .map(([k, c]) => `<div><span class="dot" style="background:${c.colour}"></span>${c.label}
      <span class="muted">${counts[k]}</span></div>`).join("");
  updateList();
}

// The filter text only applies to the list
function updateList() {
  const q = filter.value.trim().toLowerCase();
  let count = 0, others = 0;
  DATA.buildings.forEach((b) => {
    const li = items.get(b.rb);
    const found = li.dataset.search.includes(q);
    li.hidden = !(found && hasStatus(b));
    if (!li.hidden) count++;
    else if (found) others++;
  });
  // so a search for a de-registered building doesn't look like it isn't here at all
  document.getElementById("count").textContent = `${count} building${count === 1 ? "" : "s"}` +
    (q && others ? ` (and ${others} with another status)` : "");
}

statusSelect.addEventListener("change", () => {
  map.closePopup();
  updateStatus();
});
filter.addEventListener("input", updateList);

// The status (status=), the filter text (q=, or any text after #) and the map view are kept in the address
// (see assets/hash.js)
pageHash.search();
pageHash.input("status", statusSelect, true);
pageHash.input("q", filter, true);
updateStatus();
if (dots.getLayers().length) map.fitBounds(L.featureGroup(dots.getLayers()).getBounds(), {padding: [20, 20]});
pageHash.map(map);
