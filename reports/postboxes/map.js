// Map and lists for the postboxes report.
// Expects a global DATA = {statuses, summary, boxes, gaps} written by src/reports/postboxes.py

const COLOURS = {
  ok: "#1a9641",
  duplicate: "#7b3294",
  nonstandard: "#fdae61",
  unsigned: "#8c8c8c",
  noref: "#d7191c",
};

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";
const LABELS = {
  "ref:signed": "Ref signed", "post_box:type": "Type", "post_box:mounting": "Mounting",
  "royal_cypher": "Royal cypher", "collection_times": "Collections", "operator": "Operator",
  "check_date": "Checked", "mapillary": "Mapillary",
};

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
map.setView([54.23, -4.55], 10);

const byId = {};
DATA.boxes.forEach((b) => { byId[b.id] = b; });
const boxTitle = (b) => [b.ref || "(no ref)", b.label].filter(Boolean).join(" ");

function popup(b) {
  let out = `<strong>${esc(boxTitle(b))}</strong>`;
  out += `<div class="status" style="color:${COLOURS[b.status]}">${esc(DATA.statuses[b.status])}</div><table>`;
  Object.entries(LABELS).forEach(([k, label]) => {
    const v = b.tags[k];
    if (!v) return;
    const value = k === "mapillary" ? ext(`https://www.mapillary.com/app/?pKey=${v}`, "photo") : esc(v);
    out += `<tr><th>${esc(label)}</th><td>${value}</td></tr>`;
  });
  out += `</table><p class="links">${ext(`${OSM}/node/${b.id}`, "View in OSM")} · ` +
    `${ext(`${OSM}/edit?node=${b.id}`, "Edit in OSM")}</p>`;
  return out;
}

// One marker per postbox, coloured by status, which the legend can hide
const layers = {};
Object.keys(DATA.statuses).forEach((s) => { layers[s] = L.layerGroup().addTo(map); });
const markers = {};
DATA.boxes.forEach((b) => {
  markers[b.id] = L.circleMarker([b.lat, b.lon], {
    radius: 6, color: "#fff", weight: 1.5, fillColor: COLOURS[b.status], fillOpacity: 0.9,
  }).bindPopup(popup(b), {maxWidth: 320})
    .bindTooltip(esc(b.ref || "?"), {direction: "top", offset: [0, -4]})
    .addTo(layers[b.status]);
});

// Legend with counts and a toggle per status, leaving out statuses no postbox has
const legend = document.getElementById("legend");
legend.innerHTML = Object.entries(DATA.statuses).filter(([s]) => DATA.summary.by_status[s]).map(([s, label]) =>
  `<label><input type="checkbox" data-status="${s}" checked>` +
  `<span class="dot" style="background:${COLOURS[s]}"></span> ${esc(label)}` +
  `<span class="muted">${DATA.summary.by_status[s]}</span></label>`).join("");
legend.addEventListener("change", (e) => {
  const layer = layers[e.target.dataset.status];
  if (e.target.checked) layer.addTo(map); else map.removeLayer(layer);
  pageHash.setList("hide", [...legend.querySelectorAll("input:not(:checked)")].map((i) => i.dataset.status));
});

// Highlight for the boxes either side of a gap and its possible matches. The rings are drawn over
// the markers, so they ignore clicks to let the markers' popups open.
const highlight = L.layerGroup().addTo(map);

function showBox(b) {
  if (!map.hasLayer(layers[b.status])) layers[b.status].addTo(map);
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.setView([b.lat, b.lon], Math.max(map.getZoom(), 16), {animate: false});
  markers[b.id].openPopup();
}

function showGap(g) {
  highlight.clearLayers();
  const near = [...g.before, ...g.within, ...g.after].map((id) => byId[id]);
  const candidates = g.candidates.map((c) => byId[c.id]);
  near.forEach((b) => L.circleMarker([b.lat, b.lon], {radius: 12, color: "#0b5cad", weight: 3, fill: false, interactive: false}).addTo(highlight));
  candidates.forEach((b) => L.circleMarker([b.lat, b.lon], {radius: 12, color: "#d7191c", weight: 2, dashArray: "4 3", fill: false, interactive: false}).addTo(highlight));
  const points = [...near, ...candidates].map((b) => [b.lat, b.lon]);
  if (points.length) map.fitBounds(points, {padding: [60, 60], maxZoom: 16});
}

// Missing numbers list
const range = (g) => g.count === 1 ? `${g.first}` : `${g.first}–${g.last}`;
const refs = (ids) => ids.map((id) => esc(boxTitle(byId[id]))).join(", ");
const gapList = document.getElementById("gaps");
gapList.innerHTML = DATA.gaps.map((g, i) =>
  `<li data-gap="${i}"><div><strong>${esc(range(g))}</strong>` +
  `<div class="stats">Between ${refs(g.before) || "start"} and ${refs(g.after)}</div>` +
  (g.within.length ? `<div class="stats">Also mapped: ${refs(g.within)}</div>` : "") +
  (g.candidates.length ? `<div class="stats">${g.candidates.length} unnumbered postbox${g.candidates.length > 1 ? "es" : ""} nearby</div>` : "") +
  `</div><span class="muted">${g.count}</span></li>`).join("");
gapList.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (li) showGap(DATA.gaps[li.dataset.gap]);
});

// All postboxes list, with a filter
const boxList = document.getElementById("boxes");
boxList.innerHTML = DATA.boxes.map((b) =>
  `<li data-id="${b.id}" data-search="${esc(`${b.ref} ${b.label}`.toLowerCase())}">` +
  `<span class="dot" style="background:${COLOURS[b.status]}"></span>` +
  `<span>${esc(b.ref || "–")}</span><span class="muted">${esc(b.label)}</span></li>`).join("");
boxList.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (li) { highlight.clearLayers(); showBox(byId[li.dataset.id]); }
});
const filter = document.getElementById("filter");
filter.addEventListener("input", () => {
  const q = filter.value.trim().toLowerCase();
  boxList.querySelectorAll("li").forEach((li) => { li.hidden = q && !li.dataset.search.includes(q); });
});

// Tabs between the two lists
document.getElementById("tabs").addEventListener("click", (e) => {
  const tab = e.target.dataset.tab;
  if (!tab) return;
  pageHash.set("tab", tab === "boxes" ? "" : tab);
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  gapList.hidden = tab !== "gaps";
  boxList.hidden = tab !== "boxes";
  filter.hidden = tab !== "boxes";
});

// The list shown (tab=gaps), the filter text (q=, or any text after #), the statuses unticked (hide=) and the
// map view are kept in the address (see assets/hash.js)
pageHash.search();
const linkedTab = document.querySelector(`#tabs button[data-tab="${CSS.escape(pageHash.get("tab"))}"]`);
if (linkedTab) linkedTab.click();
pageHash.input("q", filter);
pageHash.list("hide").forEach((s) => {
  const input = legend.querySelector(`input[data-status="${CSS.escape(s)}"]`);
  if (input && input.checked) {
    input.checked = false;
    input.dispatchEvent(new Event("change", {bubbles: true}));
  }
});
pageHash.map(map);
