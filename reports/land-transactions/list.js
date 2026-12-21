// Sortable, filterable table of the transactions completed in the open period, for the new land
// transactions report. Expects DATA from data.js and the period tabs and loader from years.js.

(() => {
  const nonGeographic = new Set(DATA.non_geographic_districts);

  function row(a) {
    const l = a.location;
    const district = a.postcode ? a.postcode.split(" ")[0] : "";
    let landuse = "", landuseHtml = "";
    if (l && l.approx) {
      // postcode not in OpenStreetMap: placed in its sector, linked to it in the Postcodes report
      landuse = "~approximate " + l.approx;
      landuseHtml = `<span class="dot lu-approx"></span>Postcode not in OpenStreetMap; approximately in ` +
        `<a href="../postcodes/index.html#${encodeURIComponent(l.approx)}">${esc(l.approx)}</a>`;
    } else if (l) {
      landuse = l.landuseLabel;
      landuseHtml = `<span class="dot lu-${esc(l.landuse)}"></span>${esc(l.landuseLabel)}`;
    } else if (nonGeographic.has(district)) {
      landuse = "~non-geographic";
      landuseHtml = '<span class="muted">Non-geographic postcode</span>';
    } else if (a.postcode) {
      landuse = "~not in osm";
      landuseHtml = '<span class="muted">Postcode not in OpenStreetMap</span>';
    }
    return {
      id: a.id, date: a.date, acquired: a.acquired, price: a.price, value: a.value, band: a.band,
      address: a.address, postcode: a.postcode, parish: a.parish, landuse,
      // IM1 ... IM9 before IM99, and no postcode last
      district: district ? district.replace(/^IM(\d)$/, "IM0$1") : "~",
      search: a.search,
      html: `<tr><td>${esc(formatDate(a.date))}</td><td>${esc(formatDate(a.acquired))}</td>` +
        `<td class="num">${a.price ? esc(formatPrice(a.price)) : '<span class="muted">None</span>'}</td>` +
        `<td class="num">${esc(formatPrice(a.value))}</td><td>${esc(a.address)}</td><td>${esc(a.postcode)}</td>` +
        `<td>${esc(district)}</td><td>${esc(a.parish)}</td><td>${landuseHtml}</td></tr>`,
    };
  }

  const NUMERIC = new Set(["price", "value"]);
  const table = document.getElementById("transactions");
  const tbody = table.tBodies[0];
  const headers = [...table.tHead.rows[0].cells];
  const els = {filter: document.getElementById("filter"), band: document.getElementById("band"),
    count: document.getElementById("count")};
  let rows = [];
  let sortKey = "date", sortDir = -1;

  const compare = (a, b) => {
    const x = a[sortKey], y = b[sortKey];
    const empty = (v) => v === null || v === undefined || v === "";
    // empty values last whichever way round
    if (empty(x) !== empty(y)) return empty(x) ? 1 : -1;
    const order = empty(x) ? 0 : NUMERIC.has(sortKey) ? x - y :
      String(x).localeCompare(String(y), "en", {numeric: true, sensitivity: "base"});
    return sortDir * order || b.date.localeCompare(a.date) || a.address.localeCompare(b.address);
  };

  function render() {
    const q = els.filter.value.trim().toLowerCase();
    const shown = rows.filter((r) => (!q || r.search.includes(q)) && (!els.band.value || r.band === els.band.value))
      .sort(compare);
    tbody.innerHTML = shown.map((r) => r.html).join("");
    els.count.textContent = `${shown.length.toLocaleString()} of ${rows.length.toLocaleString()} shown`;
  }

  headers.forEach((th) => {
    th.tabIndex = 0;
    const sort = () => {
      const key = th.dataset.key;
      // dates newest first and prices highest first, everything else A to Z, on the first click
      sortDir = key === sortKey ? -sortDir : (key === "date" || key === "acquired" || NUMERIC.has(key) ? -1 : 1);
      sortKey = key;
      pageHash.set("sort", sortKey === "date" && sortDir < 0 ? "" : (sortDir < 0 ? "-" : "") + sortKey);
      headers.forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", sortDir > 0 ? "ascending" : "descending");
      render();
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", (e) => { if (e.key === "Enter") sort(); });
  });
  [els.filter, els.band].forEach((el) => el.addEventListener("input", render));

  // The filters and the column sorted by are kept in the page's address (assets/hash.js): sort=<column>, or
  // sort=-<column> the other way round (newest first, for dates)
  pageHash.search(isPeriod);
  pageHash.input("q", els.filter, true);
  pageHash.input("band", els.band, true);
  const linkedSort = headers.find((h) => h.dataset.key === pageHash.get("sort").replace(/^-/, ""));
  if (linkedSort) {
    sortKey = linkedSort.dataset.key;
    sortDir = pageHash.get("sort").startsWith("-") ? -1 : 1;
    headers.forEach((h) => h.removeAttribute("aria-sort"));
    linkedSort.setAttribute("aria-sort", sortDir > 0 ? "ascending" : "descending");
  }

  // a slower load for an earlier tab is ignored
  let request = 0;
  periodTabs(document.getElementById("periods"), async (key) => {
    const mine = ++request;
    els.count.textContent = "Loading…";
    try {
      const transactions = await loadPeriod(key);
      if (mine !== request) return;
      rows = transactions.map(row);
      render();
    } catch (err) {
      if (mine === request) els.count.textContent = err.message;
    }
  });
})();
