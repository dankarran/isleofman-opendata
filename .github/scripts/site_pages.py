"""
Write the site's main pages: the home page (index.html), and the lists of reports (reports/index.html) and datasets
(datasets/index.html), each with a tile for every report or dataset. Also writes the page of the data viewer
(viewer/index.html), and its list of the CSV and GeoJSON files in the repository (viewer/files.json). The viewer's
script and styles are in viewer/.

The reports come from reports/reports.json (written with them), and the datasets, the open data providers and their
licences from the datasets.json file in each provider's data directory (data/*/datasets.json).

Usage: python3 site_pages.py <main checkout> <site directory>

datasets.json:
  provider     key (badge-<key> in reports/assets/style.css), name, url and attribution (HTML for the footer)
  order        where the provider comes on the page
  readme       optional: the provider's README, relative to the file, linked above its tiles
  datasets     each with a slug (its address is datasets/#datasets-<provider key>-<slug>),
               a title, optional group and summary, an optional readme of its own (linked from its name), files: a path
               (relative to the datasets.json file), an optional label, such as "2011-2023", and hidden: true
               to leave it off the page (one that's more for working on the data than using it),
               and optional reports: the slugs (from reports/reports.json) of reports built
               closely on the dataset, linked from its tile, and projects: the name and url of
               other sites and apps that show what can be done with the data, also linked from it

A dataset's tile also links to the mapping suggestions tasks that use it, from
reports/mapping-suggestions/tasks.json (written with the report), where each task lists its datasets
as <provider key>:<slug>.
"""

import glob
import html
import json
import os
import subprocess
import sys
from datetime import date
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from src.page_layout import SITE_NAME, page_title, site_footer, site_header

REPO = os.environ.get("GITHUB_REPOSITORY", "dankarran/isleofman-opendata")
FORMATS = {".csv": "CSV", ".geojson": "GeoJSON"}
# the largest file the data viewer opens, in bytes, as larger ones are slow to download and filter in a browser
MAX_PREVIEW = 10_000_000


def size(path):
    n = os.path.getsize(path)
    for unit in ["bytes", "KB", "MB", "GB"]:
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" or n >= 100 else f"{n:.1f} {unit}"
        n /= 1000


def load(main):
    providers = []
    for path in glob.glob(os.path.join(main, "data", "*", "datasets.json")):
        with open(path) as fp:
            provider = json.load(fp)
        provider["dir"] = os.path.relpath(os.path.dirname(path), main)
        providers.append(provider)
    return sorted(providers, key=lambda p: (p.get("order", 99), p["provider"]["name"]))


def load_reports(main):
    """The reports, as listed in reports.json"""
    with open(os.path.join(main, "reports", "reports.json")) as fp:
        return json.load(fp)


def load_tasks(main):
    """Mapping suggestions tasks by the datasets they use (<provider key>:<slug>)"""
    path = os.path.join(main, "reports", "mapping-suggestions", "tasks.json")
    by_dataset = {}
    if os.path.isfile(path):
        with open(path) as fp:
            for task in json.load(fp):
                for ref in task.get("datasets", []):
                    by_dataset.setdefault(ref, []).append(task)
    return by_dataset


def dataset_tile(main, provider, dataset, reports, tasks):
    base = provider["dir"]
    readme = dataset.get("readme")
    title = html.escape(dataset["title"])
    if readme:
        title = f'<a href="https://github.com/{REPO}/blob/main/{base}/{readme}">{title}</a>'
    else:
        title = f"<strong>{title}</strong>"

    links = []
    files = [f for f in dataset["files"] if not f.get("hidden")]
    for f in files:
        local = os.path.join(main, base, f["path"])
        fmt = FORMATS.get(os.path.splitext(f["path"])[1], os.path.splitext(f["path"])[1][1:].upper())
        text = html.escape(f"{f['label']} {fmt}" if f.get("label") else fmt)
        url = f"https://raw.githubusercontent.com/{REPO}/main/{base}/{f['path']}"
        extra = f' <span class="size">{size(local)}</span>' if os.path.isfile(local) else ""
        if os.path.isfile(local) and os.path.getsize(local) <= MAX_PREVIEW:
            path = os.path.normpath(f"{base}/{f['path']}")
            extra += f' <a class="preview" href="../viewer/index.html#{quote(path)}" title="Preview {text}" aria-label="Preview {text}"></a>'
        links.append(f'<span class="file"><a href="{url}">{text}</a>{extra}</span>')

    # a header with the name and group, the summary and files, then what uses the dataset: its reports, the
    # mapping suggestions tasks and example projects elsewhere, at the foot of the tile
    # the id gives each tile an address, such as #datasets-govim-companies, used by the main README (and by older links to the home page, which sends them on)
    anchor = html.escape(f'datasets-{provider["provider"]["key"]}-{dataset["slug"]}')
    lines = [f'      <li class="tile" id="{anchor}">', '        <div class="tile-head">', f"          {title}"]
    if dataset.get("group"):
        lines.append(f'          <p class="group">{html.escape(dataset["group"])}</p>')
    lines.append("        </div>")
    lines.append('        <div class="tile-body">')
    if dataset.get("summary"):
        lines.append(f"          <p>{html.escape(dataset['summary'])}</p>")
    # the usual pair, a CSV and a GeoJSON of the same data, share a line; any other set is one file to a line
    stems = {os.path.splitext(f["path"]) for f in files}
    pair = len(stems) == 2 and {e for _, e in stems} == {".csv", ".geojson"} and len({p for p, _ in stems}) == 1
    if pair or len(links) == 1:
        lines.append(f'          <p class="files">{" · ".join(links)}</p>')
    else:
        lines.append(f'          <p class="files list">{"".join(links)}</p>')
    lines.append("        </div>")

    uses = []
    related = [slug for slug in dataset.get("reports", []) if slug in reports]
    if related:
        items = [f'<div class="tile-link"><a href="../reports/{html.escape(slug)}/index.html">{html.escape(reports[slug])}</a></div>'
                 for slug in related]
        uses.append(f'<div class="tile-label">Report{"s" if len(related) > 1 else ""}</div>' + "".join(items))
    used = tasks.get(f'{provider["provider"]["key"]}:{dataset.get("slug")}', [])
    if used:
        items = [f'<div class="tile-link"><a href="../reports/mapping-suggestions/index.html#{html.escape(t["id"])}">'
                 f'{html.escape(t["title"])}</a> <span class="count" title="Suggestions">{t["suggestions"]:,}</span></div>'
                 for t in used]
        uses.append('<div class="tile-label">Mapping suggestions</div>' + "".join(items))
    projects = dataset.get("projects", [])
    if projects:
        items = [f'<div class="tile-link"><a href="{html.escape(p["url"])}">{html.escape(p["name"])}</a></div>'
                 for p in projects]
        uses.append(f'<div class="tile-label">Example project{"s" if len(projects) > 1 else ""}</div>' + "".join(items))
    if uses:
        lines.append('        <div class="tile-foot">')
        lines += [f'          <div class="tile-group">{u}</div>' for u in uses]
        lines.append("        </div>")
    lines.append("      </li>")
    return "\n".join(lines)


def datasets_html(main, providers, reports, tasks):
    parts = ['    <p>Each dataset is a CSV or GeoJSON file in the '
             f'<a href="https://github.com/{REPO}/tree/main/data">GitHub repository</a>. '
             'Follow a format to download it, or the <span class="preview" role="img" aria-label="preview"></span> beside it to preview it as a table or map. '
             '<a href="../viewer/index.html">Preview any other file in the repository</a>. Where a dataset\'s name is a link, it leads to details of what\'s in it.</p>']
    for p in providers:
        info = p["provider"]
        more = ""
        if p.get("readme"):
            more = f' <a class="more" href="https://github.com/{REPO}/blob/main/{p["dir"]}/{p["readme"]}">About these datasets</a>'
        parts.append(f'\n    <h3 id="datasets-{html.escape(info["key"])}">'
                     f'<span class="badge badge-{html.escape(info["key"])}">{html.escape(info["name"])}</span>{more}</h3>')
        parts.append('    <ul class="cards">')
        parts += [dataset_tile(main, p, d, reports, tasks) for d in p["datasets"]]
        parts.append("    </ul>")
    return "\n".join(parts)


def providers_html(providers):
    items = [f'      <li><a href="{html.escape(p["provider"]["url"])}">{html.escape(p["provider"]["name"])}</a></li>'
             for p in providers]
    return '    <ul class="plain">\n' + "\n".join(items) + "\n    </ul>"


def licences_html(providers):
    lines = [f"        {p['provider']['attribution']}" for p in providers if p["provider"].get("attribution")]
    return '    <p class="licences">\n' + "\n".join(lines) + "</p>"


def report_tile(r):
    """Laid out like a dataset's tile, with where the report's data comes from and when it was updated at the foot"""
    sources = r.get("sources") or []
    label = f'<span class="tile-label">Provider{"s" if len(sources) > 1 else ""}</span>' if sources else ""
    updated = ""
    if r.get("updated"):
        d = date.fromisoformat(r["updated"])
        updated = f'<span class="updated">Updated {d.day} {d:%b %Y}</span>'
    # coloured by badge-<key> in reports/assets/style.css
    badges = " ".join(f'<span class="badge badge-{html.escape(s["key"])}">{html.escape(s["label"])}</span>' for s in sources)
    foot = ""
    if label or updated:
        foot = (f'''        <div class="tile-foot">
          <div>
            <div class="tile-meta">{label}{updated}</div>
            <div class="badges">{badges}</div>
          </div>
        </div>
''')
    return f'''      <li class="tile">
        <div class="tile-head">
          <a href="{html.escape(r["slug"])}/index.html">{html.escape(r.get("short_title") or r["title"])}</a>
        </div>
        <div class="tile-body">
          <p>{r["summary"]}</p>
        </div>
{foot}      </li>'''


def page_html(title, description, root, header, body, end="", hero=""):
    """hero: anything to go across the full width of the page, above its body"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <link rel="stylesheet" href="{root}reports/assets/style.css">
</head>
<body>
  {header}{hero}
  <main class="page">
{body}
  </main>{end}
</body>
</html>
"""


def home_html(reports, providers):
    count = sum(len(p["datasets"]) for p in providers)
    # the photo with shapes traced over it as on a map, which draw themselves in when the page opens. The drawing's
    # coordinates are the photo's pixels, and .hero-scene in style.css sizes and crops the two together.
    hero = """
  <div class="hero">
    <div class="hero-scene">
      <img src="reports/assets/hero/coast.webp" width="1996" height="940" sizes="(max-width: 700px) 200vw, 100vw"
           srcset="reports/assets/hero/coast-1200.webp 1200w, reports/assets/hero/coast.webp 1996w"
           alt="A small cottage by the path along a rocky Isle of Man shore, each traced over like shapes on a map">
      <svg viewBox="0 0 1996 940" aria-hidden="true">
        <mask id="hero-path" maskUnits="userSpaceOnUse" x="0" y="560" width="400" height="380">
          <path class="draw" pathLength="1" d="M120 940C117 915 112 890 116 862C120 800 140 793 185 768C225 748 250 742 250 720C250 695 182 672 182 648C184 630 222 617 256 607"/>
        </mask>
        <g mask="url(#hero-path)">
          <path class="footpath" d="M120 940C117 915 112 890 116 862C120 800 140 793 185 768C225 748 250 742 250 720C250 695 182 672 182 648C184 630 222 617 250 609"/>
        </g>
        <g class="building">
          <!-- level with the sea's horizon (y = 540), which its edges run towards -->
          <path class="fill" d="M158 428L350 400L456 424V600L350 612L158 598Z"/>
          <path class="draw" pathLength="1" d="M158 598L350 612L456 600"/>
          <path class="draw walls" pathLength="1" d="M158 598V428"/>
          <path class="draw walls" pathLength="1" d="M350 612V400"/>
          <path class="draw walls" pathLength="1" d="M456 600V424"/>
          <path class="draw roof" pathLength="1" d="M158 428L350 400L456 424L273 443Z"/>
        </g>
        <g class="coast">
          <path class="draw" pathLength="1" d="M1639 541L944 540C955 552 960 562 975 573C1005 592 1040 597 1075 603C1100 606 1120 602 1140 605C1165 611 1175 627 1194 635C1198 627 1196 622 1208 618C1230 612 1255 613 1275 621C1295 630 1310 636 1343 634L1292 638C1315 645 1335 658 1352 667C1362 657 1370 650 1390 645C1425 638 1475 640 1510 647C1545 654 1572 668 1581 680C1570 697 1520 697 1484 701C1535 710 1590 726 1632 738C1650 730 1670 727 1700 726C1760 725 1800 733 1850 733C1900 732 1940 726 1996 732"/>
        </g>
      </svg>
    </div>
  </div>"""
    body = f"""    <p class="tagline">Open mapping data to power your project</p>
    <p class="lede">This project takes open data for the Isle of Man and creates new data products from it:
      cleaned and combined datasets, plus reports built on top of them.
      The data and code live on <a href="https://github.com/{REPO}">GitHub</a>.</p>
    <p><a href="contributing.html">Help improve this</a>: share what you know, tell us about a mistake,
      or add to the map.</p>

    <div class="sections">
      <a id="reports" href="reports/index.html">
        <h2>Reports</h2>
        <p>Maps and tables to explore, from street names and postcodes to planning applications and the TT course.</p>
        <p class="count">{len(reports)} reports</p>
      </a>
      <a id="datasets" href="datasets/index.html">
        <h2>Datasets</h2>
        <p>Cleaned and combined data to download as CSV and GeoJSON files, for your own maps, apps and research.</p>
        <p class="count">{count} datasets from {len(providers)} providers</p>
      </a>
    </div>

    <h2 id="sources">Open data providers and licences</h2>
{providers_html(providers)}
{licences_html(providers)}"""
    # the datasets were once listed here, so send on links to one of them or to a provider's
    end = """
  <script>
    if (location.hash.startsWith("#datasets-")) location.replace("datasets/index.html" + location.hash);
  </script>"""
    return page_html(SITE_NAME, "New data products built from open data for the Isle of Man.", "",
                     site_header(root="", home=True), body, end, hero)


def section_html(name, description, body):
    """The page of a section of the site, which is a directory with the section's name"""
    return page_html(page_title(name), description, "../", site_header(root="../", section=name, index=True),
                     f"    <h1>{name}</h1>\n{body}", f"\n  {site_footer(root='../')}")


def reports_html(reports):
    return ("    <p>Maps and tables built from open data for the Isle of Man.</p>\n"
            '    <ul class="cards">\n' + "\n".join(report_tile(r) for r in reports) + "\n    </ul>")


def viewer_html():
    """The data viewer. viewer.js shows either the list of files or the file in the page's address."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title("Data viewer")}</title>
  <meta name="description" content="Preview and filter the CSV and GeoJSON files of the Isle of Man open data project.">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
  <link rel="stylesheet" href="../reports/assets/style.css">
  <link rel="stylesheet" href="viewer.css">
</head>
<body data-repo="{html.escape(REPO)}" data-max-bytes="{MAX_PREVIEW}">
  {site_header(root="../", section="Datasets")}
  <main class="page" id="chooser" hidden>
    <h1>Data viewer</h1>
    <p>Preview any CSV or GeoJSON file in the <a href="https://github.com/{REPO}">GitHub repository</a> as a table or
      map, and filter it. Pick a file, or enter its path or its address on GitHub.</p>
    <form id="choose">
      <input type="search" id="path" placeholder="data/openstreetmap/outputs/shops/shops.csv" aria-label="File">
      <button>Open</button>
    </form>
    <p id="problem" role="alert" hidden></p>
    <p class="muted" id="file-count"></p>
    <div id="files"></div>
  </main>
  <div id="file" hidden>
    <div class="report-header">
      <div class="head">
        <div>
          <p class="crumbs"><a href="index.html">Data viewer</a> / <span id="file-dir"></span></p>
          <h1 id="file-name"></h1>
        </div>
        <button type="button" class="info-toggle" aria-expanded="false" aria-controls="intro"
                title="About this file" aria-label="About this file">i</button>
      </div>
      <div class="intro" id="intro"><p id="about"></p></div>
    </div>
    <p id="status" role="status">Loading…</p>
    <div class="layout" id="viewer" hidden>
      <aside>
        <input type="search" id="filter" placeholder="Filter by any text" aria-label="Filter by any text">
        <div class="dv-count"><span id="count" role="status"></span><button type="button" id="clear" hidden>Clear filters</button></div>
        <input type="search" id="find-field" placeholder="Find a column" aria-label="Find a column" hidden>
        <div id="fields"></div>
      </aside>
      <div class="dv-main">
        <div class="tabs" id="tabs">
          <button type="button" data-tab="map">Map</button>
          <button type="button" data-tab="table">Table</button>
        </div>
        <div class="dv-panels">
          <div id="map" hidden></div>
          <button type="button" id="zoom" hidden>Zoom to results</button>
          <div id="table-panel" hidden>
            <label><input type="checkbox" id="all-columns"> Show every column</label>
            <table id="table"></table>
            <button type="button" id="more" hidden></button>
          </div>
        </div>
      </div>
    </div>
  </div>
  {site_footer(root="../")}
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script src="../reports/assets/hash.js"></script>
  <script src="../reports/assets/header.js"></script>
  <script src="viewer.js"></script>
</body>
</html>
"""


def data_files(main):
    """The path and size in bytes of every CSV and GeoJSON file in the repository"""
    paths = subprocess.run(["git", "ls-files", "-z", "*.csv", "*.geojson"], cwd=main, check=True,
                           capture_output=True, encoding="utf-8").stdout.split("\0")
    return [[p, os.path.getsize(os.path.join(main, p))] for p in sorted(paths) if p and os.path.isfile(os.path.join(main, p))]


def write(path, page):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(page)


def main(main_dir, site_dir):
    providers = load(main_dir)
    reports = load_reports(main_dir)
    names = {r["slug"]: r.get("short_title") or r["title"] for r in reports}
    missing = {slug for p in providers for d in p["datasets"] for slug in d.get("reports", [])} - set(names)
    if missing:
        raise SystemExit(f"Unknown reports in datasets.json: {', '.join(sorted(missing))}")

    write(os.path.join(site_dir, "index.html"), home_html(reports, providers))
    write(os.path.join(site_dir, "reports", "index.html"),
          section_html("Reports", "Maps and tables built from open data for the Isle of Man.", reports_html(reports)))
    write(os.path.join(site_dir, "datasets", "index.html"),
          section_html("Datasets", "Open datasets for the Isle of Man to download as CSV and GeoJSON files.",
                       datasets_html(main_dir, providers, names, load_tasks(main_dir))))
    write(os.path.join(site_dir, "viewer", "index.html"), viewer_html())
    write(os.path.join(site_dir, "viewer", "files.json"), json.dumps(data_files(main_dir), separators=(",", ":")))
    print(f"{len(reports)} reports, and {sum(len(p['datasets']) for p in providers)} datasets from {len(providers)} providers")


if __name__ == "__main__":
    main(*sys.argv[1:3])
