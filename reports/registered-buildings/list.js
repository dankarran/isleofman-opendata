// Status and text filters for the table of every building, written by src/reports/registered_buildings.py

const statusSelect = document.getElementById("status");
const filter = document.getElementById("filter");
const rows = [...document.querySelectorAll("#buildings tbody tr")];
const searchText = new Map(rows.map((tr) => [tr, tr.textContent.toLowerCase()]));

function update() {
  const q = filter.value.trim().toLowerCase();
  let count = 0, others = 0;
  rows.forEach((tr) => {
    const found = searchText.get(tr).includes(q);
    tr.hidden = !(found && (statusSelect.value === "all" || tr.dataset.status === statusSelect.value));
    if (!tr.hidden) count++;
    else if (found) others++;
  });
  document.getElementById("count").textContent = `${count} building${count === 1 ? "" : "s"}` +
    (q && others ? ` (and ${others} with another status)` : "");
}

statusSelect.addEventListener("change", update);
filter.addEventListener("input", update);

// The filters are kept in the address, as on the map (see assets/hash.js)
pageHash.search();
pageHash.input("status", statusSelect, true);
pageHash.input("q", filter, true);
update();
