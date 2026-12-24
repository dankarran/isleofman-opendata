// Map and list for the OpenStreetMap notes report.
// Expects a global DATA = {ages, actions, notes} written by src/reports/openstreetmap_notes.py

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="nofollow noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";
const COLOURS = Object.fromEntries(DATA.ages.map((a) => [a.key, a.colour]));
const date = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB",
  {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
const replies = (n) => n.replies ? `${n.replies} repl${n.replies === 1 ? "y" : "ies"}` : "";

// Escaped text with its web addresses as links (as in openstreetmap_notes.py)
function linkify(text) {
  let out = "", end = 0;
  for (const match of text.matchAll(/https?:\/\/[^\s<>"]+/g)) {
    const url = match[0].replace(/[.,;:!?)']+$/, "");
    out += esc(text.slice(end, match.index)) + ext(url, url);
    end = match.index + url.length;
  }
  return out + esc(text.slice(end));
}

function excerpt(text, length = 110) {
  const line = text.replace(/\s+/g, " ").trim();
  return line.length > length ? `${line.slice(0, length).trimEnd()}…` : line || "(no text)";
}

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, ' +
    'photo locations from <a href="https://www.mapillary.com">Mapillary</a>',
}).addTo(map);
map.setView([54.23, -4.55], 10);

// Link to Mapillary's map where the latest photos near a note were taken, on the day they were
function photoLink(p) {
  if (!p) return "";
  const url = `https://www.mapillary.com/app/?lat=${p.lat}&lng=${p.lon}&z=18&dateFrom=${p.date}&dateTo=${p.date}`;
  const details = [p.when, p.pano && "360°", p.since && "since the note was opened"].filter(Boolean).join(", ");
  return `<h4>Mapillary photos nearby</h4><ul class="ms-photos"><li><span aria-hidden="true">📷</span> ` +
    `<span>${ext(url, p.text)} <span class="muted">${esc(details)}</span></span></li></ul>`;
}

function popup(n) {
  const events = n.events.map((r) => `<div class="on-reply"><span class="muted">` +
    `${DATA.actions[r.action] ? `${esc(DATA.actions[r.action])} ` : ""}${date(r.date)}</span>` +
    (r.text ? `<div class="on-text">${linkify(r.text)}</div>` : "") + `</div>`).join("");
  return `<div class="ms-popup"><div class="status" style="color:${COLOURS[n.age]}">Opened ${date(n.opened)}</div>` +
    `<div class="muted">${esc(n.where)}</div>` +
    // the links and photos are above the text, so they can be seen without scrolling past a long discussion
    `<p class="links">${ext(`${OSM}/note/${n.id}`, "View or reply in OSM")} · ` +
    `${ext(`${OSM}/edit?note=${n.id}#map=19/${n.lat}/${n.lon}`, "Edit the map here")}</p>${photoLink(n.photos)}` +
    `<div class="on-reply on-text">${linkify(n.text)}</div>${events}</div>`;
}

const byId = {};
const markers = {};
DATA.notes.forEach((n) => {
  byId[n.id] = n;
  markers[n.id] = L.circleMarker([n.lat, n.lon], {
    radius: 7, color: "#fff", weight: 1.5, fillColor: COLOURS[n.age], fillOpacity: 0.9,
  }).bindPopup(() => popup(n), {maxWidth: 340, maxHeight: 320})
    .bindTooltip(esc(excerpt(n.text, 60)), {direction: "top", offset: [0, -4]});
});

const els = Object.fromEntries(["legend", "place", "replies", "sort", "filter", "count", "notes"]
  .map((id) => [id, document.getElementById(id)]));
const hidden = new Set();
let selected = null;

const searchText = (n) => [n.id, n.text, n.where, ...n.events.map((r) => r.text)].join(" ").toLowerCase();
function matches(n) {
  const q = els.filter.value.trim().toLowerCase();
  return (!els.place.value || n.group === els.place.value) &&
    (!els.replies.value || (els.replies.value === "some") === (n.replies > 0)) &&
    (!q || searchText(n).includes(q));
}

// Legend with counts for the notes that match, and a toggle per age
function drawLegend(matching) {
  els.legend.innerHTML = DATA.ages.map((a) => {
    const count = matching.filter((n) => n.age === a.key).length;
    return `<label><input type="checkbox" data-age="${a.key}"${hidden.has(a.key) ? "" : " checked"}>` +
      `<span class="dot" style="background:${a.colour}"></span> ${esc(a.label)}` +
      `<span class="muted">${count}</span></label>`;
  }).join("");
}
els.legend.addEventListener("change", (e) => {
  const key = e.target.dataset.age;
  if (e.target.checked) hidden.delete(key); else hidden.add(key);
  pageHash.setList("hide", hidden);
  update(false);
});

const SORTS = {
  newest: (a, b) => b.opened.localeCompare(a.opened) || b.id - a.id,
  oldest: (a, b) => a.opened.localeCompare(b.opened) || a.id - b.id,
  active: (a, b) => b.active.localeCompare(a.active) || b.id - a.id,
};

function update(fit) {
  const matching = DATA.notes.filter(matches);
  drawLegend(matching);
  const shown = matching.filter((n) => !hidden.has(n.age)).sort(SORTS[els.sort.value]);
  const ids = new Set(shown.map((n) => n.id));
  DATA.notes.forEach((n) => { if (ids.has(n.id)) markers[n.id].addTo(map); else markers[n.id].remove(); });

  els.count.textContent = `${shown.length} note${shown.length === 1 ? "" : "s"}`;
  els.notes.innerHTML = shown.map((n) =>
    `<li data-id="${n.id}"${n.id === selected ? ' class="selected"' : ""}>` +
    `<span class="dot" style="background:${COLOURS[n.age]}"></span><div>${esc(excerpt(n.text))}` +
    `<div class="stats">${esc([n.where, date(n.opened), replies(n)].filter(Boolean).join(" · "))}</div></div></li>`).join("");

  if (fit && shown.length) {
    map.fitBounds(L.latLngBounds(shown.map((n) => [n.lat, n.lon])), {padding: [30, 30], maxZoom: 16});
  }
}

function select(id) {
  selected = id;
  els.notes.querySelectorAll("li.selected").forEach((li) => li.classList.remove("selected"));
  const li = els.notes.querySelector(`li[data-id="${id}"]`);
  if (li) li.classList.add("selected");
  return li;
}
els.notes.addEventListener("click", (e) => {
  const li = e.target.closest("li[data-id]");
  if (!li) return;
  const n = byId[li.dataset.id];
  select(n.id);
  // not animated, as opening the popup would stop it part way
  map.setView([n.lat, n.lon], Math.max(map.getZoom(), 17), {animate: false});
  markers[n.id].openPopup();
});
DATA.notes.forEach((n) => markers[n.id].on("click", () => {
  const li = select(n.id);
  if (li) li.scrollIntoView({block: "nearest"});
}));

els.place.addEventListener("change", () => {
  pageHash.setMain(els.place.value);
  update(true);
});
[els.replies, els.sort].forEach((el) => el.addEventListener("change", () => update(false)));
els.filter.addEventListener("input", () => update(false));

// What is shown is kept in the address (see assets/hash.js): the place after #, then replies=, sort=, q=, the ages
// unticked (hide=) and the map view. Any other text after # is the filter text.
const linked = pageHash.search((v) => [...els.place.options].some((o) => o.value === v));
if (linked) els.place.value = linked;
pageHash.input("replies", els.replies, true);
pageHash.input("sort", els.sort, true);
pageHash.input("q", els.filter, true);
pageHash.list("hide").forEach((k) => hidden.add(k));
update(!pageHash.view());
pageHash.map(map);
