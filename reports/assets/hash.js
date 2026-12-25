// The state of a report's page (its filters and map view) kept in the address after #, so a link opens the
// page as it was when the link was copied:
//
//   #<main>&<key>=<value>&<key>=<value>
//
// <main> is what the report has always taken after #: a period (company registrations: #2026), a task
// (mapping suggestions: #farm), a postcode (#IM2%204D), a street (gazetteer: ramsey.html#poyll-dooey-road) or a
// place (urban land use: #Ramsey). Anything else there is text to filter by, so #ballakilley works anywhere
// there's a filter box. Options follow, in any order, all of them optional:
//
//   q=<text>                 the filter box
//   map=<zoom>/<lat>/<lon>   the map view, as in openstreetmap.org links
//   hide=<key>,<key>         entries unticked in the legend
//   locate=on                shows where the reader is, as the button under the zoom control does (see header.js)
//   and the report's own: its selects and tabs by name (sort=, type=, status=, group= ...)
//
// Values are encoded as in a URL, except "/" and ",". A setting left at its default is left out, so links stay
// short. The page updates the address as things change (without adding to the browser history); a new address
// typed or pasted over it reloads the page to show it.
//
// Expects to be loaded before the report's own script, which reads and writes the state with pageHash.

const pageHash = (() => {
  const decode = (s) => {
    try { return decodeURIComponent(s); } catch (e) { return s; }
  };
  const encode = (s) => encodeURIComponent(s).replace(/%2F/g, "/").replace(/%2C/g, ",");

  function parse() {
    const state = {main: "", options: {}};
    location.hash.slice(1).split("&").forEach((part, i) => {
      if (!part) return;
      const eq = part.indexOf("=");
      if (eq < 0) {
        if (i === 0) state.main = decode(part);
      } else {
        state.options[decode(part.slice(0, eq))] = decode(part.slice(eq + 1));
      }
    });
    return state;
  }

  let state = parse();

  function write() {
    const parts = state.main ? [encode(state.main)] : [];
    // the filter text first and the map view last, the report's own options between in the order set
    const keys = Object.keys(state.options).sort((a, b) =>
      (a === "q" ? -1 : a === "map" ? 1 : 0) - (b === "q" ? -1 : b === "map" ? 1 : 0));
    keys.forEach((k) => parts.push(`${encode(k)}=${encode(state.options[k])}`));
    const hash = parts.length ? "#" + parts.join("&") : "";
    if (hash !== location.hash) history.replaceState(null, "", hash || location.pathname + location.search);
  }

  // A different address typed or pasted in: show it as a new page would
  window.addEventListener("hashchange", () => location.reload());

  const api = {
    // What's after # before any options
    get main() { return state.main; },
    setMain(value) {
      state.main = value || "";
      write();
    },

    // Call once, before reading q, with a test for the values main can be in this report: any other main is taken
    // as the filter text (unless q is given too). Returns the main value if it is one of those, or "".
    search(isMain) {
      if (state.main && !(isMain && isMain(state.main))) {
        if (!("q" in state.options)) state.options.q = state.main;
        state.main = "";
        write();
      }
      return state.main;
    },

    get(key) { return state.options[key] ?? ""; },
    has(key) { return key in state.options; },
    // An empty value (or null) takes the option out
    set(key, value) {
      if (value === "" || value === null || value === undefined) delete state.options[key];
      else state.options[key] = String(value);
      write();
    },

    // A list, such as the legend entries unticked
    list(key) { return api.get(key).split(",").filter(Boolean); },
    setList(key, values) { api.set(key, [...values].join(",")); },

    // Ties an input or select to an option: sets it from the address (a select only to one of its options), and
    // keeps the option up to date as it changes, leaving it out at the value it had to begin with. Unless quiet,
    // an input event is sent when it is set from the address, so the report filters by it. Returns whether it was.
    input(key, el, quiet) {
      const initial = el.value;
      el.addEventListener("input", () => api.set(key, el.value === initial ? "" : el.value));
      el.addEventListener("change", () => api.set(key, el.value === initial ? "" : el.value));
      if (!api.has(key)) return false;
      const value = api.get(key);
      if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === value)) return false;
      el.value = value;
      if (!quiet) el.dispatchEvent(new Event("input"));
      return true;
    },

    // The map view in the address, as {center, zoom}, or null
    view() {
      const m = api.get("map").split("/").map(Number);
      if (m.length !== 3 || m.some((n) => !isFinite(n))) return null;
      return {center: [m[1], m[2]], zoom: m[0]};
    },

    // Shows the map view in the address if there is one, otherwise calls fallback() (which sets the report's
    // usual view), then keeps the address up to date as the map moves.
    map(map, fallback) {
      const view = api.view();
      if (view) {
        map.setView(view.center, view.zoom);
        api.track(map);
        return;
      }
      if (fallback) fallback();
      // The report's usual view isn't kept, so a page that hasn't been changed keeps a short address: tracking
      // starts once a move to it that is still animating (a pan or zoom) has finished. Leaflet starts a zoom
      // animation in the next frame, so this looks then.
      requestAnimationFrame(() => setTimeout(() => {
        const moving = map._animatingZoom || (map._panAnim && map._panAnim._inProgress) || map._flyToFrame;
        if (moving) map.once("moveend", () => setTimeout(() => api.track(map), 0));
        else api.track(map);
      }, 0));
    },
    // Leaves the map view out of the address while this position (where the reader is) is in view, so a copied link
    // doesn't give it away. Not only for the move to it, as zooming in or out afterwards keeps it in the centre.
    keepOut(map, latlng) {
      map._pageHashPrivate = latlng;
      map._pageHashReleased = false;
      if (map.getBounds().contains(latlng)) api.set("map", "");
    },
    // Once the position is no longer shown, the view goes in the address again as soon as the map is moved. Zooming
    // alone doesn't count, as that leaves the position exactly in the centre.
    release(map) { map._pageHashReleased = true; },
    track(map) {
      if (map._pageHashTracked) return;
      map._pageHashTracked = true;
      map.on("moveend", () => {
        const own = map._pageHashPrivate;
        if (own) {
          const centred = () => map.latLngToContainerPoint(own).distanceTo(map.getSize().divideBy(2)) < 10;
          if (map._pageHashReleased ? centred() : map.getBounds().contains(own)) {
            api.set("map", "");
            return;
          }
          if (map._pageHashReleased) map._pageHashPrivate = null;
        }
        const c = map.getCenter();
        const zoom = Math.round(map.getZoom() * 100) / 100;
        const digits = zoom >= 15 ? 5 : zoom >= 10 ? 4 : 3;
        api.set("map", `${zoom}/${c.lat.toFixed(digits)}/${c.lng.toFixed(digits)}`);
      });
      map.fire("pagehashready");  // showing the view the page opens with
    },
  };
  return api;
})();
