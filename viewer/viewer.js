// Preview of any CSV or GeoJSON file in the repository, as a table and a map, with filters for each column.
//
// The page (viewer/index.html) is written by .github/scripts/site_pages.py, along with files.json, the list of files
// to choose from. The file to show is the main part of the address (see reports/assets/hash.js), and is read from
// GitHub, so files that aren't in files.json yet work too:
//
//   #data/openstreetmap/outputs/shops/shops.csv&q=douglas&in.shop=bakery,butcher
//
//   q=<text>             text to find in any column
//   in.<column>=<a>,<b>  values ticked
//   has.<column>=<text>  text the column contains
//   from.<column>=, to.<column>=   range of a column of numbers or dates (YYYY-MM-DD)
//   sort=<column>        column the table is sorted by, with - before it for descending order
//   show=table|map       the tab, if it isn't the one the file opens with
//   columns=all          every column in the table
//   map=                 the map view

const REPO = document.body.dataset.repo;
const MAX_BYTES = Number(document.body.dataset.maxBytes);
const RAW = `https://raw.githubusercontent.com/${REPO}/main/`;
const GITHUB = `https://github.com/${REPO}/blob/main/`;
const EMPTY = "(empty)";
const ROWS_AT_A_TIME = 200;
const VALUES_AT_A_TIME = 30;
const COLOUR = "#0b5cad";
const SMALLEST_SHAPE = 8;  // in pixels: a shape smaller than this on the map is shown as a dot

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const number = (n) => n.toLocaleString("en-GB");
const megabytes = (n) => n < 1e6 ? `${Math.max(1, Math.round(n / 1000))} KB` : `${(n / 1e6).toFixed(1)} MB`;
const urlPath = (path) => path.split("/").map(encodeURIComponent).join("/");
const viewerLink = (path) => `#${urlPath(path)}`;

// ---- Choosing a file

// The path of a file in this repository, or null for anything else. Takes a path from the top of the repository, or
// the file's address on GitHub. The path is only ever added to the end of RAW, so other sites can't be read.
function repoPath(text) {
  let path = text.trim();
  if (/^https?:/i.test(path)) {
    let url;
    try {
      url = new URL(path);
      path = decodeURIComponent(url.pathname);
    } catch (e) { return null; }
    const prefix = {
      "github.com": [`/${REPO}/blob/main/`, `/${REPO}/raw/main/`],
      "raw.githubusercontent.com": [`/${REPO}/main/`, `/${REPO}/refs/heads/main/`],
    }[url.hostname]?.find((p) => path.startsWith(p));
    if (!prefix) return null;
    path = path.slice(prefix.length);
  }
  path = path.replace(/^(\.?\/)+/, "");
  const safe = !/[\\:\u0000-\u001f]/.test(path) && path.split("/").every((part) => part && part !== "." && part !== "..");
  return safe && /\.(csv|geojson)$/i.test(path) ? path : null;
}

const fileList = fetch("files.json").then((r) => r.ok ? r.json() : []).catch(() => []);

async function showChooser(problem) {
  $("chooser").hidden = false;
  $("problem").hidden = !problem;
  $("problem").textContent = problem || "";
  const files = await fileList;
  // each directory's files together, with the finished datasets before the sources they're made from
  const directories = new Map();
  files.forEach(([path, size]) => {
    const dir = path.slice(0, path.lastIndexOf("/") + 1);
    if (!directories.has(dir)) directories.set(dir, []);
    directories.get(dir).push([path, size]);
  });
  const rank = (dir) => (dir.includes("/sources/") ? 1 : 0);
  const ordered = [...directories].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b));

  function draw() {
    const q = $("path").value.trim().toLowerCase();
    let shown = 0;
    $("files").innerHTML = ordered.map(([dir, entries]) => {
      const found = entries.filter(([path]) => path.toLowerCase().includes(q));
      shown += found.length;
      return found.length ? `<h2>${esc(dir)}</h2><ul>` + found.map(([path, size]) =>
        `<li><a href="${esc(viewerLink(path))}">${esc(path.slice(dir.length))}</a> <span class="muted">${megabytes(size)}` +
        `${size > MAX_BYTES ? ", too large to preview" : ""}</span></li>`).join("") + "</ul>" : "";
    }).join("");
    $("file-count").textContent = files.length ? `${number(shown)} file${shown === 1 ? "" : "s"}` : "";
  }
  $("path").addEventListener("input", draw);
  $("choose").addEventListener("submit", (e) => {
    e.preventDefault();
    const path = repoPath($("path").value);
    if (path) location.hash = viewerLink(path);
    else {
      $("problem").hidden = false;
      $("problem").textContent = "Enter the path of a .csv or .geojson file in this repository, or pick one from the list.";
    }
  });
  draw();
}

// ---- Reading a file

class TooLarge extends Error {}

async function download(path) {
  const listed = (await fileList).find(([p]) => p === path);
  if (listed && listed[1] > MAX_BYTES) throw new TooLarge(megabytes(listed[1]));
  const response = await fetch(RAW + urlPath(path));
  if (response.status === 404) throw new Error("There's no file at this path on the main branch of the repository.");
  if (!response.ok) throw new Error(`GitHub couldn't send the file (error ${response.status}).`);
  // the size isn't known beforehand for a file that isn't listed, or has grown since, so it's checked on the way in
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    size += value.length;
    if (size > MAX_BYTES) {
      reader.cancel();
      throw new TooLarge(`over ${megabytes(MAX_BYTES)}`);
    }
    chunks.push(value);
    $("status").textContent = `Loading… ${megabytes(size)}`;
  }
  return {bytes: new Uint8Array(await new Blob(chunks).arrayBuffer()), size};
}

// Most files are UTF-8. Some of the older planning files were saved by Excel, in whichever encoding the computer used.
function decodeText(bytes) {
  try {
    return new TextDecoder("utf-8", {fatal: true}).decode(bytes);
  } catch (e) {
    // é, ç and è in Mac files, which are hardly ever used in Windows ones
    if (bytes.some((b) => b === 0x8d || b === 0x8e || b === 0x8f)) return new TextDecoder("macintosh").decode(bytes);
    // é, ç and è in DOS files, which are punctuation or Š in Windows ones
    return new TextDecoder("windows-1252").decode(bytes)
      .replace(/(?<=[a-z])[\u201a\u2021\u0160]/g, (c) => ({"\u201a": "é", "\u2021": "ç", "\u0160": "è"}[c]));
  }
}

// Rows of a CSV file, as lists of text. Lines can end in \n, \r\n or \r, and quoted values can have any of them within.
function parseCsv(text) {
  const rows = [];
  const special = /[,\r\n]/g;
  let row = [];
  let i = 0;
  const endRow = () => {
    if (row.length > 1 || row[0] !== "") rows.push(row);
    row = [];
  };
  while (i <= text.length) {
    let value = "";
    if (text[i] === '"') {
      let start = i + 1;
      for (;;) {
        const quote = text.indexOf('"', start);
        if (quote < 0) { value += text.slice(start); i = text.length; break; }
        value += text.slice(start, quote);
        if (text[quote + 1] !== '"') { i = quote + 1; break; }
        value += '"';
        start = quote + 2;
      }
    }
    special.lastIndex = i;
    const next = special.exec(text);
    const end = next ? next.index : text.length;
    value += text.slice(i, end);
    row.push(value);
    if (!next) { endRow(); break; }
    i = end + 1;
    if (next[0] !== ",") {
      if (next[0] === "\r" && text[i] === "\n") i += 1;
      endRow();
    }
  }
  return rows;
}

// {fields, records}: each field has the key of its value in a record's values, which are all text
function readCsv(text) {
  const rows = parseCsv(text);
  const filled = (row) => row.filter((v) => v.trim()).length;
  // a line or two above the column names in some of the planning files says what is in them
  const width = rows.slice(0, 10).reduce((most, row) => Math.max(most, filled(row)), 0);
  while (width > 1 && rows.length > 1 && filled(rows[0]) < 2) rows.shift();
  const header = rows.shift() || [];
  const records = rows.filter(filled).map((values) => ({values}));
  const columns = records.reduce((most, r) => Math.max(most, r.values.length), header.length);
  const used = new Set();
  const fields = [];
  for (let key = 0; key < columns; key++) {
    const given = (header[key] || "").trim();
    if (!given && !records.some((r) => r.values[key])) continue;
    const base = given || `Column ${key + 1}`;
    let name = base;
    for (let n = 2; used.has(name); n++) name = `${base} (${n})`;
    used.add(name);
    fields.push({name, key});
  }
  const column = (names) => fields.find((f) => names.includes(f.name.toLowerCase()));
  const lat = column(["lat", "latitude"]);
  const lon = column(["lon", "lng", "long", "longitude"]);
  if (lat && lon) {
    records.forEach((r) => {
      const [y, x] = [r.values[lat.key], r.values[lon.key]];
      if (y && x && Math.abs(y) <= 90 && Math.abs(x) <= 180) r.geometry = {type: "Point", coordinates: [Number(x), Number(y)]};
    });
  }
  return {fields, records};
}

function readGeoJson(text) {
  const data = JSON.parse(text);
  const features = data.type === "FeatureCollection" ? data.features :
    data.type === "Feature" ? [data] : [{type: "Feature", properties: {}, geometry: data}];
  const fields = new Map();
  const records = features.map((feature) => {
    const values = Object.create(null);
    // properties within properties become columns of their own, such as properties.height
    const add = (properties, prefix) => Object.entries(properties || {}).forEach(([k, v]) => {
      if (v && typeof v === "object" && !Array.isArray(v)) { add(v, `${prefix}${k}.`); return; }
      const name = prefix + k;
      values[name] = v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
      if (!fields.has(name)) fields.set(name, {name, key: name});
    });
    add(feature.properties, "");
    return {values, geometry: feature.geometry};
  });
  return {fields: [...fields.values()], records};
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
// A date as YYYY-MM-DD, from that (with or without a time), 27/07/2023, 27-Jul-23 or 27 Jul 2023, or null
function asDate(text) {
  let m = /^(\d{4}-\d\d-\d\d)(?:$|[T ]\d)/.exec(text);
  if (m) return m[1];
  let day, month, year;
  if ((m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(text))) [day, month, year] = [m[1], Number(m[2]), m[3]];
  else if ((m = /^(\d{1,2})[- ]([a-z]{3})[a-z]*[- ](\d{4}|\d\d)$/i.exec(text))) {
    [day, month, year] = [m[1], MONTHS.indexOf(m[2].toLowerCase()) + 1, m[3]];
    if (year.length === 2) year = (Number(year) > 50 ? "19" : "20") + year;
  }
  if (!month || month > 12) return null;
  return `${year}-${String(month).padStart(2, "0")}-${day.padStart(2, "0")}`;
}
// Numbers, but not codes that start with a zero
const asNumber = (text) => /^-?(0|[1-9]\d*|[1-9]\d{0,2}(,\d{3})+)(\.\d+)?$/.test(text) ? Number(text.replace(/,/g, "")) : null;

// ---- Showing a file

const valueOf = (record, field) => record.values[field.key] || "";

function showFile(path, size, {fields, records}) {
  const geojson = /\.geojson$/i.test(path);
  fields.forEach((f) => {
    const values = records.map((r) => valueOf(r, f)).filter(Boolean);
    f.filled = values.length;
    // a stray value or two doesn't stop a column being dates or numbers
    const most = (parse) => values.length && values.filter((v) => parse(v) !== null).length >= values.length * 0.98;
    f.type = most(asDate) ? "date" : most(asNumber) ? "number" : "text";
    f.parse = {date: asDate, number: asNumber, text: (v) => v.toLowerCase()}[f.type];
    f.filter = {in: new Set(), has: "", from: "", to: ""};
  });
  // GeoJSON has no order of columns, and OpenStreetMap's have hundreds, most of them hardly used
  if (geojson) fields.sort((a, b) => b.filled - a.filled);
  const mapped = records.filter((r) => r.geometry);
  const defaultTab = geojson && mapped.length ? "map" : "table";

  $("status").hidden = true;
  $("viewer").hidden = false;
  $("about").innerHTML = `${number(records.length)} ${geojson ? "features" : "rows"} and ${number(fields.length)} columns, ` +
    `${megabytes(size)}. ${mapped.length && mapped.length < records.length ? `${number(mapped.length)} have a location. ` : ""}` +
    $("about").innerHTML;

  // ---- Filters

  const isFiltered = (f) => f.filter.in.size || f.filter.has || f.filter.from || f.filter.to;
  function passes(record, f, anyTicked) {
    const {in: ticked, has, from, to} = f.filter;
    const value = valueOf(record, f);
    if (!anyTicked && ticked.size && !ticked.has(value)) return false;
    if (has && !value.toLowerCase().includes(has.toLowerCase())) return false;
    if (from || to) {
      const v = value ? f.parse(value) : null;
      if (v === null) return false;
      const limit = (text) => (f.type === "number" ? Number(text) : text);
      if ((from && v < limit(from)) || (to && v > limit(to))) return false;
    }
    return true;
  }
  function search(record) {
    record.search ??= Object.values(record.values).join("\n").toLowerCase();
    return record.search;
  }
  // The records that pass every filter, apart from the values ticked in a field if it's given
  function matching(unticked) {
    const q = $("filter").value.trim().toLowerCase();
    const active = fields.filter(isFiltered);
    return records.filter((r) => (!q || search(r).includes(q)) && active.every((f) => passes(r, f, f === unticked)));
  }

  // A comma separates the values in the address, so one within a value is encoded
  const packValues = (values) => [...values].map((v) => (v || EMPTY).replace(/%/g, "%25").replace(/,/g, "%2C")).join(",");
  const unpackValues = (text) => text.split(",").map((v) => v.replace(/%2C/g, ",").replace(/%25/g, "%")).map((v) => (v === EMPTY ? "" : v));

  fields.forEach((f) => {
    if (pageHash.has(`in.${f.name}`)) f.filter.in = new Set(unpackValues(pageHash.get(`in.${f.name}`)));
    f.filter.has = pageHash.get(`has.${f.name}`);
    if (f.type !== "text") ["from", "to"].forEach((k) => { f.filter[k] = pageHash.get(`${k}.${f.name}`); });
  });
  function saveFilter(f) {
    pageHash.set(`in.${f.name}`, f.filter.in.size ? packValues(f.filter.in) : "");
    ["has", "from", "to"].forEach((k) => pageHash.set(`${k}.${f.name}`, f.filter[k]));
  }

  // A column's values, commonest in the whole file first
  function valueOrder(f) {
    if (!f.order) {
      const counts = new Map();
      records.forEach((r) => { const v = valueOf(r, f); counts.set(v, (counts.get(v) || 0) + 1); });
      f.order = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "en", {numeric: true})).map(([v]) => v);
    }
    return f.order;
  }
  // Each column opens to its filters: a range or text to find, and its values to tick. The values are always in the same
  // order, so they don't move as they're ticked: ones that no longer match the other filters are only left out.
  function drawValues(f) {
    const counts = new Map();
    matching(f).forEach((r) => {
      const v = valueOf(r, f);
      counts.set(v, (counts.get(v) || 0) + 1);
    });
    f.filter.in.forEach((v) => { if (!counts.has(v)) counts.set(v, 0); });
    const box = f.element.querySelector(".dv-values");
    const values = valueOrder(f).filter((v) => counts.has(v));
    // a value in the address that isn't in the file, so that it can be unticked
    values.push(...[...f.filter.in].filter((v) => !f.order.includes(v)));
    const limit = f.limit || VALUES_AT_A_TIME;
    // one that has been ticked stays in the list, even if it's further down than the list goes
    f.kept = new Set([...(f.kept || []), ...f.filter.in]);
    f.shownValues = values.filter((v, i) => i < limit || f.kept.has(v));
    box.innerHTML = `<p class="muted">${number(counts.size)} different value${counts.size === 1 ? "" : "s"}</p>` +
      f.shownValues.map((v, i) => `<label><input type="checkbox" data-value="${i}"${f.filter.in.has(v) ? " checked" : ""}>` +
        `<span>${v ? esc(v) : `<em>${EMPTY}</em>`}</span><span class="muted">${number(counts.get(v))}</span></label>`).join("") +
      (values.length > f.shownValues.length ? `<button type="button" data-more>Show more</button>` : "");
  }

  $("fields").innerHTML = fields.map((f, i) => {
    const input = (k, label) => `<label>${label} <input type="${f.type}"${f.type === "number" ? ' step="any"' : ""} data-filter="${k}"></label>`;
    return `<details data-field="${i}"><summary><span>${esc(f.name)}</span>` +
      `<span class="muted">${f.filled < records.length ? `${number(f.filled)} filled in` : ""}</span></summary>` +
      `<div class="dv-filter">${f.type === "text" ? "" : `<div class="dv-range">${input("from", "From")}${input("to", "To")}</div>`}` +
      `<input type="search" data-filter="has" placeholder="Contains…" aria-label="${esc(f.name)} contains">` +
      `<div class="dv-values"></div></div></details>`;
  }).join("");
  $("fields").querySelectorAll("details").forEach((el) => {
    const f = fields[el.dataset.field];
    f.element = el;
    el.querySelectorAll("[data-filter]").forEach((input) => {
      input.value = f.filter[input.dataset.filter];
      input.addEventListener("input", () => {
        f.filter[input.dataset.filter] = input.value.trim();
        saveFilter(f);
        updateSoon();
      });
    });
    el.addEventListener("toggle", () => { if (el.open) drawValues(f); });
    el.addEventListener("change", (e) => {
      if (!("value" in e.target.dataset)) return;
      const value = f.shownValues[e.target.dataset.value];
      if (e.target.checked) f.filter.in.add(value); else f.filter.in.delete(value);
      saveFilter(f);
      // keep it under the pointer, as columns above may get longer or shorter, and in focus, as it's drawn again
      const top = e.target.getBoundingClientRect().top;
      update();
      const box = el.querySelector(`[data-value="${f.shownValues.indexOf(value)}"]`);
      if (!box) return;
      $("fields").scrollTop += box.getBoundingClientRect().top - top;
      box.focus({preventScroll: true});
    });
    el.addEventListener("click", (e) => {
      if (!e.target.closest("[data-more]")) return;
      f.limit = (f.limit || VALUES_AT_A_TIME) + 100;
      drawValues(f);
    });
    if (isFiltered(f)) el.open = true;
  });
  $("find-field").hidden = fields.length <= 12;
  $("find-field").addEventListener("input", () => {
    const q = $("find-field").value.trim().toLowerCase();
    fields.forEach((f) => { f.element.hidden = !f.name.toLowerCase().includes(q); });
  });
  $("clear").addEventListener("click", () => {
    $("filter").value = "";
    pageHash.set("q", "");
    fields.filter(isFiltered).forEach((f) => {
      f.filter = {in: new Set(), has: "", from: "", to: ""};
      f.element.querySelectorAll("[data-filter]").forEach((input) => { input.value = ""; });
      saveFilter(f);
    });
    update();
  });

  // ---- Table

  let current = records;
  let limit = ROWS_AT_A_TIME;
  let sort = null;
  const sortName = pageHash.get("sort");
  const sortField = fields.find((f) => f.name === sortName) || fields.find((f) => `-${f.name}` === sortName);
  if (sortField) sort = {field: sortField, down: sortField.name !== sortName};

  const usual = geojson ? fields.filter((f) => f.filled >= records.length * 0.1).slice(0, 15) : fields.slice(0, 40);
  $("all-columns").checked = pageHash.get("columns") === "all";
  $("all-columns").closest("label").hidden = usual.length === fields.length;
  $("all-columns").addEventListener("change", () => {
    pageHash.set("columns", $("all-columns").checked ? "all" : "");
    drawTable();
  });

  function cell(value) {
    if (/^https?:\/\/\S+$/i.test(value)) return `<a href="${esc(value)}" target="_blank" rel="noopener">${esc(value)}</a>`;
    if (/^(node|way|relation)\/\d+$/.test(value)) {
      return `<a href="https://www.openstreetmap.org/${value}" target="_blank" rel="noopener">${value}</a>`;
    }
    return esc(value);
  }
  function drawTable() {
    const columns = $("all-columns").checked ? fields : fields.filter((f) => usual.includes(f) || isFiltered(f) || (sort && sort.field === f));
    $("table").innerHTML = `<thead><tr>${mapped.length ? '<th class="dv-pin"></th>' : ""}` + columns.map((f) => {
      const order = sort && sort.field === f ? ` aria-sort="${sort.down ? "descending" : "ascending"}"` : "";
      return `<th data-sort="${fields.indexOf(f)}"${order}><button type="button">${esc(f.name)}</button></th>`;
    }).join("") + "</tr></thead><tbody>" + current.slice(0, limit).map((r, i) => "<tr>" +
      (mapped.length ? `<td class="dv-pin">${r.geometry ? `<button type="button" data-row="${i}">Map</button>` : ""}</td>` : "") +
      columns.map((f) => `<td${f.type === "number" ? ' class="num"' : ""}><div>${cell(valueOf(r, f))}</div></td>`).join("") + "</tr>").join("") + "</tbody>";
    $("more").hidden = current.length <= limit;
    $("more").textContent = `Show ${number(Math.min(ROWS_AT_A_TIME, current.length - limit))} more`;
  }
  $("more").addEventListener("click", () => { limit += ROWS_AT_A_TIME; drawTable(); });
  $("table").addEventListener("click", (e) => {
    const heading = e.target.closest("[data-sort]");
    const row = e.target.closest("[data-row]");
    if (heading) {
      // up, then down, then back to the order of the file
      const field = fields[heading.dataset.sort];
      sort = !sort || sort.field !== field ? {field, down: false} : sort.down ? null : {field, down: true};
      pageHash.set("sort", sort ? (sort.down ? "-" : "") + field.name : "");
      update();
    } else if (row) {
      const record = current[row.dataset.row];
      openTab("map");
      if (!record.layer) return;
      zoomTo([record], {animate: false, maxZoom: 17});
      record.layer.openPopup();
    }
  });
  function sorted(list) {
    if (!sort) return list;
    const {field, down} = sort;
    const text = field.type === "text" ? new Intl.Collator("en", {numeric: true}) : null;
    const keyed = list.map((r) => [valueOf(r, field) ? field.parse(valueOf(r, field)) : null, r]);
    // empty values come last either way
    return keyed.sort(([a], [b]) => {
      if (a === null || b === null) return (a === null) - (b === null);
      return (text ? text.compare(a, b) : a < b ? -1 : a > b ? 1 : 0) * (down ? -1 : 1);
    }).map(([, r]) => r);
  }

  // ---- Map, made when it is first shown, as Leaflet needs to know its size

  let map = null;
  let shown = null;

  function popup(record) {
    const rows = fields.filter((f) => valueOf(record, f)).map((f) => `<tr><th>${esc(f.name)}</th><td>${cell(valueOf(record, f))}</td></tr>`);
    return rows.length ? `<table>${rows.join("")}</table>` : "No details";
  }
  const titleField = ["name", "title", "name_en", "ref"].map((n) => fields.find((f) => f.name.toLowerCase() === n)).find(Boolean);

  function zoomTo(list, options) {
    const bounds = L.latLngBounds([]);
    list.forEach((r) => { if (r.layer) bounds.extend(r.shape ? r.shape.getBounds() : r.layer.getBounds ? r.layer.getBounds() : r.layer.getLatLng()); });
    if (bounds.isValid()) map.fitBounds(bounds, {padding: [20, 20], maxZoom: 17, ...options});
  }
  function makeMap() {
    map = L.map("map", {renderer: L.canvas({tolerance: 4})});
    L.control.scale({metric: true, imperial: true}).addTo(map);
    addLocateControl(map);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    map.setView([54.23, -4.55], 10);
    const style = {color: COLOUR, weight: 2, fillOpacity: 0.15};
    const radius = mapped.length > 2000 ? 3 : 5;
    const dot = (latlng) => L.circleMarker(latlng, {radius, color: "#fff", weight: 1, fillColor: COLOUR, fillOpacity: 0.85});
    const pointToLayer = (feature, latlng) => dot(latlng);
    const addDetails = (layer, r) => {
      layer.bindPopup(() => popup(r), {maxWidth: 340, maxHeight: 280});
      if (titleField) layer.bindTooltip(() => esc(valueOf(r, titleField)) || "No name", {sticky: true});
    };
    mapped.forEach((r) => {
      // a shape that can't be drawn is left out, and still in the table
      try { r.layer = L.GeoJSON.geometryToLayer({type: "Feature", properties: {}, geometry: r.geometry}, {...style, pointToLayer}); } catch (e) { return; }
      if (!r.layer) return;
      addDetails(r.layer, r);
      if (!r.layer.getBounds) return;
      // a dot stands in for a shape until the map is zoomed in far enough to see it, which is from dotBelow
      const bounds = r.layer.getBounds();
      if (!bounds.isValid()) return;
      const size = L.bounds(map.project(bounds.getNorthWest(), 0), map.project(bounds.getSouthEast(), 0)).getSize();
      r.shape = r.layer;
      r.dot = dot(bounds.getCenter());
      r.dotBelow = Math.log2(SMALLEST_SHAPE / Math.max(size.x, size.y));
      addDetails(r.dot, r);
    });
    shown = L.layerGroup().addTo(map);
    map.on("zoomend", swapDots);
    swapDots();
    drawMap();
    pageHash.map(map, () => zoomTo(current, {animate: false}));
  }
  function swapDots() {
    mapped.forEach((r) => {
      if (!r.dot) return;
      const layer = map.getZoom() < r.dotBelow ? r.dot : r.shape;
      if (layer === r.layer) return;
      const old = r.layer;
      const open = old.isPopupOpen();
      r.layer = layer;
      if (!shown.hasLayer(old)) return;
      shown.removeLayer(old);
      shown.addLayer(layer);
      if (open) layer.openPopup();
    });
  }
  function drawMap() {
    const keep = new Set(current);
    mapped.forEach((r) => {
      if (!r.layer || keep.has(r) === shown.hasLayer(r.layer)) return;
      if (keep.has(r)) shown.addLayer(r.layer); else shown.removeLayer(r.layer);
    });
  }
  $("zoom").addEventListener("click", () => zoomTo(current));

  function openTab(name) {
    pageHash.set("show", name === defaultTab ? "" : name);
    document.querySelectorAll("#tabs [data-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === name);
      b.setAttribute("aria-pressed", b.dataset.tab === name);
    });
    $("map").hidden = $("zoom").hidden = name !== "map";
    $("table-panel").hidden = name !== "table";
    if (name !== "map") return;
    if (map) map.invalidateSize({animate: false}); else makeMap();
  }
  $("tabs").hidden = !mapped.length;
  $("tabs").addEventListener("click", (e) => { if (e.target.dataset.tab) openTab(e.target.dataset.tab); });

  // ---- Everything the filters change

  function update() {
    current = sorted(matching());
    limit = ROWS_AT_A_TIME;
    const all = current.length === records.length;
    $("count").textContent = all ? `All ${number(records.length)}` : `${number(current.length)} of ${number(records.length)}`;
    // keeps its space, so the columns don't move down when it appears
    $("clear").style.visibility = $("filter").value || fields.some(isFiltered) ? "" : "hidden";
    fields.forEach((f) => {
      f.element.classList.toggle("filtered", Boolean(isFiltered(f)));
      if (f.element.open) drawValues(f);
    });
    $("table-panel").scrollTop = 0;
    drawTable();
    if (map) drawMap();
  }
  let timer;
  function updateSoon() {
    clearTimeout(timer);
    timer = setTimeout(update, 150);
  }

  pageHash.input("q", $("filter"), true);
  $("filter").addEventListener("input", updateSoon);
  update();
  const asked = pageHash.get("show");
  openTab(mapped.length && ["map", "table"].includes(asked) ? asked : defaultTab);
}

async function start() {
  if (!pageHash.main) { showChooser(); return; }
  const path = repoPath(pageHash.main);
  if (!path) { showChooser("That isn't the path of a .csv or .geojson file in this repository."); return; }

  const name = path.slice(path.lastIndexOf("/") + 1);
  document.title = `${name} - ${document.title}`;
  document.body.classList.add("map-page");
  $("file").hidden = false;
  $("file-name").textContent = name;
  $("file-dir").textContent = path.slice(0, path.lastIndexOf("/") + 1);
  $("about").innerHTML = `<a href="${esc(RAW + urlPath(path))}">Download</a> · <a href="${esc(GITHUB + urlPath(path))}">View on GitHub</a>`;
  try {
    const {bytes, size} = await download(path);
    const text = decodeText(bytes);
    showFile(path, size, /\.geojson$/i.test(path) ? readGeoJson(text) : readCsv(text));
  } catch (e) {
    $("viewer").hidden = true;
    $("status").hidden = false;
    $("status").textContent = e instanceof TooLarge ?
      `This file is too large to preview here (${e.message}, and the most is ${megabytes(MAX_BYTES)}). You can still download it.` :
      `This file couldn't be shown. ${e.message}`;
    if (!(e instanceof TooLarge)) console.error(e);
  }
}
start();
