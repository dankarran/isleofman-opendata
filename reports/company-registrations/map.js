// Map and list for the new company registrations report.
// Expects DATA from data.js and the period tabs and loader from years.js; the companies of the open
// period come from loadPeriod().

const LANDUSE_COLOURS = {
  residential: "#e66101",
  commercial: "#5e3c99",
  retail: "#d01c8b",
  industrial: "#0571b0",
  construction: "#a6611a",
  brownfield: "#8c6d31",
  other: "#4dac26",
  none: "#7f7f7f",
  // postcode not in OpenStreetMap, placed in its sector plus alpha or sector
  approx: "#00a6a6",
};
// Companies listed in the sidebar before "Show more"
const PAGE_SIZE = 200;
// Companies listed in a map popup before it says how many more there are
const POPUP_LIMIT = 50;

const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
    'Isle of Man Companies Registry',
}).addTo(map);
map.setView([54.23, -4.55], 10);

const els = {
  periods: document.getElementById("periods"),
  type: document.getElementById("type"),
  sort: document.getElementById("sort"),
  filter: document.getElementById("filter"),
  count: document.getElementById("count"),
  list: document.getElementById("companies"),
  legend: document.getElementById("legend"),
};
DATA.types.forEach((t) => els.type.insertAdjacentHTML("beforeend", `<option>${esc(t)}</option>`));

// Land use keys unticked in the key ("unmapped" for the companies not on the map): hidden from map and list
const hiddenLanduse = new Set();
const markers = L.layerGroup().addTo(map);
let companies = [];  // the open period's
let matching = [];  // those matching the type and text filters, which the key counts
let filtered = [];  // and also in a land use ticked in the key: on the map and in the list
let shownCount = PAGE_SIZE;
let fitted = false;

function matches(c) {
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
  // the registered address, which ends with the postcode
  const address = c.address || c.postcode;
  return `<li${highlight ? ' class="current"' : ""}>${ext(c.url, c.name)} <span class="muted">${esc(formatDate(c.date))} · ${esc(c.type)}</span>` +
    (address ? `<div class="cr-address">${esc(address)}</div>` : "") + `</li>`;
}

function popup(l, highlight) {
  const here = filtered.filter((c) => c.location && c.location.key === l.key).sort(SORTS[els.sort.value]);
  const n = here.length.toLocaleString() + (here.length === 1 ? " company" : " companies");
  let out = `<div class="cr-popup"><strong>${esc(l.key)}</strong>` +
    `<div class="status" style="color:${LANDUSE_COLOURS[l.landuse]}">${esc(l.approx ? DATA.landuse.approx : l.landuseLabel)}</div>` +
    `<div class="muted">${esc(DATA.precision[l.precision])}</div>`;
  if (l.approx) {
    out += `<p>${n} registered at postcodes in ${esc(l.approx)} that aren't in OpenStreetMap yet. ` +
      `<a href="../postcodes/index.html#${encodeURIComponent(l.approx)}">${esc(l.approx)} in the Postcodes report</a></p><ul>`;
  } else {
    out += `<p>${n} registered here</p><ul>`;
  }
  // with each company's address, which for approximate locations gives its own postcode
  out += here.slice(0, POPUP_LIMIT).map((c) => companyLine(c, c === highlight)).join("");
  if (highlight && here.indexOf(highlight) >= POPUP_LIMIT) out += companyLine(highlight, true);
  if (here.length > POPUP_LIMIT) out += `<li class="muted">and ${here.length - POPUP_LIMIT} more: filter the list by postcode</li>`;
  out += `</ul><p class="links">${ext(`https://www.openstreetmap.org/?mlat=${l.lat}&mlon=${l.lon}#map=18/${l.lat}/${l.lon}`, "View in OSM")}</p></div>`;
  return out;
}

function openLocation(l, highlight) {
  L.popup({maxWidth: 360, maxHeight: 340}).setLatLng([l.lat, l.lon]).setContent(popup(l, highlight)).openOn(map);
}

function drawMarkers() {
  markers.clearLayers();
  const byKey = new Map();
  filtered.forEach((c) => {
    if (!c.location) return;
    const entry = byKey.get(c.location.key) || {location: c.location, n: 0};
    entry.n += 1;
    byKey.set(c.location.key, entry);
  });
  // biggest first, so smaller circles sit on top and stay clickable
  [...byKey.values()].sort((a, b) => b.n - a.n).forEach(({location: l, n}) => {
    const radius = Math.min(4 + 2.2 * Math.sqrt(n), 28);
    // approximate locations as dashed rings, so they read as less certain
    const style = l.approx
      ? {radius, color: LANDUSE_COLOURS.approx, weight: 2, dashArray: "4 3", fillColor: LANDUSE_COLOURS.approx, fillOpacity: 0.2}
      : {radius, color: "#fff", weight: 1.2, dashArray: l.precision === "area" ? "3 3" : null,
        fillColor: LANDUSE_COLOURS[l.landuse], fillOpacity: 0.75};
    L.circleMarker([l.lat, l.lon], style)
      .bindTooltip(`${esc(l.approx ? "Around " + l.approx : l.postcode)}: ${n}`, {direction: "top"})
      .on("click", () => openLocation(l))
      .addTo(markers);
  });
}

function drawLegend() {
  const counts = {};
  matching.forEach((c) => { if (c.location) counts[c.location.landuse] = (counts[c.location.landuse] || 0) + 1; });
  const unmapped = matching.filter((c) => !c.location).length;
  const checkbox = (k) => `<input type="checkbox" data-landuse="${k}"${hiddenLanduse.has(k) ? "" : " checked"}>`;
  els.legend.innerHTML = `<div class="muted">Land use at the registered postcode</div>` +
    Object.entries(DATA.landuse).filter(([k]) => counts[k]).map(([k, label]) =>
      `<label>${checkbox(k)}` +
      `<span class="dot" style="background:${LANDUSE_COLOURS[k]}"></span> ${esc(label)}` +
      `<span class="muted">${counts[k].toLocaleString()}</span></label>`).join("") +
    (unmapped ? `<label>${checkbox("unmapped")}<span class="dot cr-unmapped"></span> Not on the map` +
      `<span class="muted">${unmapped.toLocaleString()}</span></label>` : "") +
    `<div class="muted cr-note">Circle size: companies at the postcode. Dashed: placed at a postcode area rather than an address. Rings: postcode not in OpenStreetMap, placed in its sector.</div>`;
}
els.legend.addEventListener("change", (e) => {
  const k = e.target.dataset.landuse;
  if (e.target.checked) hiddenLanduse.delete(k); else hiddenLanduse.add(k);
  pageHash.setList("hide", hiddenLanduse);
  applyLanduse();
});

function drawList() {
  const items = filtered.slice(0, shownCount).map((c, i) => {
    const l = c.location;
    const where = l ? `${esc(c.postcode)} · ${esc(l.landuseLabel)}` :
      c.postcode ? `${esc(c.postcode)} · not on the map` : "no postcode";
    return `<li data-i="${i}"${l ? "" : ' class="no-location"'}>` +
      `<span class="dot${l ? "" : " cr-unmapped"}" style="background:${l ? LANDUSE_COLOURS[l.landuse] : "transparent"}"></span>` +
      `<span><strong>${esc(c.name)}</strong><br><span class="muted">${esc(formatDate(c.date))} · ${esc(c.type)} · ${where}</span></span></li>`;
  });
  if (filtered.length > shownCount) {
    items.push(`<li class="more"><button type="button" id="more">Show ${Math.min(PAGE_SIZE, filtered.length - shownCount)} more</button></li>`);
  }
  els.list.innerHTML = items.join("");
  els.count.textContent = `${filtered.length.toLocaleString()} of ${companies.length.toLocaleString()} companies` +
    (hiddenLanduse.size ? " (filtered by the key)" : "");
}

els.list.addEventListener("click", (e) => {
  if (e.target.id === "more") { shownCount += PAGE_SIZE; drawList(); return; }
  const li = e.target.closest("li[data-i]");
  if (!li) return;
  const c = filtered[+li.dataset.i];
  if (!c.location) {
    L.popup({maxWidth: 320}).setLatLng(map.getCenter()).setContent(
      `<div class="cr-popup"><strong>${ext(c.url, c.name)}</strong><div class="muted">${esc(c.number)} · ${esc(formatDate(c.date))} · ${esc(c.type)}</div>` +
      `<p>${esc(c.address || "No registered address")}</p><p class="muted">Not on the map: ` +
      (c.postcode ? `${esc(c.postcode)} is not in OpenStreetMap or is non-geographic.` : "no postcode in the address.") + `</p></div>`).openOn(map);
    return;
  }
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.setView([c.location.lat, c.location.lon], Math.max(map.getZoom(), 16), {animate: false});
  openLocation(c.location, c);
});

const shownInKey = (c) => !hiddenLanduse.has(c.location ? c.location.landuse : "unmapped");

// after a change to the key: the same companies, less those in land uses now unticked
function applyLanduse() {
  filtered = matching.filter(shownInKey);
  shownCount = PAGE_SIZE;
  map.closePopup();
  drawMarkers();
  drawList();
}

function update() {
  matching = companies.filter(matches).sort(SORTS[els.sort.value]);
  drawLegend();
  applyLanduse();
}
[els.type, els.sort, els.filter].forEach((el) => el.addEventListener("input", update));

// The filters, the land uses unticked in the key and the map view are kept in the page's address (assets/hash.js)
pageHash.search(isPeriod);
pageHash.input("type", els.type, true);
pageHash.input("sort", els.sort, true);
pageHash.input("q", els.filter, true);
pageHash.list("hide").forEach((k) => hiddenLanduse.add(k));

// Switching period loads its year files; a slower load for an earlier tab is ignored
let request = 0;
periodTabs(els.periods, async (key) => {
  const mine = ++request;
  els.count.textContent = "Loading…";
  try {
    const loaded = await loadPeriod(key);
    if (mine !== request) return;
    companies = loaded;
    update();
    // the map view in the address, or else all of the first period's markers
    if (!fitted && (pageHash.view() || markers.getLayers().length)) {
      pageHash.map(map, () => map.fitBounds(L.featureGroup(markers.getLayers()).getBounds(), {padding: [20, 20]}));
      fitted = true;
    }
  } catch (err) {
    if (mine === request) els.count.textContent = err.message;
  }
});
