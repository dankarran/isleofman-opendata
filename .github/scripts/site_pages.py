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
FORMATS = {".csv": "CSV", ".geojson": "GeoJSON", ".tif": "GeoTIFF", ".pmtiles": "PMTiles"}
PREVIEWED = (".csv", ".geojson")  # the formats the data viewer opens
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
        if f["path"].endswith(PREVIEWED) and os.path.isfile(local) and os.path.getsize(local) <= MAX_PREVIEW:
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
    parts = ['    <p>Most datasets are CSV or GeoJSON files, and all are in the '
             f'<a href="https://github.com/{REPO}/tree/main/data">GitHub repository</a>. '
             'Follow a format to download it, or the <span class="preview" role="img" aria-label="preview"></span> beside a CSV or GeoJSON file to preview it as a table or map. '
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
        <!-- the footpath's dashes are shapes, to narrow from 10 in the foreground to 4.5 at the cottage. The line along
             their middle, in the mask, reveals them. -->
        <mask id="hero-path" maskUnits="userSpaceOnUse" x="0" y="560" width="400" height="380">
          <path class="draw" pathLength="1" d="M120 940C117 915 112 890 116 862C120 800 140 793 185 768C225 748 250 742 250 720C250 695 182 672 182 648C184 630 222 617 256 607"/>
        </mask>
        <g mask="url(#hero-path)">
          <path class="footpath" d="M125 939.4L123.9 931.6L122.8 923.8L121.7 916L120.7 908.3L111.3 909.3L112.2 917.2L113.1 925.1L114.1 932.8L115 940.6ZM119 883.2L119.1 876.3L119.6 869.4L120.3 862.2L120.8 855.2L112.3 854.4L111.7 861.6L110.8 868.5L110.2 875.9L110 883.2ZM124.1 832.8L125.7 826.8L127.7 821L130.2 815.4L133.1 810.2L126.6 805.9L123.1 811.9L120.3 818L118 824.4L116.2 830.8ZM146.5 795.6L151 792.2L155.8 788.9L160.7 785.8L165.8 782.9L162.1 776.5L156.9 779.5L151.8 782.7L146.7 786L141.8 789.7ZM182.7 773.4L187.5 770.8L192.5 768.3L197.6 765.8L202.6 763.4L199.7 757L194.5 759.4L189.4 761.9L184.3 764.4L179.2 767.1ZM219.3 755.5L224.3 753.1L229.1 750.6L234 747.8L238.7 744.7L234.9 739.2L230.5 742L225.9 744.6L221.2 747L216.4 749.3ZM251.4 730.1L252.9 724.5L253.1 718.7L251.6 712.8L248.9 707.8L243.8 711.2L245.9 715.2L246.8 719.1L246.5 723.5L245.3 727.7ZM236.7 695.2L232.9 692.2L229.1 689.4L225.3 686.6L221.4 683.9L218.1 688.6L221.9 691.3L225.6 694.1L229.3 696.9L232.9 699.8ZM208.9 675.1L205.3 672.6L201.8 670L198.4 667.3L195.1 664.5L191.5 668.5L194.9 671.5L198.4 674.3L202 677.1L205.6 679.7ZM186.4 654.2L185 650.9L184.6 647.8L185.6 644.6L187.4 641.5L183.3 638.5L180.9 642.5L179.5 647.1L180 652.2L181.7 656.6ZM196.7 633L199.8 631L203.1 629.1L206.4 627.4L209.7 625.7L207.7 621.4L204.2 623.1L200.8 624.9L197.4 626.8L194 628.9ZM221.1 620.9L224.5 619.6L227.9 618.4L231.3 617.2L234.8 616L233.4 611.7L229.9 612.8L226.4 614L222.9 615.2L219.4 616.5ZM246.2 612.5L247.3 612.1L248.4 611.8L249.5 611.5L250.6 611.2L249.4 606.8L248.3 607.2L247.1 607.5L246 607.8L244.9 608.1Z"/>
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
        <!-- the coastline is a shape, not a line, so that it can widen from 3 at the horizon to 7 in the foreground.
             The line along its middle, in the mask, reveals it. -->
        <mask id="hero-coast" maskUnits="userSpaceOnUse" x="900" y="500" width="1096" height="280">
          <path class="draw" pathLength="1" d="M1871 543.5L1862 543L1640 541.5L944 540C955 552 960 562 975 573C1005 592 1040 597 1075 603C1100 606 1120 602 1140 605C1165 611 1175 627 1194 635C1198 627 1196 622 1208 618C1230 612 1255 613 1275 621C1295 630 1310 636 1343 634L1292 638C1315 645 1335 658 1352 667C1362 657 1370 650 1390 645C1425 638 1475 640 1510 647C1545 654 1572 668 1581 680C1570 697 1520 697 1484 701C1535 710 1590 726 1632 738C1650 730 1670 727 1700 726C1760 725 1800 733 1850 733C1900 732 1940 726 1996 732"/>
        </mask>
        <g mask="url(#hero-coast)">
          <path class="coast" fill-rule="evenodd" d="M942.6 540.4L956.8 558.1L961.5 563.4L967 568.8L974.1 574.6L981.7 579.1L989.4 583.1L997.9 586.8L1006 589.8L1014.2 592.5L1022.6 594.8L1039.6 598.8L1075 605.1L1081.1 605.8L1092.9 606.3L1124.9 606L1135 606.5L1139.5 607.1L1145.4 608.8L1150.4 610.7L1155.2 613L1164 618.4L1179.9 629.9L1183.9 632.5L1188.2 635L1192.8 637.1L1194 637.5L1195.2 637.1L1196.1 636.2L1199.5 627.4L1200.8 625L1201.6 624.1L1204.2 622.1L1208.6 620.2L1214.1 618.9L1219.8 617.8L1230.7 616.6L1242.2 616.5L1248 616.9L1258.6 618.5L1264 619.8L1269.3 621.4L1274.2 623.2L1284.1 627.5L1293.6 631.1L1298.4 632.7L1305.7 634.4L1291.4 635.6L1290.2 636.2L1289.8 636.7L1289.6 637.4L1289.6 638.6L1290.2 639.8L1290.7 640.2L1302.5 644.4L1307.4 646.4L1317.9 651.4L1327.9 656.7L1351.3 669.7L1352 669.8L1353.4 669.4L1361.3 662L1365.8 658.3L1368.6 656.4L1371.6 654.7L1378 651.6L1385.9 648.8L1390.7 647.5L1399.6 645.9L1408.6 644.8L1418.6 643.9L1428.9 643.4L1439.4 643.2L1450 643.3L1471.1 644.4L1481.4 645.3L1500.3 647.8L1509.3 649.5L1517.9 651.4L1526.1 653.6L1533.9 656L1541.3 658.6L1547.6 661.2L1553.9 664L1559.7 667L1565 670.1L1569.5 673.2L1573 675.9L1577.1 679.9L1575.5 681.6L1571 684.6L1565.4 687L1558.2 689.2L1550 690.9L1541.2 692.4L1532.5 693.5L1483.2 698L1481.8 698.8L1481 700.2L1481 701.8L1481.8 703.2L1483.2 704L1508.9 709.1L1521.9 712L1547.8 718.3L1585.4 728.4L1631.1 741.4L1632.9 741.4L1637.5 739.5L1646.9 736.3L1651.9 734.9L1662.4 732.7L1667.8 731.9L1679.2 730.6L1700 729.4L1714.6 729.3L1741.7 730.1L1766.8 731.6L1813.9 735.2L1837.7 736.3L1850 736.5L1874.3 735.6L1920.8 733.3L1944.4 732.8L1956.6 732.9L1969.2 733.4L1982.3 734.2L1996 735.5L1997.7 735L1998.5 734.5L1999.4 732.9L1999.4 731.1L1999 730.3L1998.5 729.5L1996.9 728.6L1982.3 727.3L1969.2 726.5L1956.6 726L1932.5 726.1L1909.2 726.9L1862.3 729.2L1850 729.5L1837.7 729.4L1813.9 728.3L1754.4 723.9L1728.5 722.8L1714.6 722.5L1700 722.6L1692.7 722.9L1679.2 723.8L1666.2 725.2L1655.2 727.1L1650.1 728.2L1640.3 731L1631.8 734.3L1587.2 721.8L1562.2 715.2L1536.5 708.8L1506.4 702.1L1522.7 700.7L1541.9 698.5L1551.6 696.9L1559.8 695.1L1567.1 692.8L1574 689.8L1579.6 686L1583.1 682.1L1583.8 680.8L1583.9 680L1583.5 678.5L1580.4 674.9L1577.1 671.8L1572.5 668.3L1567.8 665.2L1562.5 662.2L1556.6 659.2L1550.2 656.4L1542.7 653.4L1535.3 650.8L1527.5 648.5L1519.3 646.4L1510.7 644.5L1501.6 642.9L1491.4 641.4L1471.1 639.3L1450 638.2L1439.4 638.1L1428.9 638.3L1418.6 638.8L1408.6 639.7L1398.4 641L1389.3 642.5L1380.3 645.2L1375.7 646.9L1368.9 650.1L1363.1 653.7L1357.4 658.1L1351.5 663.6L1330.5 652.1L1320.5 646.9L1310 642L1304 639.6L1343.6 636.4L1344.7 635.7L1345.1 635.2L1345.5 634L1345.1 632.8L1344.7 632.3L1343.6 631.6L1327.9 631.9L1321.3 631.6L1310.1 630.3L1304.8 629.3L1294.8 626.5L1285.5 623L1275.6 618.7L1270.5 616.9L1265.2 615.4L1259.8 614.1L1253.6 613.1L1248 612.4L1236.5 611.9L1224.9 612.5L1218.6 613.4L1213 614.4L1207.4 615.8L1204.1 617L1200.1 619.2L1198.3 620.7L1197.2 622L1195.3 625.2L1192.8 631.7L1186.4 628.3L1182.3 625.7L1166.3 614.4L1157.4 609.2L1152.5 606.8L1146.5 604.6L1140.6 602.9L1135 602.2L1124.9 601.7L1092.9 602L1081.1 601.5L1075.3 600.9L1049.4 596.4L1032.1 592.9L1015.3 588.6L1007 586L999 583L991.4 579.7L983.5 575.8L975.9 571.4L969.5 566.3L964 561L959.2 555.7L947.4 541.5L1640 543L1862 544.5L1871 545L1871.8 544.8L1872.5 543.9L1872.3 542.7L1871.4 542L1862 541.5L1640 540L944 538.5L943.2 538.7L942.7 539.2Z"/>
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
        <div class="dv-count"><span id="count" role="status"></span><button type="button" id="clear">Clear filters</button></div>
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
