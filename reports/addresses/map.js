// Map and list for the addresses report.
// Expects a global DATA = {statuses, parts, places, tasks, addresses} (data.js), written by src/reports/addresses.py

const COLOURS = {full: "#1a9641", partial: "#fdae61"};
const SUGGESTED = "#0b5cad";  // outline of an address with a mapping suggestion
const MAX_LISTED = 300;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const number = (n) => n.toLocaleString("en-GB");
const OSM = "https://www.openstreetmap.org";
const SUGGESTIONS = "../mapping-suggestions/index.html";

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
map.setView([54.23, -4.55], 10);

// The address on one line, as it would be written: 5 Kelly's Court, Peel, IM5 1AP
function addressText(t) {
  const street = t.substreet || t.street || t.place;
  const parts = [t.unit && (/^(unit|flat|apartment|suite|shop|office)/i.test(t.unit) ? t.unit : `Unit ${t.unit}`), t.housename,
    [t.housenumber, street].filter(Boolean).join(" "), t.street, t.locality, t.place,
    t.city || t.town || t.village || t.hamlet, t.postcode];
  return [...new Set(parts.filter((v) => v && (v === parts[2] || v !== street)))].join(", ");
}

const byId = {};
DATA.addresses.forEach((a) => {
  a.missing = a.missing || [];
  a.places = a.places || [];
  a.suggestions = a.suggestions || [];
  a.status = a.missing.length ? "partial" : "full";
  a.text = addressText(a.tags || {});
  a.title = a.name || a.text || "Address";
  a.search = `${a.name || ""} ${a.text}`.toLowerCase();
  byId[a.id] = a;
});

const missingText = (a) => `No ${a.missing.map((part) => DATA.parts[part].toLowerCase()).join(", ")}`;

function popup(a) {
  let out = `<strong>${esc(a.title)}</strong>`;
  if (a.name && a.text) out += `<div>${esc(a.text)}</div>`;
  out += `<div class="status">${esc(DATA.statuses[a.status])}</div>`;
  if (a.missing.length) out += `<div class="muted">${esc(missingText(a))}</div>`;
  out += `<table>` + Object.entries(a.tags || {}).map(([k, v]) =>
    `<tr><th>addr:${esc(k)}</th><td>${esc(v)}</td></tr>`).join("") + `</table>`;
  // to the suggestion's popup on the mapping suggestions map
  a.suggestions.forEach((s) => {
    const task = DATA.tasks[s.task];
    out += `<p class="links"><a href="${SUGGESTIONS}#${s.task}&open=${esc(s.open)}">${esc(task.text)}</a> ` +
      `<span class="muted">${esc(task.statuses[s.status] || "")}</span></p>`;
  });
  out += `<p class="links">${ext(`${OSM}/${a.id}`, "View in OSM")} · ` +
    `${ext(`${OSM}/edit?${a.id.replace("/", "=")}`, "Edit in OSM")}</p>`;
  return out;
}

// One marker per address, smaller when zoomed out, as there are thousands of them
const radius = () => { const z = map.getZoom(); return z >= 17 ? 7 : z >= 15 ? 5 : z >= 13 ? 3.5 : 2.5; };
const shown = L.layerGroup().addTo(map);
DATA.addresses.forEach((a) => {
  const suggested = a.suggestions.length > 0;
  a.marker = L.circleMarker([a.lat, a.lon], {
    radius: radius(), color: suggested ? SUGGESTED : "#fff", weight: suggested ? 1.5 : 0.7,
    fillColor: COLOURS[a.status], fillOpacity: 0.9,
  }).bindPopup(() => popup(a), {maxWidth: 320})
    .bindTooltip(() => esc(a.title), {direction: "top", offset: [0, -4]})
    .on("popupopen", () => pageHash.set("open", a.id))
    .on("popupclose", () => pageHash.set("open", ""));
});
let drawnRadius = radius();
map.on("zoomend", () => {
  if (radius() === drawnRadius) return;
  drawnRadius = radius();
  DATA.addresses.forEach((a) => a.marker.setRadius(drawnRadius));
});

const els = {};
["legend", "place", "missing", "suggestion", "filter", "count", "addresses"].forEach((id) => { els[id] = document.getElementById(id); });
const hidden = new Set();
const placeIndex = {};
DATA.places.forEach((p, i) => { placeIndex[p.slug] = i; });

function inPlace(a) {
  const place = els.place.value;
  if (!place) return true;
  return place === "outside" ? !a.places.length : a.places.includes(placeIndex[place]);
}
function matches(a) {
  const {value: missing} = els.missing, {value: suggestion} = els.suggestion;
  return inPlace(a) && (!missing || a.missing.includes(missing)) &&
    (!suggestion || (suggestion === "any" ? a.suggestions.length > 0 : a.suggestions.some((s) => s.task === suggestion)));
}

// Legend with counts for what the filters match, and a toggle for each status
function drawLegend(matching) {
  els.legend.innerHTML = Object.entries(DATA.statuses).map(([k, label]) =>
    `<label><input type="checkbox" data-status="${k}"${hidden.has(k) ? "" : " checked"}>` +
    `<span class="dot" style="background:${COLOURS[k]}"></span> ${esc(label)}` +
    `<span class="muted">${number(matching.filter((a) => a.status === k).length)}</span></label>`).join("") +
    `<div><span class="dot ad-suggested"></span> Outlined: has a mapping suggestion` +
    `<span class="muted">${number(matching.filter((a) => a.suggestions.length).length)}</span></div>`;
}
els.legend.addEventListener("change", (e) => {
  const k = e.target.dataset.status;
  if (e.target.checked) hidden.delete(k); else hidden.add(k);
  pageHash.setList("hide", hidden);
  update();
});

let current = [];
let limit = MAX_LISTED;

function update() {
  const q = els.filter.value.trim().toLowerCase();
  const matching = DATA.addresses.filter((a) => matches(a) && (!q || a.search.includes(q)));
  drawLegend(matching);
  current = matching.filter((a) => !hidden.has(a.status));
  const keep = new Set(current);
  DATA.addresses.forEach((a) => {
    if (keep.has(a) === shown.hasLayer(a.marker)) return;
    if (keep.has(a)) shown.addLayer(a.marker); else shown.removeLayer(a.marker);
  });
  els.count.textContent = `${number(current.length)} address${current.length === 1 ? "" : "es"}`;
  limit = MAX_LISTED;
  els.addresses.scrollTop = 0;
  drawList();
}

function drawList() {
  els.addresses.innerHTML = current.slice(0, limit).map((a) => {
    const stats = [a.name ? a.text : "", a.missing.length ? missingText(a) : "",
      ...a.suggestions.map((s) => `Suggestion: ${DATA.tasks[s.task].text.toLowerCase()}`)].filter(Boolean).join(" · ");
    return `<li data-id="${a.id}"><span class="dot" style="background:${COLOURS[a.status]}"></span>` +
      `<div><span>${esc(a.title)}</span>${stats ? `<div class="stats">${esc(stats)}</div>` : ""}</div></li>`;
  }).join("") + (current.length > limit ?
    `<li class="more"><button type="button">Show ${number(Math.min(MAX_LISTED, current.length - limit))} more</button></li>` : "");
}
els.addresses.addEventListener("click", (e) => {
  if (e.target.closest("li.more")) { limit += MAX_LISTED; drawList(); return; }
  const li = e.target.closest("li[data-id]");
  if (!li) return;
  goTo(byId[li.dataset.id]);
  byId[li.dataset.id].marker.openPopup();
});
// not animated, as that would get in the way of the popup moving the map to fit itself in
function goTo(a) {
  map.setView([a.lat, a.lon], Math.max(map.getZoom(), 18), {animate: false});
}

function fit(options) {
  const points = DATA.addresses.filter(inPlace).map((a) => [a.lat, a.lon]);
  if (points.length) map.fitBounds(points, {padding: [20, 20], maxZoom: 17, ...options});
}
els.place.addEventListener("change", () => { update(); fit(); });
els.missing.addEventListener("change", update);
els.suggestion.addEventListener("change", update);
els.filter.addEventListener("input", update);

// What is shown is kept in the page's address (see assets/hash.js): place=, missing=, suggestion=, q=, the statuses
// unticked (hide=), the address whose popup is open (open=way/123) and the map view. Text after # is the filter text.
pageHash.search();
["place", "missing", "suggestion"].forEach((k) => pageHash.input(k, els[k], true));
pageHash.input("q", els.filter, true);
pageHash.list("hide").forEach((k) => hidden.add(k));
update();
const opened = current.find((a) => a.id === pageHash.get("open"));
pageHash.map(map, () => { if (opened) goTo(opened); else fit({animate: false}); });
if (opened) opened.marker.openPopup();
else pageHash.set("open", "");
