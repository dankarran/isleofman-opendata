"""
Add a version to local script and stylesheet links in the published site's
HTML, e.g. map.js -> map.js?v=3f2a91c0d4, using a hash of the file's contents.
Browsers then fetch a changed file straight away instead of using a cached copy.

Usage: python3 cache_bust.py <site directory>
"""

import hashlib
import os
import re
import sys

# src="..." or href="..." pointing at a relative .js or .css file, with any version already added
LINK = re.compile(r'\b(src|href)="(?![a-z]+:|/|#)([^"?#]+\.(?:js|css))(?:\?v=[0-9a-f]+)?"')


def file_hash(path, cache={}):
    if path not in cache:
        with open(path, "rb") as fp:
            cache[path] = hashlib.sha256(fp.read()).hexdigest()[:10]
    return cache[path]


def bust(html_path):
    folder = os.path.dirname(html_path)
    with open(html_path, encoding="utf-8") as fp:
        page = fp.read()

    def versioned(match):
        attr, url = match.group(1), match.group(2)
        target = os.path.normpath(os.path.join(folder, url))
        if not os.path.isfile(target):
            return match.group(0)
        return f'{attr}="{url}?v={file_hash(target)}"'

    updated = LINK.sub(versioned, page)
    if updated != page:
        with open(html_path, "w", encoding="utf-8") as fp:
            fp.write(updated)
        return True
    return False


def main(site_dir):
    changed = 0
    for root, _, files in os.walk(site_dir):
        if ".git" in root.split(os.sep):
            continue
        for name in files:
            if name.endswith(".html") and bust(os.path.join(root, name)):
                changed += 1
    print(f"Versioned asset links in {changed} pages")


if __name__ == "__main__":
    main(sys.argv[1])
