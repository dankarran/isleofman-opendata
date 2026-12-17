// Sortable, filterable table of every company for the new company registrations report.
// Expects a global DATA from data.js, written by src/reports/company_registrations.py (see map.js).

(() => {
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const formatDate = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
  const nonGeographic = new Set(DATA.non_geographic_districts);

  const rows = DATA.companies.map(([name, number, date, type, postcode, loc, id, address]) => {
    const l = loc >= 0 ? DATA.locations[loc] : null;
    const district = postcode ? postcode.split(" ")[0] : "";
    let landuse = "", landuseHtml = "";
    if (l) {
      landuse = l[5];
      landuseHtml = `<span class="dot lu-${esc(l[4])}"></span>${esc(l[5])}`;
    } else if (nonGeographic.has(district)) {
      landuse = "~non-geographic";
      landuseHtml = '<span class="muted">Non-geographic postcode</span>';
    } else if (postcode) {
      landuse = "~not in osm";
      landuseHtml = '<span class="muted">Postcode not in OpenStreetMap</span>';
    }
    const url = id.startsWith("http") ? id : DATA.company_url + id;
    return {
      name, number, date, type: DATA.types[type], postcode, address, landuse,
      // IM1 ... IM9 before IM99, and no postcode last
      district: district ? district.replace(/^IM(\d)$/, "IM0$1") : "~",
      year: date.slice(0, 4),
      search: [name, number, postcode, address].join(" ").toLowerCase(),
      html: `<tr><td>${esc(formatDate(date))}</td><td><a href="${esc(url)}">${esc(name)}</a></td>` +
        `<td>${esc(number)}</td><td>${esc(DATA.types[type])}</td><td>${esc(postcode)}</td><td>${esc(district)}</td>` +
        `<td>${landuseHtml}</td><td>${esc(address)}</td></tr>`,
    };
  });

  const table = document.getElementById("companies");
  const tbody = table.tBodies[0];
  const headers = [...table.tHead.rows[0].cells];
  const els = {filter: document.getElementById("filter"), year: document.getElementById("year"),
    type: document.getElementById("type"), count: document.getElementById("count")};
  let sortKey = "date", sortDir = -1;

  const compare = (a, b) => {
    const x = a[sortKey], y = b[sortKey];
    // empty values last whichever way round
    if (!x !== !y) return x ? -1 : 1;
    return sortDir * x.localeCompare(y, "en", {numeric: true, sensitivity: "base"}) ||
      a.name.localeCompare(b.name, "en", {sensitivity: "base"});
  };

  function render() {
    const q = els.filter.value.trim().toLowerCase();
    const shown = rows.filter((r) => (!q || r.search.includes(q)) && (!els.year.value || r.year === els.year.value) &&
      (!els.type.value || r.type === els.type.value)).sort(compare);
    tbody.innerHTML = shown.map((r) => r.html).join("");
    els.count.textContent = `${shown.length.toLocaleString()} of ${rows.length.toLocaleString()} shown`;
  }

  headers.forEach((th) => {
    th.tabIndex = 0;
    const sort = () => {
      const key = th.dataset.key;
      // dates newest first, everything else A to Z, on the first click
      sortDir = key === sortKey ? -sortDir : (key === "date" ? -1 : 1);
      sortKey = key;
      headers.forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", sortDir > 0 ? "ascending" : "descending");
      render();
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", (e) => { if (e.key === "Enter") sort(); });
  });
  Object.values(els).forEach((el) => el.addEventListener("input", render));
  render();
})();
