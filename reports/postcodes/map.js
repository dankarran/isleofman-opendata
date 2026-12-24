// Map and district summaries for the postcodes report.
// Expects a global DATA = {levels, points, districts} written by src/reports/postcodes.py

// One colour per district, IM1 to IM9
const COLOURS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#17becf", "#bcbd22"];
const DISTRICT_COLOUR = {};
DATA.districts.forEach((d, i) => { DISTRICT_COLOUR[d.code] = COLOURS[i % COLOURS.length]; });
const colourFor = (code) => DISTRICT_COLOUR[code.slice(0, 3)] || "#666";

// Addresses are drawn from this zoom
const POINTS_ZOOM = 13;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const fmt = (n) => n.toLocaleString("en-GB");
const OSM_TYPES = {n: "node", w: "way", r: "relation"};

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
map.setView([54.23, -4.55], 10);

// Counts of postcodes and addresses under each code at every level (by prefix)
const postcodeCount = {};
const featureCount = {};
const allPostcodes = DATA.levels.find((l) => l.key === "area").features.map((f) => f.code);
const prefixes = (code) => [code.slice(0, 3), code.slice(0, 5), code.slice(0, 6), code];
allPostcodes.forEach((p) => new Set(prefixes(p)).forEach((k) => { postcodeCount[k] = (postcodeCount[k] || 0) + 1; }));
DATA.points.forEach((p) => new Set(prefixes(p[2])).forEach((k) => { featureCount[k] = (featureCount[k] || 0) + 1; }));

// km² below 1 km² as hectares
const area = (km2) => km2 >= 1 ? `${Math.round(km2 * 10) / 10} km²` : `${Math.max(0.1, Math.round(km2 * 1000) / 10)} ha`;

// Links for filling gaps at a spot: edit it in OpenStreetMap or leave a note there
const OSM = "https://www.openstreetmap.org";
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;

// Nearest address to a spot, as [point row, distance in metres]
function nearestAddress(latlng) {
  const kx = Math.cos(latlng.lat * Math.PI / 180);
  let best = null, bestD = Infinity;
  DATA.points.forEach((p) => {
    const dy = p[0] - latlng.lat, dx = (p[1] - latlng.lng) * kx;
    const d = dx * dx + dy * dy;
    if (d < bestD) { bestD = d; best = p; }
  });
  return best ? [best, Math.sqrt(bestD) * 111320] : null;
}

function spotDetails(latlng) {
  const lat = latlng.lat.toFixed(6), lon = latlng.lng.toFixed(6);
  const view = `#map=19/${lat}/${lon}`;
  let out = `<h4>This spot</h4>`;
  const near = nearestAddress(latlng);
  if (near) {
    const [p, d] = near;
    const distance = d < 1000 ? `${Math.round(d)} m` : `${(d / 1000).toFixed(1)} km`;
    out += `<p class="desc">Nearest address with a postcode: <strong>${esc(p[2])}</strong>, ${distance} away` +
      (p[3] ? ` (${esc(p[3])})` : "") + `</p>`;
  }
  return out + `<p class="links">${ext(`${OSM}/edit${view}`, "Edit in OSM")} · ` +
    `${ext(`${OSM}/note/new?lat=${lat}&lon=${lon}${view}`, "Add an OSM note")}</p>`;
}

function openPopup(latlng, html) {
  L.popup({maxWidth: 320}).setLatLng(latlng).setContent(`<div class="pc-popup">${html}</div>`).openOn(map);
}

function boundaryPopup(level, f) {
  let out = `<strong>${esc(f.code)}</strong><table>`;
  if (level.key !== "area") out += `<tr><th>Postcodes</th><td>${fmt(postcodeCount[f.code] || 0)}</td></tr>`;
  out += `<tr><th>Addresses</th><td>${fmt(featureCount[f.code] || 0)}</td></tr>`;
  if (f.km2) out += `<tr><th>Hull area</th><td>${area(f.km2)}</td></tr>`;
  return out + `</table>`;
}

// One layer per boundary level; only one is shown at a time
const levelLayers = {};
const boundsByCode = {};
const boundaryByCode = {};
DATA.levels.forEach((level) => {
  const group = L.featureGroup();
  level.features.forEach((f) => {
    const colour = colourFor(f.code);
    const layer = L.geoJSON(f.geometry, {
      style: {color: colour, weight: level.key === "district" ? 2.5 : 1.5, fillColor: colour, fillOpacity: 0.15},
      pointToLayer: (_, latlng) => L.circleMarker(latlng, {radius: 5}),
    });
    layer.on("click", (e) => {
      L.DomEvent.stopPropagation(e);
      openPopup(e.latlng, boundaryPopup(level, f) + spotDetails(e.latlng));
    });
    if (level.key === "district") {
      layer.bindTooltip(f.code, {permanent: true, direction: "center", className: "pc-label"});
    } else {
      layer.bindTooltip(f.code, {sticky: true});
    }
    group.addLayer(layer);
    boundsByCode[f.code] = layer.getBounds();
    boundaryByCode[f.code] = {level, f};
  });
  levelLayers[level.key] = group;
});

// Addresses with a postcode
const points = L.layerGroup();
DATA.points.forEach(([lat, lon, postcode, label, osm]) => {
  const marker = L.circleMarker([lat, lon], {radius: 3.5, color: "#fff", weight: 1, fillColor: colourFor(postcode), fillOpacity: 0.9});
  marker.on("click", (e) => {
    L.DomEvent.stopPropagation(e);
    const type = OSM_TYPES[osm[0]], id = osm.slice(1);
    openPopup([lat, lon], `<strong>${esc(postcode)}</strong>` + (label ? `<br>${esc(label)}` : "") +
      `<p class="links">${ext(`${OSM}/${type}/${id}`, `OSM ${type} ${id}`)} · ` +
      `${ext(`${OSM}/edit?${type}=${id}`, "Edit in OSM")}</p>`);
  });
  points.addLayer(marker);
});

// Anywhere else on the map: links to add what's missing there
map.on("click", (e) => openPopup(e.latlng, spotDetails(e.latlng)));

let currentLevel = null;
let showPoints = true;

function setLevel(key) {
  if (currentLevel) map.removeLayer(levelLayers[currentLevel]);
  currentLevel = key;
  // in the address, unless it's the level of the boundary linked to (or districts, with none)
  const linked = boundaryByCode[normalCode(pageHash.main)];
  pageHash.set("level", key === (linked ? linked.level.key : "district") ? "" : key);
  map.addLayer(levelLayers[key]);
  document.querySelector(`input[name=level][value="${key}"]`).checked = true;
  updatePoints();
}

function updatePoints() {
  const visible = showPoints && map.getZoom() >= POINTS_ZOOM;
  if (visible && !map.hasLayer(points)) map.addLayer(points);
  if (!visible && map.hasLayer(points)) map.removeLayer(points);
}
map.on("zoomend", updatePoints);

// Level picker
const levelsBox = document.getElementById("levels");
levelsBox.innerHTML = DATA.levels.map((l) => `<label><input type="radio" name="level" value="${l.key}">
    ${esc(l.label)} <span class="muted">e.g. ${esc(l.example)}</span><span class="muted count">${fmt(l.features.length)}</span></label>`).join("") +
  `<label><input type="checkbox" id="show-points" checked> Addresses <span class="muted">from zoom ${POINTS_ZOOM}</span>
    <span class="muted count">${fmt(DATA.points.length)}</span></label>`;
levelsBox.querySelectorAll("input[name=level]").forEach((input) => input.addEventListener("change", () => setLevel(input.value)));
document.getElementById("show-points").addEventListener("change", (e) => {
  showPoints = e.target.checked;
  pageHash.set("addresses", showPoints ? "" : "off");
  updatePoints();
});

// District summaries
const list = document.getElementById("districts");
DATA.districts.forEach((d) => {
  const li = document.createElement("li");
  const places = d.places.map((p) => esc(p.name)).join(" · ");
  const sectors = d.sectors.map((s) => `<button type="button" data-code="${esc(s.code)}" title="${fmt(s.postcodes)} postcodes, ${fmt(s.features)} addresses">${esc(s.code.slice(4))}</button>`).join("");
  li.innerHTML = `<span class="dot" style="background:${DISTRICT_COLOUR[d.code]}"></span>
    <div>
      <strong>${esc(d.code)}</strong> <span class="muted">${places}</span>
      <div class="stats">${fmt(d.postcodes)} postcodes (${fmt(d.with_features)} on addresses) ·
        ${fmt(d.features)} addresses · ${fmt(d.streets)} streets · ${d.km2} km²</div>
      <div class="sectors">Sectors ${sectors}</div>
    </div>`;
  li.addEventListener("click", (e) => {
    const sector = e.target.closest("button");
    if (sector) {
      pageHash.setMain(sector.dataset.code);
      setLevel("sector");
      map.fitBounds(boundsByCode[sector.dataset.code], {padding: [30, 30]});
    } else {
      pageHash.setMain(d.code);
      if (currentLevel === "area") setLevel("district");
      map.fitBounds(boundsByCode[d.code], {padding: [20, 20]});
    }
  });
  list.appendChild(li);
});

// A link to a district, sector or postcode, e.g. index.html#IM2%204D, opens that boundary. The rest of what is
// shown is kept in the address too (see assets/hash.js): level= (the boundaries shown, if not the linked
// one's), addresses=off and the map view.
function normalCode(text) {
  return text.trim().toUpperCase().replace(/\s+/g, " ");
}
function showLinked() {
  const code = normalCode(pageHash.main);
  const boundary = Object.hasOwn(boundaryByCode, code) ? boundaryByCode[code] : null;
  if (!boundary) return false;
  setLevel(boundary.level.key);
  const bounds = boundsByCode[code];
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.fitBounds(bounds, {padding: [30, 30], maxZoom: 17, animate: false});
  openPopup(bounds.getCenter(), boundaryPopup(boundary.level, boundary.f));
  return true;
}
pageHash.search((v) => Object.hasOwn(boundaryByCode, normalCode(v)));
pageHash.set("q", "");  // there's no filter box
const linkedLevel = pageHash.get("level");  // read before setLevel() rewrites it
if (!showLinked()) {
  setLevel("district");
  map.fitBounds(levelLayers.district.getBounds(), {padding: [20, 20]});
}
if (Object.hasOwn(levelLayers, linkedLevel)) setLevel(linkedLevel);
if (pageHash.get("addresses") === "off") {
  showPoints = false;
  document.getElementById("show-points").checked = false;
  updatePoints();
}
pageHash.map(map);
