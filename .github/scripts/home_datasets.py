"""
Fill in the Datasets section, the list of open data providers and the licence footer of the
GitHub Pages home page from the datasets.json file in each provider's data directory
(data/*/datasets.json), with a tile for each dataset linking to its CSV and GeoJSON files.

Usage: python3 home_datasets.py <main checkout> <home page>

datasets.json:
  provider     key (badge-<key> in reports/assets/style.css), name, url and attribution (HTML for the footer)
  order        where the provider comes on the page
  readme       optional: the provider's README, relative to the file, linked above its tiles
  datasets     each with a slug (its address on the page is #datasets-<provider key>-<slug>),
               a title, optional group and summary, an optional readme of its own (linked from its name), files: a path
               (relative to the datasets.json file) and an optional label, such as "2011-2023",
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
import re
import sys

REPO = os.environ.get("GITHUB_REPOSITORY", "dankarran/isleofman-opendata")
FORMATS = {".csv": "CSV", ".geojson": "GeoJSON"}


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
    with open(os.path.join(main, "reports", "reports.json")) as fp:
        return {r["slug"]: r.get("short_title") or r["title"] for r in json.load(fp)}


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


def tile(main, provider, dataset, reports, tasks):
    base = provider["dir"]
    readme = dataset.get("readme")
    title = html.escape(dataset["title"])
    if readme:
        title = f'<a href="https://github.com/{REPO}/blob/main/{base}/{readme}">{title}</a>'
    else:
        title = f"<strong>{title}</strong>"

    links = []
    for f in dataset["files"]:
        local = os.path.join(main, base, f["path"])
        fmt = FORMATS.get(os.path.splitext(f["path"])[1], os.path.splitext(f["path"])[1][1:].upper())
        text = html.escape(f"{f['label']} {fmt}" if f.get("label") else fmt)
        url = f"https://raw.githubusercontent.com/{REPO}/main/{base}/{f['path']}"
        extra = f' <span class="size">{size(local)}</span>' if os.path.isfile(local) else ""
        links.append(f'<span class="file"><a href="{url}">{text}</a>{extra}</span>')

    # a header with the name and group, the summary and files, then what uses the dataset: its reports, the
    # mapping suggestions tasks and example projects elsewhere, at the foot of the tile
    # the id gives each tile an address, such as #datasets-govim-companies, used by the main README
    anchor = html.escape(f'datasets-{provider["provider"]["key"]}-{dataset["slug"]}')
    lines = [f'      <li class="tile" id="{anchor}">', '        <div class="tile-head">', f"          {title}"]
    if dataset.get("group"):
        lines.append(f'          <p class="group">{html.escape(dataset["group"])}</p>')
    lines.append("        </div>")
    lines.append('        <div class="tile-body">')
    if dataset.get("summary"):
        lines.append(f"          <p>{html.escape(dataset['summary'])}</p>")
    # the usual pair, a CSV and a GeoJSON of the same data, share a line; any other set is one file to a line
    stems = {os.path.splitext(f["path"]) for f in dataset["files"]}
    pair = len(stems) == 2 and {e for _, e in stems} == {".csv", ".geojson"} and len({p for p, _ in stems}) == 1
    if pair or len(links) == 1:
        lines.append(f'          <p class="files">{" · ".join(links)}</p>')
    else:
        lines.append(f'          <p class="files list">{"".join(links)}</p>')
    lines.append("        </div>")

    uses = []
    related = [slug for slug in dataset.get("reports", []) if slug in reports]
    if related:
        items = [f'<div class="tile-link"><a href="reports/{html.escape(slug)}/index.html">{html.escape(reports[slug])}</a></div>'
                 for slug in related]
        uses.append(f'<div class="tile-label">Report{"s" if len(related) > 1 else ""}</div>' + "".join(items))
    used = tasks.get(f'{provider["provider"]["key"]}:{dataset.get("slug")}', [])
    if used:
        items = [f'<div class="tile-link"><a href="reports/mapping-suggestions/index.html#{html.escape(t["id"])}">'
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
             'Follow a format to download it. Where a dataset\'s name is a link, it leads to details of what\'s in it.</p>']
    for p in providers:
        info = p["provider"]
        more = ""
        if p.get("readme"):
            more = f' <a class="more" href="https://github.com/{REPO}/blob/main/{p["dir"]}/{p["readme"]}">About these datasets</a>'
        parts.append(f'\n    <h3 id="datasets-{html.escape(info["key"])}">'
                     f'<span class="badge badge-{html.escape(info["key"])}">{html.escape(info["name"])}</span>{more}</h3>')
        parts.append('    <ul class="cards">')
        parts += [tile(main, p, d, reports, tasks) for d in p["datasets"]]
        parts.append("    </ul>")
    return "\n".join(parts)


def providers_html(providers):
    items = [f'      <li><a href="{html.escape(p["provider"]["url"])}">{html.escape(p["provider"]["name"])}</a></li>'
             for p in providers]
    return '    <ul class="plain">\n' + "\n".join(items) + "\n    </ul>"


def footer_html(providers):
    lines = [f"        {p['provider']['attribution']}" for p in providers if p["provider"].get("attribution")]
    return "<footer>\n      <p>\n" + "\n".join(lines) + "</p>\n    </footer>"


def replace(page, pattern, text, what):
    page, count = re.subn(pattern, lambda m: m.group(1) + text + m.group(2), page, count=1, flags=re.S)
    if not count:
        raise SystemExit(f"{what} not found in the home page")
    return page


def main():
    main_dir, home = sys.argv[1], sys.argv[2]
    providers = load(main_dir)
    missing = {slug for p in providers for d in p["datasets"] for slug in d.get("reports", [])} - set(load_reports(main_dir))
    if missing:
        raise SystemExit(f"Unknown reports in datasets.json: {', '.join(sorted(missing))}")
    with open(home) as fp:
        page = fp.read()

    page = replace(page, r'(<h2 id="datasets">[^<]*</h2>\n).*?(\n\s*<h2 )', datasets_html(main_dir, providers, load_reports(main_dir), load_tasks(main_dir)),
                   "Datasets section")
    page = replace(page, r'(<h2 id="sources">[^<]*</h2>\n).*?(\n\s*(?:<h2 |<footer>))', providers_html(providers),
                   "Open data providers list")
    page = replace(page, r'(\n\s*)<footer>.*?</footer>()', footer_html(providers), "Footer")

    with open(home, "w") as fp:
        fp.write(page)
    print(f"{sum(len(p['datasets']) for p in providers)} datasets from {len(providers)} providers")


if __name__ == "__main__":
    main()
