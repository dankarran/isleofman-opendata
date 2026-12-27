// Map and list for the mapping suggestions report.
// Expects a global DATA = {modes, places, placeGroups, tasks} (data.js), written by src/reports/mapping_suggestions

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ext = (url, text) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>`;
const OSM = "https://www.openstreetmap.org";
const JOSM = "http://127.0.0.1:8111";
const MAX_LISTED = 300;

const map = L.map("map", {preferCanvas: true});
L.control.scale({metric: true, imperial: true}).addTo(map);
addLocateControl(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, ' +
    'photo locations from <a href="https://www.mapillary.com">Mapillary</a>',
}).addTo(map);
map.setView([54.23, -4.55], 10);

// Every suggestion, with its task
const items = [];
const tasks = {};
DATA.tasks.forEach((t) => {
  tasks[t.id] = t;
  t.suggestions.forEach((s) => {
    s.task = t;
    // what it is about, which stays the same when the report is rebuilt, for links to it (open=): the note or first
    // feature, then its status, as a farm can have several suggestions
    s.about = `${t.id}/${s.osm_note ? `note/${s.osm_note}` : `${s.elements[0].type}/${s.elements[0].id}`}`;
    s.key = s.status ? `${s.about}/${s.status}` : s.about;
    s.search = [s.title, s.note, ...Object.values(s.tags || {}),
      ...(s.evidence || []).flatMap((e) => [e.text, e.address || ""])].join(" ").toLowerCase();
    items.push(s);
  });
});

const tagText = (tags) => Object.entries(tags).map(([k, v]) => `${k}=${v}`);
const hasFlag = (s, flag) => (s.flags || []).includes(flag);
// its status and any flags: "High confidence, new postcode"
const statusLabel = (s) => [(s.task.statuses || {})[s.status], ...(s.flags || []).map((f) => s.task.flags[f].toLowerCase())]
  .filter(Boolean).join(", ");

// Links to edit: iD for the first feature, JOSM (with its remote control) for all of them, adding the tags
function josmUrl(s) {
  if (s.osm_note) {  // not on a feature, so the area around it
    return `${JOSM}/load_and_zoom?left=${(s.lon - 0.001).toFixed(6)}&right=${(s.lon + 0.001).toFixed(6)}` +
      `&bottom=${(s.lat - 0.0006).toFixed(6)}&top=${(s.lat + 0.0006).toFixed(6)}`;
  }
  const objects = s.elements.map((e) => e.type[0] + e.id).join(",");
  let url = `${JOSM}/load_object?new_layer=false&relation_members=true&objects=${objects}`;
  const tags = tagText(s.tags || {});
  if (tags.length) url += `&addtags=${encodeURIComponent(tags.join("|"))}`;
  return url;
}

// Links to Mapillary's map at the places with photos nearby, such as the ends of a street, where its name signs are
function photoLinks(photos) {
  return `<h4>Mapillary photos nearby</h4><ul class="ms-photos">` + photos.map((p) =>
    `<li><span aria-hidden="true">📷</span> <span>` +
    ext(`https://www.mapillary.com/app/?lat=${p.lat}&lng=${p.lon}&z=18&dateFrom=${p.date}&dateTo=${p.date}`, p.text) +
    ` <span class="muted">${esc(p.when)}${p.pano ? ", 360°" : ""}${p.since ? ", since the note was opened" : ""}</span></span></li>`).join("") + `</ul>`;
}

// For someone who knows the answer but doesn't edit the map: a question, the start of a note to copy (OpenStreetMap's
// note page can't be given any text) and a link to leave the note, with its marker at the suggestion
function askHtml(s, ask) {
  const values = {title: s.title, fixme: (s.current || {}).fixme || (s.current || {}).FIXME || ""};
  const road = (s.evidence || []).find((e) => e.source === "Road");
  if (road) values.road = road.text;
  if (s.elements.length) values.link = `https://osm.org/${s.elements[0].type}/${s.elements[0].id}`;
  const fill = (text) => text.replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);
  const url = `${OSM}/note/new?lat=${s.lat}&lon=${s.lon}#map=19/${s.lat}/${s.lon}`;
  const start = fill(ask.note);
  return `<div class="ms-ask"><h4>Know the answer?</h4><p>${esc(fill(ask.question))}</p>` +
    `<p>${ext(url, "Leave a note on OpenStreetMap")} for a mapper to add it. You don't need an account. You could start with:</p>` +
    `<div class="ms-tag"><q>${esc(start.trim())}</q> <button type="button" data-copy="${esc(start)}">Copy</button></div>` +
    `<p class="muted">Notes are public. Share what you've seen or know yourself, not what's on another map, ` +
    `and leave out personal details such as who lives there.</p></div>`;
}

// Whether its tags replace ones the feature has, rather than being new
const changes = (s) => Object.keys(s.tags || {}).some((k) => k in (s.current || {}));
// The task's tips that apply to a suggestion: those for its flags (or else its status), for all of them, and for its photos
function tipsHtml(s) {
  const t = s.task;
  const flagTips = (s.flags || []).map((f) => (t.tips || {})[f]).filter(Boolean);
  return [...(flagTips.length ? flagTips : [(t.tips || {})[s.status]]), t.how, (s.photos || []).length && t.photo_tip]
    .filter(Boolean).map((tip) => `<p>${tip}</p>`).join("");
}

// Whether the mapping tips are unfolded, kept from one popup to the next
let tipsOpen = false;

function popup(s) {
  const t = s.task;
  const first = s.elements[0];
  let out = `<div class="ms-popup"><div class="task" style="color:${t.colour}">${esc(t.title)}` +
    ` <span class="badge ms-mode-${t.mode}">${esc(DATA.modes[t.mode])}</span></div>` +
    `<strong>${esc(s.title)}</strong>`;
  if (s.status) out += `<div class="status">${esc(statusLabel(s))}</div>`;
  if (s.note) out += `<p>${esc(s.note)}</p>`;
  const tags = tagText(s.tags || {});
  if (tags.length) {
    out += `<h4>${changes(s) ? "Change to" : "Add"}</h4>` + tags.map((tag) =>
      `<div class="ms-tag"><code>${esc(tag)}</code> <button type="button" data-copy="${esc(tag)}">Copy</button></div>`).join("");
    // all of them, one per line, as iD's text view of the tags takes them
    if (tags.length > 1) {
      out += `<div class="ms-tag"><button type="button" data-copy="${esc(tags.join("\n"))}">Copy ${tags.length === 2 ? "both" : "all"}</button></div>`;
    }
  }
  const current = Object.entries(s.current || {});
  if (current.length) {
    out += `${changes(s) ? "<h4>Now</h4>" : ""}<table>` + current.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("") + `</table>`;
  }
  if ((s.evidence || []).length) {
    out += `<h4>Seen in</h4><ul>` + s.evidence.map((e) =>
      `<li>${esc(e.source)}: ${e.url ? ext(e.url, e.text) : esc(e.text)}` +
      (e.value && tags.length && !tags.some((tag) => tag.endsWith(`=${e.value}`)) ? ` <span class="ms-other">${esc(e.value)}</span>` : "") +
      (e.address ? `<div class="muted">${esc(e.address)}</div>` : "") + `</li>`).join("") + `</ul>`;
    const more = (s.evidence_count || s.evidence.length) - s.evidence.length;
    if (more > 0) out += `<div class="muted">and ${more.toLocaleString()} more</div>`;
  }
  if ((s.photos || []).length) out += photoLinks(s.photos);
  if (s.osm_note) {
    out += `<div class="ms-ask"><h4>Know the answer?</h4><p>${ext(`${OSM}/note/${s.osm_note}`, "Reply to the note on OpenStreetMap")}. ` +
      `You'll need a free account.</p></div><h4>Or edit the map</h4>`;
  }
  const ask = (t.asks || {})[s.status] || t.ask;
  if (ask) out += askHtml(s, ask) + `<h4>Or edit the map</h4>`;
  out += `<details class="how"${tipsOpen ? " open" : ""}><summary>Mapping tips</summary>${tipsHtml(s)}</details>`;
  const features = s.osm_note ? ext(`${OSM}/note/${s.osm_note}`, `note ${s.osm_note}`)
    : s.elements.map((e) => ext(`${OSM}/${e.type}/${e.id}`, `${e.type} ${e.id}`)).join(", ");
  const editUrl = s.osm_note ? `${OSM}/edit?editor=id&note=${s.osm_note}#map=19/${s.lat}/${s.lon}`
    : `${OSM}/edit?editor=id&${first.type}=${first.id}`;
  out += `<p class="links">View: ${features}<br>` +
    `${ext(editUrl, "Edit in iD")} · ` +
    `<a href="${esc(josmUrl(s))}" class="josm">${!tags.length ? "Open" : changes(s) ? "Change" : "Add"} in JOSM</a></p></div>`;
  return out;
}

// Copy buttons and JOSM links in popups. JOSM's remote control is called in the background, so the page stays open.
map.on("popupopen", (e) => {
  const el = e.popup.getElement();
  // Unfolding the tips makes the popup taller: scroll it if it's taller than the map, and keep it in view
  const content = el.querySelector(".leaflet-popup-content");
  content.style.maxHeight = `${popupHeight}px`;
  content.style.overflowY = "auto";
  el.querySelector("details.how").addEventListener("toggle", (ev) => {
    tipsOpen = ev.target.open;
    content.style.height = "";
    const above = el.getBoundingClientRect().top - map.getContainer().getBoundingClientRect().top - 5;
    if (above < 0) map.panBy([0, above]);
  });
  el.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", () => {
    navigator.clipboard.writeText(b.dataset.copy).then(() => { b.textContent = "Copied"; });
  }));
  el.querySelectorAll("a.josm").forEach((a) => a.addEventListener("click", (ev) => {
    ev.preventDefault();
    fetch(a.href, {mode: "no-cors"})
      .then(() => { a.textContent = "Sent to JOSM"; })
      .catch(() => { a.textContent = "JOSM not found (is remote control on?)"; });
  }));
});

// A popup taller than the map scrolls, such as on a phone, rather than being cut off
const popupHeight = Math.max(180, map.getSize().y - 70);

// One marker per suggestion, coloured by task. Lower confidence, conflicts (dashed) and recently updated
// construction sites are paler.
const markers = {};
const PALE = new Set(["low", "conflict", "recent"]);
items.forEach((s) => {
  markers[s.key] = L.circleMarker([s.lat, s.lon], {
    radius: 6, color: PALE.has(s.status) ? s.task.colour : "#fff", weight: 1.5,
    dashArray: s.status === "conflict" ? "2 2" : null,
    fillColor: s.task.colour, fillOpacity: PALE.has(s.status) ? 0.35 : 0.9,
  }).bindPopup(() => popup(s), {minWidth: 260, maxWidth: 340, maxHeight: popupHeight})
    .bindTooltip(esc(s.title), {direction: "top", offset: [0, -4]})
    .on("popupopen", () => pageHash.set("open", s.key))
    .on("popupclose", () => pageHash.set("open", ""));
});
const shown = L.layerGroup().addTo(map);

// State: mode tab, place, tasks ticked in the legend, status, flags ticked and text filters
const state = {mode: "", place: "", tasks: new Set(DATA.tasks.map((t) => t.id)), status: "", flags: new Set(), q: ""};

const inPlace = (s) => !state.place || (s.places || []).includes(state.place);

const legend = document.getElementById("legend");
function drawLegend() {
  legend.innerHTML = DATA.tasks.filter((t) => !state.mode || t.mode === state.mode).map((t) =>
    `<label title="${esc(t.summary.replace(/<[^>]+>/g, ""))}"><input type="checkbox" data-task="${t.id}"${state.tasks.has(t.id) ? " checked" : ""}>` +
    `<span class="dot" style="background:${t.colour}"></span> ${esc(t.title)}` +
    `<span class="muted">${t.suggestions.filter(inPlace).length.toLocaleString()}</span></label>`).join("");
}
legend.addEventListener("change", (e) => {
  const id = e.target.dataset.task;
  if (e.target.checked) state.tasks.add(id); else state.tasks.delete(id);
  drawStatuses();
  drawFlags();
  update();
});

// The city, town, village or hamlet to show, linked to from its page in the gazetteer (place=laxey)
const placeSelect = document.getElementById("place");
Object.entries(DATA.placeGroups).forEach(([heading, types]) => {
  const group = document.createElement("optgroup");
  group.label = heading;
  DATA.places.filter((p) => types.includes(p.type)).forEach((p) => group.append(new Option(p.name, p.slug)));
  if (group.children.length) placeSelect.add(group);
});
function fitPlace(options) {
  const points = items.filter(inPlace).map((s) => [s.lat, s.lon]);
  if (state.place && points.length) map.fitBounds(points, {padding: [20, 20], maxZoom: 17, ...options});
}
placeSelect.addEventListener("change", () => {
  state.place = placeSelect.value;
  drawLegend();
  update();
  fitPlace();
});

const statusSelect = document.getElementById("status");
function drawStatuses() {
  const statuses = {};
  visibleTasks().forEach((t) => Object.assign(statuses, t.statuses || {}));
  if (!Object.hasOwn(statuses, state.status)) state.status = "";
  statusSelect.hidden = !Object.keys(statuses).length;
  statusSelect.innerHTML = `<option value="">Any status</option>` + Object.entries(statuses).map(([k, label]) =>
    `<option value="${k}"${k === state.status ? " selected" : ""}>${esc(label)}</option>`).join("");
}
// A tick box for each flag of the tasks shown, to show only suggestions with it, whatever their status
const flagBoxes = document.getElementById("flags");
function drawFlags() {
  const flags = {};
  visibleTasks().forEach((t) => Object.assign(flags, t.flags || {}));
  state.flags.forEach((f) => { if (!Object.hasOwn(flags, f)) state.flags.delete(f); });
  flagBoxes.innerHTML = Object.entries(flags).map(([f, label]) =>
    `<label><input type="checkbox" data-flag="${f}"${state.flags.has(f) ? " checked" : ""}> ${esc(label)} only</label>`).join("");
}
flagBoxes.addEventListener("change", (e) => {
  const flag = e.target.dataset.flag;
  if (e.target.checked) state.flags.add(flag); else state.flags.delete(flag);
  update();
});
statusSelect.addEventListener("change", () => { state.status = statusSelect.value; update(); });

const filter = document.getElementById("filter");
filter.addEventListener("input", () => { state.q = filter.value.trim().toLowerCase(); update(); });

const visibleTasks = () => DATA.tasks.filter((t) => (!state.mode || t.mode === state.mode) && state.tasks.has(t.id));

// The list, in each task's own order, and the markers for everything that passes the filters
const list = document.getElementById("suggestions");
const count = document.getElementById("count");
let current = [];
let limit = MAX_LISTED;

function update() {
  saveState();
  const visible = new Set(visibleTasks().map((t) => t.id));
  current = items.filter((s) => visible.has(s.task.id) && inPlace(s) && (!state.status || s.status === state.status) &&
    [...state.flags].every((f) => hasFlag(s, f)) &&
    (!state.q || s.search.includes(state.q)));
  shown.clearLayers();
  current.forEach((s) => markers[s.key].addTo(shown));
  count.textContent = `${current.length.toLocaleString()} suggestion${current.length === 1 ? "" : "s"}`;
  limit = MAX_LISTED;
  drawList();
}

function drawList() {
  list.innerHTML = current.slice(0, limit).map((s) =>
    `<li data-key="${s.key}"><span class="dot" style="background:${s.task.colour}"></span>` +
    `<div><span>${esc(s.title)}</span>` +
    `<div class="stats">${esc([tagText(s.tags || {})[0] || s.note || s.task.title, statusLabel(s)].filter(Boolean).join(" · "))}</div>` +
    `</div></li>`).join("") +
    (current.length > limit ? `<li class="more"><button type="button">Show ${Math.min(MAX_LISTED, current.length - limit)} more</button></li>` : "");
}
list.addEventListener("click", (e) => {
  if (e.target.closest("li.more")) { limit += MAX_LISTED; drawList(); return; }
  const li = e.target.closest("li[data-key]");
  if (!li) return;
  const s = items.find((x) => x.key === li.dataset.key);
  goTo(s);
  markers[s.key].openPopup();
});
// not animated, as that would get in the way of the popup moving the map to fit itself in
function goTo(s) {
  map.setView([s.lat, s.lon], Math.max(map.getZoom(), 17), {animate: false});
}

// Mode tabs
document.getElementById("modes").addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (!button) return;
  setMode(button.dataset.mode);
});
function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll("#modes button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  drawLegend();
  drawStatuses();
  drawFlags();
  update();
}

// The page's address keeps what is shown (see assets/hash.js): a task after # when it's the only one ticked
// (index.html#farm), otherwise tasks=<id>,<id> for those ticked (none: tasks=none); and mode=, place=, status=, flags=, q=, the
// suggestion whose popup is open (open=<task>/<type>/<id>/<status>) and the map view. Any other text after # is the filter text.
function saveState() {
  const ticked = DATA.tasks.filter((t) => state.tasks.has(t.id)).map((t) => t.id);
  pageHash.setMain(ticked.length === 1 ? ticked[0] : "");
  pageHash.set("tasks", ticked.length === 1 || ticked.length === DATA.tasks.length ? "" : ticked.join(",") || "none");
  pageHash.set("mode", state.mode);
  pageHash.set("status", state.status);
  pageHash.setList("flags", [...state.flags]);
}
const RENAMED = {fixme: "resolve-note"};  // tasks in older links, by the task they are now part of
const taskId = (id) => Object.hasOwn(RENAMED, id) ? RENAMED[id] : id;
const linked = pageHash.search((v) => Object.hasOwn(tasks, taskId(v)));
if (linked) state.tasks = new Set([taskId(linked)]);
else if (pageHash.has("tasks")) state.tasks = new Set(pageHash.list("tasks").map(taskId).filter((id) => Object.hasOwn(tasks, id)));
// a link to the old fixme task shows only the fixmes
state.status = pageHash.get("status") || (linked === "fixme" ? "fixme" : "");
state.flags = new Set(pageHash.list("flags"));
// new postcodes had a status of their own
if (state.status === "high-new") {
  state.status = "high";
  state.flags.add("new-postcode");
}
if (pageHash.input("place", placeSelect, true)) state.place = placeSelect.value;
if (pageHash.input("q", filter, true)) state.q = filter.value.trim().toLowerCase();
setMode(Object.hasOwn(DATA.modes, pageHash.get("mode")) ? pageHash.get("mode") : "");
// The suggestion to open, if it's among those shown. Its status may have changed since the link was copied.
const openKey = pageHash.get("open");
const opened = openKey && (current.find((s) => s.key === openKey) ||
  current.find((s) => openKey === s.about || openKey.startsWith(`${s.about}/`)));
pageHash.map(map, () => { if (opened) goTo(opened); else fitPlace({animate: false}); });
if (opened) markers[opened.key].openPopup();
else pageHash.set("open", "");
