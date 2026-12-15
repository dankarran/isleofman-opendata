# gh-pages

This branch is the GitHub Pages site for [isleofman-opendata](https://github.com/dankarran/isleofman-opendata).

* `index.html` – project overview
* `reports/` – copy of the `reports/` directory from `main` (regenerate with `python update.py --reports`)

To refresh the reports, copy `reports/` from `main` over this one. Links to
`../../data/...` are rewritten to point at the `data` directory on GitHub, since
the data isn't published on this branch.
