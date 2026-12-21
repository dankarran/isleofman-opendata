// Sortable, filterable table of the applications received in the open period, for the new planning
// applications report. Expects DATA from data.js and the period tabs and loader from years.js.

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
      // references sort by year and number: 24/00123/B
      ref: a.ref, date: a.date, type: a.type, proposal: a.proposal, address: a.address, postcode: a.postcode,
      authority: a.authority, landuse,
      // IM1 ... IM9 before IM99, and no postcode last
      district: district ? district.replace(/^IM(\d)$/, "IM0$1") : "~",
      search: a.search,
      html: `<tr><td>${esc(formatDate(a.date))}</td><td><a href="${esc(a.url)}">${esc(a.ref)}</a></td>` +
        `<td>${esc(a.type)}</td><td>${esc(a.proposal)}</td><td>${esc(a.address)}</td><td>${esc(a.postcode)}</td>` +
        `<td>${esc(district)}</td><td>${esc(a.authority)}</td><td>${landuseHtml}</td></tr>`,
    };
  }

  const table = document.getElementById("applications");
  const tbody = table.tBodies[0];
  const headers = [...table.tHead.rows[0].cells];
  const els = {filter: document.getElementById("filter"), type: document.getElementById("type"),
    count: document.getElementById("count")};
  let rows = [];
  let sortKey = "date", sortDir = -1;

  const compare = (a, b) => {
    const x = a[sortKey], y = b[sortKey];
    // empty values last whichever way round
    if (!x !== !y) return x ? -1 : 1;
    return sortDir * x.localeCompare(y, "en", {numeric: true, sensitivity: "base"}) ||
      b.ref.localeCompare(a.ref, "en", {numeric: true});
  };

  function render() {
    const q = els.filter.value.trim().toLowerCase();
    const shown = rows.filter((r) => (!q || r.search.includes(q)) && (!els.type.value || r.type === els.type.value))
      .sort(compare);
    tbody.innerHTML = shown.map((r) => r.html).join("");
    els.count.textContent = `${shown.length.toLocaleString()} of ${rows.length.toLocaleString()} shown`;
  }

  headers.forEach((th) => {
    th.tabIndex = 0;
    const sort = () => {
      const key = th.dataset.key;
      // dates and references newest first, everything else A to Z, on the first click
      sortDir = key === sortKey ? -sortDir : (key === "date" || key === "ref" ? -1 : 1);
      sortKey = key;
      pageHash.set("sort", sortKey === "date" && sortDir < 0 ? "" : (sortDir < 0 ? "-" : "") + sortKey);
      headers.forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", sortDir > 0 ? "ascending" : "descending");
      render();
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", (e) => { if (e.key === "Enter") sort(); });
  });
  [els.filter, els.type].forEach((el) => el.addEventListener("input", render));

  // The filters and the column sorted by are kept in the page's address (assets/hash.js): sort=<column>, or
  // sort=-<column> the other way round (newest first, for dates)
  pageHash.search(isPeriod);
  pageHash.input("q", els.filter, true);
  pageHash.input("type", els.type, true);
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
      const applications = await loadPeriod(key);
      if (mine !== request) return;
      rows = applications.map(row);
      render();
    } catch (err) {
      if (mine === request) els.count.textContent = err.message;
    }
  });
})();
