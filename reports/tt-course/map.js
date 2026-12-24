// Map and feature list for the TT course report.
// Expects a global DATA = {kinds, summary, route, gaps, miles, items} written by src/reports/tt_course.py

const COLOURS = {
  start: "#000000",
  milestone: "#1a9641",
  "milestone-missing": "#fdae61",
  corner: "#0b5cad",
  building: "#7b3294",
  untagged: "#8c8c8c",
};
const COURSE = "#d7191c";

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";
const LABELS = {
  "name:gv": "Manx name", "alt_name": "Also known as", "old_name": "Formerly", "description": "Description",
  "highway": "highway", "tourism": "tourism", "place": "place", "historic": "historic", "building": "building",
  "amenity": "amenity", "fixme": "Fixme",
};

const map = L.map("map");
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

// The course, with a link to the relation
const course = L.geoJSON(DATA.route, {style: {color: COURSE, weight: 5, opacity: 0.75}})
  .bindPopup(`<strong>${esc(DATA.summary.name)}</strong>` +
    (DATA.summary.name_gv ? `<div class="gv">${esc(DATA.summary.name_gv)}</div>` : "") +
    `<div>${DATA.summary.miles} miles (${DATA.summary.km} km) as mapped</div>` +
    `<p class="links">${ext(`${OSM}/relation/188240`, "View in OSM")}</p>`)
  .addTo(map);
map.fitBounds(course.getBounds(), {padding: [20, 20]});

// Mile markers along the course
const miles = L.layerGroup().addTo(map);
DATA.miles.forEach((m) => {
  L.marker([m.lat, m.lon], {
    icon: L.divIcon({className: "tt-mile", html: `${m.mile}`, iconSize: [20, 20]}),
    title: `${m.mile} miles from the start line`, keyboard: false,
  }).addTo(miles);
});

// Gaps in the course
DATA.gaps.forEach((g) => {
  L.circleMarker([g.from_point[1], g.from_point[0]], {radius: 14, color: COURSE, weight: 3, dashArray: "4 3", fill: false})
    .bindPopup(`<strong>Gap in the course</strong><div>${g.metres} m between ` +
      `${ext(`${OSM}/way/${g.from}`, `way ${g.from}`)} and ${ext(`${OSM}/way/${g.to}`, `way ${g.to}`)}: ` +
      `a road between them is probably missing from the relation.</div>`)
    .addTo(map);
});

const title = (i) => i.name || (i.kind.startsWith("milestone") ? "Milestone" : `${i.type} ${i.id}`);

function popup(i) {
  let out = `<strong>${esc(title(i))}</strong>`;
  out += `<div class="status" style="color:${COLOURS[i.kind]}">${esc(DATA.kinds[i.kind])}</div>`;
  out += `<div>${i.miles.toFixed(2)} miles from the start line</div><table>`;
  Object.entries(LABELS).forEach(([k, label]) => {
    if (i.tags[k]) out += `<tr><th>${esc(label)}</th><td>${esc(i.tags[k])}</td></tr>`;
  });
  out += "</table><p class=\"links\">";
  const links = [];
  if (i.wikipedia && i.wikipedia.includes(":")) {
    const [lang, ...rest] = i.wikipedia.split(":");
    links.push(ext(`https://${lang}.wikipedia.org/wiki/${rest.join(":").replace(/ /g, "_")}`, "Wikipedia"));
  }
  if (i.wikidata) links.push(ext(`https://www.wikidata.org/wiki/${i.wikidata}`, "Wikidata"));
  links.push(ext(`${OSM}/${i.type}/${i.id}`, "View in OSM"), ext(`${OSM}/edit?${i.type}=${i.id}`, "Edit in OSM"));
  return out + links.join(" · ") + "</p>";
}

// One marker per feature, coloured by kind, which the legend can hide
map.createPane("features");
map.getPane("features").style.zIndex = 640;  // above the course and mile markers, below the labels (Leaflet's tooltip pane, 650) and popups
const layers = {};
Object.keys(DATA.kinds).forEach((k) => { layers[k] = L.layerGroup().addTo(map); });
const markers = {};
const key = (i) => `${i.type}/${i.id}`;
DATA.items.forEach((i) => {
  markers[key(i)] = L.circleMarker([i.lat, i.lon], {
    pane: "features", radius: i.kind === "start" ? 8 : 6, color: "#fff", weight: 1.5,
    fillColor: COLOURS[i.kind], fillOpacity: 0.9,
  }).bindPopup(popup(i), {maxWidth: 320})
    .bindTooltip(esc(title(i)), {direction: "top", offset: [0, -4]})
    .addTo(layers[i.kind]);
});

// Legend with counts and a toggle per kind, plus the course and mile markers
const legend = document.getElementById("legend");
legend.innerHTML =
  `<label><span class="swatch" style="background:${COURSE}"></span> Course <span class="muted">${DATA.summary.miles} mi</span></label>` +
  `<label><input type="checkbox" data-layer="miles" checked> Mile markers</label>` +
  Object.entries(DATA.kinds).filter(([k]) => DATA.summary.by_kind[k]).map(([k, label]) =>
    `<label><input type="checkbox" data-kind="${k}" checked>` +
    `<span class="dot" style="background:${COLOURS[k]}"></span> ${esc(label)}` +
    `<span class="muted">${DATA.summary.by_kind[k]}</span></label>`).join("");
legend.addEventListener("change", (e) => {
  const layer = e.target.dataset.layer === "miles" ? miles : layers[e.target.dataset.kind];
  if (e.target.checked) layer.addTo(map); else map.removeLayer(layer);
  pageHash.setList("hide", [...legend.querySelectorAll("input:not(:checked)")].map((i) => i.dataset.kind || i.dataset.layer));
});

// Features in course order, with a filter
const list = document.getElementById("features");
list.innerHTML = DATA.items.map((i) =>
  `<li data-key="${esc(key(i))}" data-search="${esc(`${i.name} ${i.tags.alt_name || ""} ${i.tags["name:gv"] || ""}`.toLowerCase())}">` +
  `<span class="muted mi">${i.miles.toFixed(2)}</span>` +
  `<span class="dot" style="background:${COLOURS[i.kind]}"></span>` +
  `<span>${esc(title(i))}</span></li>`).join("");
const byKey = Object.fromEntries(DATA.items.map((i) => [key(i), i]));
list.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (!li) return;
  const i = byKey[li.dataset.key];
  if (!map.hasLayer(layers[i.kind])) layers[i.kind].addTo(map);
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.setView([i.lat, i.lon], Math.max(map.getZoom(), 16), {animate: false});
  markers[key(i)].openPopup();
});
const filter = document.getElementById("filter");
filter.addEventListener("input", () => {
  const q = filter.value.trim().toLowerCase();
  list.querySelectorAll("li").forEach((li) => { li.hidden = q && !li.dataset.search.includes(q); });
});

// The filter text (q=, or any text after #), the legend entries unticked (hide=) and the map view are kept in the
// address (see assets/hash.js)
pageHash.search();
pageHash.input("q", filter);
pageHash.list("hide").forEach((k) => {
  const input = legend.querySelector(`input[data-kind="${CSS.escape(k)}"], input[data-layer="${CSS.escape(k)}"]`);
  if (input && input.checked) {
    input.checked = false;
    input.dispatchEvent(new Event("change", {bubbles: true}));
  }
});
pageHash.map(map);
