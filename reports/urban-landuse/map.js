// Map and list for the urban land use report.
// Expects a global DATA = {landuse, tags, summary, areas} written by src/reports/urban_landuse.py

// The same colours as the land use in the other reports (company registrations, planning, land transactions)
const LANDUSE_COLOURS = {
  residential: "#e66101",
  commercial: "#5e3c99",
  retail: "#d01c8b",
  industrial: "#0571b0",
  construction: "#a6611a",
  brownfield: "#8c6d31",
  other: "#4dac26",
};

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";
const ha = (v) => v >= 10 ? `${Math.round(v).toLocaleString("en-GB")} ha` : `${v.toFixed(v >= 1 ? 1 : 2)} ha`;

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
map.setView([54.23, -4.55], 10);

const groupLabels = {};
DATA.summary.by_place.forEach((g) => { groupLabels[g.key] = g.label; });
const where = (a) => a.place || (a.parish ? `${a.parish} parish` : "Offshore");
const title = (a) => a.name || a.tags["name:gv"] || a.label;

function popup(a) {
  let out = `<strong>${esc(title(a))}</strong>`;
  out += `<div class="status" style="color:${LANDUSE_COLOURS[a.key]}">${esc(a.label)}` +
    (a.key === "other" ? ` <span class="muted">landuse=${esc(a.landuse)}</span>` : "") + `</div><table>`;
  out += `<tr><th>Place</th><td>${esc(a.place || "Outside towns, villages and hamlets")}</td></tr>`;
  if (a.parish) out += `<tr><th>Parish</th><td>${esc(a.parish)}</td></tr>`;
  out += `<tr><th>Area</th><td>${esc(ha(a.ha))}</td></tr>`;
  Object.entries(DATA.tags).forEach(([k, label]) => {
    const v = a.tags[k];
    if (!v) return;
    let value = esc(v);
    if (k === "website") value = ext(v, v.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, ""));
    if (k === "wikipedia") {
      const [lang, page] = v.includes(":") ? v.split(/:(.*)/) : ["en", v];
      value = ext(`https://${lang}.wikipedia.org/wiki/${encodeURIComponent(page.replace(/ /g, "_"))}`, v);
    }
    out += `<tr><th>${esc(label)}</th><td>${value}</td></tr>`;
  });
  out += `</table><p class="links">${ext(`${OSM}/${a.type}/${a.id}`, "View in OSM")} · ` +
    `${ext(`${OSM}/edit?${a.type}=${a.id}`, "Edit in OSM")}</p>`;
  return out;
}

const style = (a, selected) => ({
  color: selected ? "#000" : LANDUSE_COLOURS[a.key], weight: selected ? 3 : 1.5,
  fillColor: LANDUSE_COLOURS[a.key], fillOpacity: selected ? 0.55 : 0.35,
});

// One shape per area, which the legend, place and filter can hide
const shapes = {};
const byId = {};
DATA.areas.forEach((a) => {
  const id = `${a.type}/${a.id}`;
  byId[id] = a;
  shapes[id] = L.geoJSON(a.geometry, {style: () => style(a, false)})
    .bindPopup(popup(a), {maxWidth: 320})
    .bindTooltip(esc(a.name ? `${a.name} (${a.label})` : a.label), {sticky: true});
});

const els = {
  legend: document.getElementById("legend"),
  place: document.getElementById("place"),
  sort: document.getElementById("sort"),
  filter: document.getElementById("filter"),
  count: document.getElementById("count"),
  list: document.getElementById("areas"),
};
const hidden = new Set();
let selected = null;

const inPlace = (a) => !els.place.value || a.group === els.place.value;
const search = (a) => `${a.name} ${Object.values(a.tags).join(" ")} ${a.label} ${where(a)}`.toLowerCase();
const matchesFilter = (a) => {
  const q = els.filter.value.trim().toLowerCase();
  return !q || search(a).includes(q);
};

// Legend with counts for the place chosen, and a toggle per land use
function drawLegend(matching) {
  const counts = {};
  matching.forEach((a) => { counts[a.key] = (counts[a.key] || 0) + 1; });
  els.legend.innerHTML = Object.entries(DATA.landuse).filter(([k]) => counts[k]).map(([k, label]) =>
    `<label><input type="checkbox" data-landuse="${k}"${hidden.has(k) ? "" : " checked"}>` +
    `<span class="dot" style="background:${LANDUSE_COLOURS[k]}"></span> ${esc(label)}` +
    `<span class="muted">${counts[k]}</span></label>`).join("");
}
els.legend.addEventListener("change", (e) => {
  const k = e.target.dataset.landuse;
  if (e.target.checked) hidden.delete(k); else hidden.add(k);
  pageHash.setList("hide", hidden);
  update(false);
});

const SORTS = {
  place: null,  // the order written by the report: by place, then land use, then largest first
  largest: (a, b) => b.ha - a.ha,
  az: (a, b) => (a.name ? 0 : 1) - (b.name ? 0 : 1) || title(a).localeCompare(title(b), "en", {sensitivity: "base"}),
};

function update(fit) {
  const matching = DATA.areas.filter((a) => inPlace(a) && matchesFilter(a));
  drawLegend(matching);
  const shown = matching.filter((a) => !hidden.has(a.key));

  DATA.areas.forEach((a) => map.removeLayer(shapes[`${a.type}/${a.id}`]));
  shown.forEach((a) => shapes[`${a.type}/${a.id}`].addTo(map));

  const sort = SORTS[els.sort.value];
  const listed = sort ? [...shown].sort(sort) : shown;
  const named = shown.filter((a) => a.name).length;
  const total = shown.reduce((sum, a) => sum + a.ha, 0);
  els.count.textContent = `${shown.length.toLocaleString("en-GB")} area${shown.length === 1 ? "" : "s"}, ` +
    `${named} named, ${ha(total)}`;

  // headings for each place when listed by place
  let group = null;
  els.list.innerHTML = listed.map((a) => {
    let heading = "";
    if (!sort && a.group !== group) {
      group = a.group;
      heading = `<li class="ul-group">${esc(groupLabels[group] || "Outside towns, villages and hamlets")}</li>`;
    }
    const id = `${a.type}/${a.id}`;
    const sub = [a.name ? a.label : "", sort || !a.place ? where(a) : ""].filter(Boolean).join(" · ");
    return heading + `<li data-id="${id}"${id === selected ? ' class="selected"' : ""}>` +
      `<span class="dot" style="background:${LANDUSE_COLOURS[a.key]}"></span>` +
      `<span>${a.name ? esc(a.name) : `<span class="muted">${esc(a.label)}</span>`}` +
      (sub ? `<div class="stats">${esc(sub)}</div>` : "") + `</span>` +
      `<span class="muted">${esc(ha(a.ha))}</span></li>`;
  }).join("");

  if (fit && shown.length) {
    const bounds = L.featureGroup(shown.map((a) => shapes[`${a.type}/${a.id}`])).getBounds();
    map.fitBounds(bounds, {padding: [30, 30], maxZoom: 16});
  }
}

function select(id) {
  if (selected && shapes[selected]) shapes[selected].setStyle(style(byId[selected], false));
  selected = id;
  const a = byId[id];
  shapes[id].setStyle(style(a, true)).bringToFront();
  els.list.querySelectorAll("li.selected").forEach((li) => li.classList.remove("selected"));
  const li = els.list.querySelector(`li[data-id="${id}"]`);
  if (li) li.classList.add("selected");
}

els.list.addEventListener("click", (e) => {
  const li = e.target.closest("li[data-id]");
  if (!li) return;
  const id = li.dataset.id;
  select(id);
  // not animated, as that would get in the way of the popup moving the map to fit itself in
  map.fitBounds(shapes[id].getBounds(), {padding: [60, 60], maxZoom: 17, animate: false});
  shapes[id].openPopup(shapes[id].getBounds().getCenter());
});
DATA.areas.forEach((a) => {
  const id = `${a.type}/${a.id}`;
  shapes[id].on("click", () => {
    select(id);
    const li = els.list.querySelector(`li[data-id="${id}"]`);
    if (li) li.scrollIntoView({block: "nearest"});
  });
});

// The place can be given after # in the page address, such as index.html#Ramsey
els.place.addEventListener("change", () => {
  pageHash.setMain(els.place.value);
  update(true);
});
els.sort.addEventListener("change", () => update(false));
els.filter.addEventListener("input", () => update(false));

// The rest of what is shown is kept in the address too (see assets/hash.js): sort=, q=, the land uses unticked
// (hide=) and the map view. Any other text after # is the filter text.
const linked = pageHash.search((v) => [...els.place.options].some((o) => o.value === v));
if (linked) els.place.value = linked;
pageHash.input("sort", els.sort, true);
pageHash.input("q", els.filter, true);
pageHash.list("hide").forEach((k) => hidden.add(k));
update(!pageHash.view());
pageHash.map(map);
