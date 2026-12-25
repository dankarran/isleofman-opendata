// Year tabs for the new land transactions map and table, loading each year's data file when it's opened.
// Expects DATA and YEAR_DATA from data.js, written by src/reports/land_transactions.py; each
// data-<year>.js adds YEAR_DATA[year] = {locations: {place: [...]}, transactions: [[...], ...]}.
// A place is an address or street in OpenStreetMap, or else a postcode. Locations at an address or street carry its
// name, and those in an approximate place (postcode not in OpenStreetMap) the sector code they're placed in.

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const formatDate = (iso) => iso ? new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"}) : "";
const formatPrice = (n) => n === null || n === undefined ? "" : "£" + n.toLocaleString("en-GB");

// The latest days (which can run back into the previous year), then each year, newest first
const PERIODS = [
  {
    key: "recent", label: `Latest ${DATA.recent_days} days`, count: DATA.recent, from: DATA.recent_from,
    years: DATA.years.filter((y) => y >= +DATA.recent_from.slice(0, 4)),
  },
  ...DATA.years.map((y, i) => ({key: String(y), label: String(y), count: DATA.year_totals[i], years: [y]})).reverse(),
];

// Whether a key is one of the periods, which the page's address can name (see periodTabs)
const isPeriod = (key) => PERIODS.some((p) => p.key === key);

const yearLoads = {};

function loadYear(year) {
  if (!yearLoads[year]) {
    yearLoads[year] = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = DATA.files[year];
      script.onload = () => resolve(YEAR_DATA[year]);
      script.onerror = () => { delete yearLoads[year]; reject(new Error(`Could not load the ${year} data`)); };
      document.head.appendChild(script);
    });
  }
  return yearLoads[year];
}

// The transactions completed in a period, as objects; location is null where the postcode isn't mapped
async function loadPeriod(key) {
  const period = PERIODS.find((p) => p.key === key);
  const years = await Promise.all(period.years.map(loadYear));
  const transactions = [];
  years.forEach((data) => data.transactions.forEach(([date, acquired, band, postcode, price, value, address, parish, place = postcode], i) => {
    if (period.from && date < period.from) return;
    const l = data.locations[place];
    transactions.push({
      id: `${date}-${i}`, date, acquired, band: DATA.bands[band], postcode, price, value, address, parish,
      // key: what the map groups by, the address, street or postcode or (approximate locations) the boundary it's placed in
      location: l ? {lat: l[0], lon: l[1], precision: l[2], landuse: l[3], landuseLabel: l[4],
        approx: l[3] === "approx" ? l[5] : null, key: l[3] === "approx" ? l[5] : place, label: l[5] || postcode} : null,
      search: [address, postcode, parish].join(" ").toLowerCase(),
    });
  }));
  return transactions;
}

// Tabs for the periods in container. The open one is kept in the page's #hash (see assets/hash.js), so it can be linked to;
// the latest days open first. onChange(key) is called with the period to show, at the start too.
function periodTabs(container, onChange) {
  // the period in the address, if it names one (any other text there is taken as the filter text)
  const linked = pageHash.search(isPeriod);
  container.innerHTML = PERIODS.map((p) =>
    `<button type="button" role="tab" data-key="${p.key}">${esc(p.label)} <span class="muted">${p.count.toLocaleString()}</span></button>`).join("");
  const select = (key) => {
    container.querySelectorAll("button").forEach((b) => {
      b.classList.toggle("active", b.dataset.key === key);
      b.setAttribute("aria-selected", b.dataset.key === key);
    });
    onChange(key);
  };
  container.addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button) pageHash.setMain(button.dataset.key);
    if (button) select(button.dataset.key);
  });
  select(linked || "recent");
}
