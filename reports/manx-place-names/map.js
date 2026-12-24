// Map and list for the Manx place names report.
// Expects a global DATA = {groups, statuses, summary, places} written by src/reports/manx_place_names.py

const COLOURS = {
  manx: "#1a9641",
  possible: "#fdae61",
  missing: "#d7191c",
};

// Labels for the smaller places (localities, farms ...) only show from this zoom, to keep the map readable
const MINOR_LABEL_ZOOM = 13;

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
map.setView([54.23, -4.55], 10);

function updateLabelZoom() {
  map.getContainer().classList.toggle("pn-minor-hidden", map.getZoom() < MINOR_LABEL_ZOOM);
}
map.on("zoomend", updateLabelZoom);
updateLabelZoom();

// What is shown: a group of places (all, settlements or other), the statuses ticked in the legend and the
// places matching the search box
const state = {group: "all", statuses: new Set(Object.keys(DATA.statuses)), filter: ""};
const search = (p) => [p.name_gv, p.name, p.name_en, `${p.key}=${p.place}`].join(" ").toLowerCase();
const matches = (p) => (state.group === "all" || p.group === state.group) &&
  (!state.filter || search(p).includes(state.filter));
const shown = (p) => matches(p) && state.statuses.has(p.status);

function popup(p) {
  let out = `<strong>${esc(p.label)}</strong>`;
  out += `<div class="status" style="color:${COLOURS[p.status]}">${esc(DATA.statuses[p.status])}</div><table>`;
  const rows = [
    ["Manx name", p.name_gv], ["Name", p.name], ["English name", p.name_en], ["Type", `${p.key}=${p.place}`], ["Area", p.area],
    ["Manx elements", p.elements.join(", ")],
  ];
  rows.forEach(([label, v]) => {
    if (v) out += `<tr><th>${esc(label)}</th><td>${esc(v)}</td></tr>`;
  });
  if (p.wikidata) out += `<tr><th>Wikidata</th><td>${ext(`https://www.wikidata.org/wiki/${p.wikidata}`, p.wikidata)}</td></tr>`;
  [["enwiki", "en", "Wikipedia"], ["gvwiki", "gv", "Wikipedia (Gaelg)"]].forEach(([site, lang, label]) => {
    if (p[site]) {
      const url = `https://${lang}.wikipedia.org/wiki/${encodeURIComponent(p[site].replace(/ /g, "_"))}`;
      out += `<tr><th>${label}</th><td>${ext(url, p[site])}</td></tr>`;
    }
  });
  out += "</table>";
  if (p.status === "possible") {
    out += `<p class="links"><a href="../mapping-suggestions/index.html#manx-name-possible&open=manx-name-possible/${p.type}/${p.id}&map=17/${p.lat}/${p.lon}">Is this a Manx name? Help check it</a></p>`;
  }
  if (p.streets) {
    out += `<p class="links"><a href="../manx-street-names/${esc(p.streets)}.html">Manx street names in ${esc(p.streets_name)}</a></p>`;
  }
  out += `<p class="links">${ext(`${OSM}/${p.type}/${p.id}`, "View in OSM")} · ` +
    `${ext(`${OSM}/edit?${p.type}=${p.id}`, "Edit in OSM")}</p>`;
  return out;
}

// One marker per place, bigger for cities, towns and villages, labelled with its Manx name where it has one
const markers = L.layerGroup().addTo(map);
const markerFor = {};
DATA.places.forEach((p) => {
  const major = p.group === "settlement";
  const m = L.circleMarker([p.lat, p.lon], {
    radius: major ? 8 : 5, color: "#fff", weight: 1.5, fillColor: COLOURS[p.status], fillOpacity: 0.9,
  }).bindPopup(popup(p), {maxWidth: 320});
  m.bindTooltip(esc(p.label), {
    permanent: true, direction: "right", offset: [major ? 8 : 5, 0],
    className: `pn-label ${major ? "major" : "minor"} ${p.status}`,
  });
  markerFor[p.id] = m;
});

// Legend: a toggle per status, with counts for the group of places and search shown
const legend = document.getElementById("legend");

function renderLegend() {
  legend.innerHTML = Object.entries(DATA.statuses).map(([s, label]) => {
    const count = DATA.places.filter((p) => p.status === s && matches(p)).length;
    return `<label><input type="checkbox" data-status="${s}"${state.statuses.has(s) ? " checked" : ""}>` +
      `<span class="dot" style="background:${COLOURS[s]}"></span> ${esc(label)}` +
      `<span class="muted">${count}</span></label>`;
  }).join("");
}

legend.addEventListener("change", (e) => {
  const s = e.target.dataset.status;
  if (e.target.checked) state.statuses.add(s); else state.statuses.delete(s);
  pageHash.setList("hide", Object.keys(DATA.statuses).filter((k) => !state.statuses.has(k)));
  update();
});

// List of places, filtered by group, status and the search box
const list = document.getElementById("places");
const items = {};
list.innerHTML = DATA.places.map((p) => {
  const fallback = !p.name_gv;
  const other = p.name_gv && p.name !== p.name_gv ? p.name : "";
  return `<li data-id="${p.id}" class="${p.status}"><span class="dot"></span>` +
    `<div><span class="${fallback ? "fallback" : ""}">${esc(p.label)}</span>` +
    (other ? ` <span class="muted">${esc(other)}</span>` : "") +
    `</div><span class="muted">${esc(p.place)}</span></li>`;
}).join("");
list.querySelectorAll("li").forEach((li) => { items[li.dataset.id] = li; });
list.addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (!li) return;
  const p = DATA.places.find((x) => String(x.id) === li.dataset.id);
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.setView([p.lat, p.lon], Math.max(map.getZoom(), 14), {animate: false});
  markerFor[p.id].openPopup();
});

document.getElementById("filter").addEventListener("input", (e) => {
  state.filter = e.target.value.trim().toLowerCase();
  update();
});

// Group tabs: all places, cities/towns/villages, or the smaller places
const tabs = document.getElementById("groups");
tabs.addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (!button) return;
  tabs.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === button));
  state.group = button.dataset.group;
  pageHash.set("group", state.group === "all" ? "" : state.group);
  update();
});

function update() {
  DATA.places.forEach((p) => {
    const m = markerFor[p.id];
    const visible = shown(p);
    if (visible && !markers.hasLayer(m)) markers.addLayer(m);
    else if (!visible && markers.hasLayer(m)) markers.removeLayer(m);
    items[p.id].hidden = !visible;
  });
  // while searching, label the matching smaller places at any zoom
  map.getContainer().classList.toggle("pn-searching", Boolean(state.filter));
  renderLegend();
}

// The group of places (group=), the statuses unticked (hide=), the filter text (q=, or any text after #) and the
// map view are kept in the address (see assets/hash.js)
pageHash.search();
const linkedGroup = tabs.querySelector(`button[data-group="${CSS.escape(pageHash.get("group"))}"]`);
if (linkedGroup) {
  tabs.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === linkedGroup));
  state.group = linkedGroup.dataset.group;
}
pageHash.list("hide").forEach((s) => state.statuses.delete(s));
const filterBox = document.getElementById("filter");
if (pageHash.input("q", filterBox, true)) state.filter = filterBox.value.trim().toLowerCase();
update();
pageHash.map(map);
