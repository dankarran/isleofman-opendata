// Map and list for the new land transactions report.
// Expects DATA from data.js and the period tabs and loader from years.js; the transactions of the open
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
// Transactions listed in the sidebar before "Show more"
const PAGE_SIZE = 200;
// Transactions listed in a map popup before it says how many more there are
const POPUP_LIMIT = 30;

const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const priceText = (t) => t.price ? formatPrice(t.price) : "No consideration";

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
    'Isle of Man Government land transactions',
}).addTo(map);
map.setView([54.23, -4.55], 10);

const els = {
  periods: document.getElementById("periods"),
  band: document.getElementById("band"),
  sort: document.getElementById("sort"),
  filter: document.getElementById("filter"),
  count: document.getElementById("count"),
  list: document.getElementById("transactions"),
  legend: document.getElementById("legend"),
};

// Land use keys unticked in the key ("unmapped" for the transactions not on the map): hidden from map and list
const hiddenLanduse = new Set();
const markers = L.layerGroup().addTo(map);
let transactions = [];  // the open period's
let matching = [];  // those matching the price and text filters, which the key counts
let filtered = [];  // and also in a land use ticked in the key: on the map and in the list
let shownCount = PAGE_SIZE;
let fitted = false;

function matches(a) {
  if (els.band.value && a.band !== els.band.value) return false;
  const q = els.filter.value.trim().toLowerCase();
  return !q || a.search.includes(q);
}

const SORTS = {
  newest: (a, b) => b.date.localeCompare(a.date) || a.address.localeCompare(b.address),
  oldest: (a, b) => a.date.localeCompare(b.date) || a.address.localeCompare(b.address),
  highest: (a, b) => b.price - a.price || b.date.localeCompare(a.date),
  lowest: (a, b) => a.price - b.price || b.date.localeCompare(a.date),
};

function transactionLine(a, highlight) {
  const address = [a.address, a.postcode].filter(Boolean).join(", ");
  return `<li${highlight ? ' class="current"' : ""}><strong>${esc(priceText(a))}</strong> ${esc(address)} ` +
    `<span class="muted">${esc(formatDate(a.date))}</span></li>`;
}

function popup(l, highlight) {
  const here = filtered.filter((a) => a.location && a.location.key === l.key).sort(SORTS[els.sort.value]);
  const n = here.length.toLocaleString() + (here.length === 1 ? " transaction" : " transactions");
  let out = `<div class="cr-popup"><strong>${esc(l.label)}</strong>` +
    `<div class="status" style="color:${LANDUSE_COLOURS[l.landuse]}">${esc(l.approx ? DATA.landuse.approx : l.landuseLabel)}</div>` +
    `<div class="muted">${esc(DATA.precision[l.precision])}</div>`;
  if (l.approx) {
    out += `<p>${n} at postcodes in ${esc(l.approx)} that aren't in OpenStreetMap yet, nor their addresses. ` +
      `<a href="../postcodes/index.html#${encodeURIComponent(l.approx)}">${esc(l.approx)} in the Postcodes report</a></p><ul>`;
  } else {
    out += `<p>${n} here</p><ul>`;
  }
  out += here.slice(0, POPUP_LIMIT).map((a) => transactionLine(a, a === highlight)).join("");
  if (highlight && here.indexOf(highlight) >= POPUP_LIMIT) out += transactionLine(highlight, true);
  if (here.length > POPUP_LIMIT) out += `<li class="muted">and ${here.length - POPUP_LIMIT} more: filter the list by postcode</li>`;
  out += `</ul><p class="links">${ext(`https://www.openstreetmap.org/?mlat=${l.lat}&mlon=${l.lon}#map=18/${l.lat}/${l.lon}`, "View in OSM")}</p></div>`;
  return out;
}

function openLocation(l, highlight) {
  L.popup({maxWidth: 380, maxHeight: 340}).setLatLng([l.lat, l.lon]).setContent(popup(l, highlight)).openOn(map);
}

function drawMarkers() {
  markers.clearLayers();
  const byKey = new Map();
  filtered.forEach((a) => {
    if (!a.location) return;
    const entry = byKey.get(a.location.key) || {location: a.location, n: 0};
    entry.n += 1;
    byKey.set(a.location.key, entry);
  });
  // biggest first, so smaller circles sit on top and stay clickable
  [...byKey.values()].sort((a, b) => b.n - a.n).forEach(({location: l, n}) => {
    const radius = Math.min(4 + 2.2 * Math.sqrt(n), 28);
    // approximate locations as dashed rings, so they read as less certain
    const style = l.approx
      ? {radius, color: LANDUSE_COLOURS.approx, weight: 2, dashArray: "4 3", fillColor: LANDUSE_COLOURS.approx, fillOpacity: 0.2}
      : {radius, color: "#fff", weight: 1.2, dashArray: l.precision === "address" ? null : "3 3",
        fillColor: LANDUSE_COLOURS[l.landuse], fillOpacity: 0.75};
    L.circleMarker([l.lat, l.lon], style)
      .bindTooltip(`${esc(l.approx ? "Around " + l.approx : l.label)}: ${n}`, {direction: "top"})
      .on("click", () => openLocation(l))
      .addTo(markers);
  });
}

function drawLegend() {
  const counts = {};
  matching.forEach((a) => { if (a.location) counts[a.location.landuse] = (counts[a.location.landuse] || 0) + 1; });
  const unmapped = matching.filter((a) => !a.location).length;
  const checkbox = (k) => `<input type="checkbox" data-landuse="${k}"${hiddenLanduse.has(k) ? "" : " checked"}>`;
  els.legend.innerHTML = `<div class="muted">Land use at the transaction's address</div>` +
    Object.entries(DATA.landuse).filter(([k]) => counts[k]).map(([k, label]) =>
      `<label>${checkbox(k)}` +
      `<span class="dot" style="background:${LANDUSE_COLOURS[k]}"></span> ${esc(label)}` +
      `<span class="muted">${counts[k].toLocaleString()}</span></label>`).join("") +
    (unmapped ? `<label>${checkbox("unmapped")}<span class="dot cr-unmapped"></span> Not on the map` +
      `<span class="muted">${unmapped.toLocaleString()}</span></label>` : "") +
    `<div class="muted cr-note">${esc(DATA.map_note)}</div>`;
}
els.legend.addEventListener("change", (e) => {
  const k = e.target.dataset.landuse;
  if (e.target.checked) hiddenLanduse.delete(k); else hiddenLanduse.add(k);
  pageHash.setList("hide", hiddenLanduse);
  applyLanduse();
});

function drawList() {
  const items = filtered.slice(0, shownCount).map((a, i) => {
    const l = a.location;
    const where = l ? `${esc(a.postcode || "no postcode")} · ${esc(l.approx ? DATA.landuse.approx : l.landuseLabel)}` :
      a.postcode ? `${esc(a.postcode)} · not on the map` : "no postcode";
    return `<li data-i="${i}"${l ? "" : ' class="no-location"'}>` +
      `<span class="dot${l ? "" : " cr-unmapped"}" style="background:${l ? LANDUSE_COLOURS[l.landuse] : "transparent"}"></span>` +
      `<span><strong>${esc(priceText(a))}</strong> ${esc(a.address)}<br>` +
      `<span class="muted">${esc(formatDate(a.date))} · ${where}</span></span></li>`;
  });
  if (filtered.length > shownCount) {
    items.push(`<li class="more"><button type="button" id="more">Show ${Math.min(PAGE_SIZE, filtered.length - shownCount)} more</button></li>`);
  }
  els.list.innerHTML = items.join("");
  els.count.textContent = `${filtered.length.toLocaleString()} of ${transactions.length.toLocaleString()} transactions` +
    (hiddenLanduse.size ? " (filtered by the key)" : "");
}

els.list.addEventListener("click", (e) => {
  if (e.target.id === "more") { shownCount += PAGE_SIZE; drawList(); return; }
  const li = e.target.closest("li[data-i]");
  if (!li) return;
  const a = filtered[+li.dataset.i];
  if (!a.location) {
    L.popup({maxWidth: 340}).setLatLng(map.getCenter()).setContent(
      `<div class="cr-popup"><strong>${esc(priceText(a))}</strong><div class="muted">Completed ${esc(formatDate(a.date))}</div>` +
      `<p>${esc([a.address, a.postcode].filter(Boolean).join(", "))}</p><p class="muted">Not on the map: ` +
      (a.postcode ? `${esc(a.postcode)} is not in OpenStreetMap and has no mapped sector.` : "no postcode, and the address wasn’t found.") +
      `</p></div>`).openOn(map);
    return;
  }
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.setView([a.location.lat, a.location.lon], Math.max(map.getZoom(), a.location.approx ? 14 : 16), {animate: false});
  openLocation(a.location, a);
});

const shownInKey = (a) => !hiddenLanduse.has(a.location ? a.location.landuse : "unmapped");

// after a change to the key: the same transactions, less those in land uses now unticked
function applyLanduse() {
  filtered = matching.filter(shownInKey);
  shownCount = PAGE_SIZE;
  map.closePopup();
  drawMarkers();
  drawList();
}

function update() {
  matching = transactions.filter(matches).sort(SORTS[els.sort.value]);
  drawLegend();
  applyLanduse();
}
[els.band, els.sort, els.filter].forEach((el) => el.addEventListener("input", update));

// The filters, the land uses unticked in the key and the map view are kept in the page's address (assets/hash.js)
pageHash.search(isPeriod);
pageHash.input("band", els.band, true);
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
    transactions = loaded;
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
