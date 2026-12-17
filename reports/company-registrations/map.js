// Map and list for the new company registrations report.
// Expects a global DATA from data.js, written by src/reports/company_registrations.py:
//   locations: [lat, lon, postcode, precision, landuse key, landuse label]
//   companies: [name, number, ISO date, type index, postcode, location index or -1, registry id, address]

const LANDUSE_COLOURS = {
  residential: "#e66101",
  commercial: "#5e3c99",
  retail: "#d01c8b",
  industrial: "#0571b0",
  construction: "#a6611a",
  brownfield: "#8c6d31",
  other: "#4dac26",
  none: "#7f7f7f",
};
// Companies listed in the sidebar before "Show more"
const PAGE_SIZE = 200;
// Companies listed in a map popup before it says how many more there are
const POPUP_LIMIT = 50;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const formatDate = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});

const locations = DATA.locations.map(([lat, lon, postcode, precision, landuse, landuseLabel]) =>
  ({lat, lon, postcode, precision, landuse, landuseLabel}));
const companies = DATA.companies.map(([name, number, date, type, postcode, loc, id, address], i) => ({
  i, name, number, date, type: DATA.types[type], postcode, loc, address,
  url: id.startsWith("http") ? id : DATA.company_url + id,
  search: [name, number, postcode, address].join(" ").toLowerCase(),
}));

const map = L.map("map", {preferCanvas: true});
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
    'Isle of Man Companies Registry',
}).addTo(map);
map.setView([54.23, -4.55], 10);

const els = {
  period: document.getElementById("period"),
  type: document.getElementById("type"),
  sort: document.getElementById("sort"),
  filter: document.getElementById("filter"),
  count: document.getElementById("count"),
  list: document.getElementById("companies"),
  legend: document.getElementById("legend"),
};
DATA.types.forEach((t) => els.type.insertAdjacentHTML("beforeend", `<option>${esc(t)}</option>`));

const hiddenLanduse = new Set();
const markers = L.layerGroup().addTo(map);
const markerByLoc = new Map();
let filtered = [];
let shownCount = PAGE_SIZE;

function matches(c) {
  const period = els.period.value;
  if (period === "recent" && c.date < DATA.recent_from) return false;
  if (/^\d{4}$/.test(period) && !c.date.startsWith(period)) return false;
  if (els.type.value && c.type !== els.type.value) return false;
  const q = els.filter.value.trim().toLowerCase();
  return !q || c.search.includes(q);
}

const SORTS = {
  newest: (a, b) => b.date.localeCompare(a.date) || a.name.localeCompare(b.name),
  oldest: (a, b) => a.date.localeCompare(b.date) || a.name.localeCompare(b.name),
  az: (a, b) => a.name.localeCompare(b.name, "en", {sensitivity: "base"}),
  za: (a, b) => b.name.localeCompare(a.name, "en", {sensitivity: "base"}),
};

function companyLine(c, highlight) {
  return `<li${highlight ? ' class="current"' : ""}>${ext(c.url, c.name)} <span class="muted">${esc(formatDate(c.date))} · ${esc(c.type)}</span></li>`;
}

function popup(locIndex, highlight) {
  const l = locations[locIndex];
  const here = filtered.filter((c) => c.loc === locIndex).sort(SORTS[els.sort.value]);
  let out = `<div class="cr-popup"><strong>${esc(l.postcode)}</strong>` +
    `<div class="status" style="color:${LANDUSE_COLOURS[l.landuse]}">${esc(l.landuseLabel)}</div>` +
    `<div class="muted">${esc(DATA.precision[l.precision])}</div>` +
    `<p>${here.length.toLocaleString()} ${here.length === 1 ? "company" : "companies"} registered here</p><ul>`;
  out += here.slice(0, POPUP_LIMIT).map((c) => companyLine(c, c === highlight)).join("");
  if (highlight && here.indexOf(highlight) >= POPUP_LIMIT) out += companyLine(highlight, true);
  if (here.length > POPUP_LIMIT) out += `<li class="muted">and ${here.length - POPUP_LIMIT} more: filter the list by postcode</li>`;
  out += `</ul><p class="links">${ext(`https://www.openstreetmap.org/?mlat=${l.lat}&mlon=${l.lon}#map=18/${l.lat}/${l.lon}`, "View in OSM")}</p></div>`;
  return out;
}

function openLocation(locIndex, highlight) {
  const l = locations[locIndex];
  L.popup({maxWidth: 360, maxHeight: 340}).setLatLng([l.lat, l.lon]).setContent(popup(locIndex, highlight)).openOn(map);
}

function drawMarkers() {
  markers.clearLayers();
  markerByLoc.clear();
  const counts = new Map();
  filtered.forEach((c) => { if (c.loc >= 0) counts.set(c.loc, (counts.get(c.loc) || 0) + 1); });
  // biggest first, so smaller circles sit on top and stay clickable
  [...counts.entries()].sort((a, b) => b[1] - a[1]).forEach(([loc, n]) => {
    const l = locations[loc];
    if (hiddenLanduse.has(l.landuse)) return;
    const marker = L.circleMarker([l.lat, l.lon], {
      radius: Math.min(4 + 2.2 * Math.sqrt(n), 28), color: "#fff", weight: 1.2,
      dashArray: l.precision === "area" ? "3 3" : null,
      fillColor: LANDUSE_COLOURS[l.landuse], fillOpacity: 0.75,
    }).bindTooltip(`${esc(l.postcode)}: ${n}`, {direction: "top"});
    marker.on("click", () => openLocation(loc));
    markers.addLayer(marker);
    markerByLoc.set(loc, marker);
  });
}

function drawLegend() {
  const counts = {};
  filtered.forEach((c) => { if (c.loc >= 0) { const k = locations[c.loc].landuse; counts[k] = (counts[k] || 0) + 1; } });
  const unmapped = filtered.filter((c) => c.loc < 0).length;
  els.legend.innerHTML = `<div class="muted">Land use at the registered postcode</div>` +
    Object.entries(DATA.landuse).filter(([k]) => counts[k]).map(([k, label]) =>
      `<label><input type="checkbox" data-landuse="${k}"${hiddenLanduse.has(k) ? "" : " checked"}>` +
      `<span class="dot" style="background:${LANDUSE_COLOURS[k]}"></span> ${esc(label)}` +
      `<span class="muted">${counts[k].toLocaleString()}</span></label>`).join("") +
    `<div><span class="dot cr-unmapped"></span> Not on the map<span class="muted">${unmapped.toLocaleString()}</span></div>` +
    `<div class="muted cr-note">Circle size: companies at the postcode. Dashed: placed at a postcode area rather than an address.</div>`;
}
els.legend.addEventListener("change", (e) => {
  const k = e.target.dataset.landuse;
  if (e.target.checked) hiddenLanduse.delete(k); else hiddenLanduse.add(k);
  drawMarkers();
});

function drawList() {
  const items = filtered.slice(0, shownCount).map((c) => {
    const l = c.loc >= 0 ? locations[c.loc] : null;
    const colour = l ? LANDUSE_COLOURS[l.landuse] : "transparent";
    const where = l ? `${esc(c.postcode)} · ${esc(l.landuseLabel)}` :
      c.postcode ? `${esc(c.postcode)} · not on the map` : "no postcode";
    return `<li data-i="${c.i}"${l ? "" : ' class="no-location"'}>` +
      `<span class="dot${l ? "" : " cr-unmapped"}" style="background:${colour}"></span>` +
      `<span><strong>${esc(c.name)}</strong><br><span class="muted">${esc(formatDate(c.date))} · ${esc(c.type)} · ${where}</span></span></li>`;
  });
  if (filtered.length > shownCount) {
    items.push(`<li class="more"><button type="button" id="more">Show ${Math.min(PAGE_SIZE, filtered.length - shownCount)} more</button></li>`);
  }
  els.list.innerHTML = items.join("");
  els.count.textContent = `${filtered.length.toLocaleString()} of ${companies.length.toLocaleString()} companies`;
}

els.list.addEventListener("click", (e) => {
  if (e.target.id === "more") { shownCount += PAGE_SIZE; drawList(); return; }
  const li = e.target.closest("li[data-i]");
  if (!li) return;
  const c = companies[+li.dataset.i];
  if (c.loc < 0) {
    L.popup({maxWidth: 320}).setLatLng(map.getCenter()).setContent(
      `<div class="cr-popup"><strong>${ext(c.url, c.name)}</strong><div class="muted">${esc(c.number)} · ${esc(formatDate(c.date))} · ${esc(c.type)}</div>` +
      `<p>${esc(c.address || "No registered address")}</p><p class="muted">Not on the map: ` +
      (c.postcode ? `${esc(c.postcode)} is not in OpenStreetMap or is non-geographic.` : "no postcode in the address.") + `</p></div>`).openOn(map);
    return;
  }
  const l = locations[c.loc];
  map.setView([l.lat, l.lon], Math.max(map.getZoom(), 16));
  openLocation(c.loc, c);
});

function update() {
  filtered = companies.filter(matches).sort(SORTS[els.sort.value]);
  shownCount = PAGE_SIZE;
  map.closePopup();
  drawMarkers();
  drawLegend();
  drawList();
}
[els.period, els.type, els.sort, els.filter].forEach((el) => el.addEventListener("input", update));
update();

const all = locations.map((l) => [l.lat, l.lon]);
if (all.length) map.fitBounds(all, {padding: [20, 20]});
