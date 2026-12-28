# Rice Student Lookup

A lookup tool for Rice University's public student directory. Search by
name (with typo-tolerant "did you mean" suggestions), or browse/filter by
college, class year, school/division, and major — including double majors
and students who haven't declared a specific major yet.

Emails and NetIDs are not shown or published. Matriculation year is: it is
in `docs/data.js`, and the site shows it when you click the asterisk next to
a grade. An asterisk next to a college means the person changed colleges;
clicking it shows the history. That comes from comparing saved copies of the
directory (one from 2025–26, two from Fall 2026), so earlier moves and exact
transfer dates aren't known.

Majors were checked against Rice's
[2026-27 degree chart](https://ga.rice.edu/undergraduate-students/academic-opportunities/degree-chart/).
Six programs in the directory's major field aren't current undergraduate
majors, so the site hides them (`HIDDEN_PROGRAMS` in `docs/build_data.py`).
Majors the build can't place are listed in
[docs/needs_review.csv](docs/needs_review.csv).

## Live site

Served from `docs/` via GitHub Pages — see the repo's **About** section
for the link (enabled after the first Pages deploy).

## Structure

- `rice_scraper/` — scrapes Rice's public directory pages into
  `rice_scraper/data/rice_people.csv` (source of truth). Email addresses
  are stripped from everything in this repo.
- `docs/build_data.py` — parses the CSV, splits combined major fields
  (e.g. "Computer Science Linguistics") into individual majors, and maps
  each to its official Rice school/division, producing `docs/data.js`.
- `docs/index.html` — the lookup UI itself: a static page with the
  dataset embedded, so it needs no backend or build step.

## Regenerating the data

```
python3 docs/build_data.py
```

## Updating majors only

```
python3 rice_scraper/pull_directory.py          # slow pull; only with Rice's permission
python3 rice_scraper/update_majors.py           # dry run and report
python3 rice_scraper/update_majors.py --apply   # change majors, nothing else
python3 rice_scraper/build_college_history.py   # refresh college changes
python3 docs/build_data.py
```

The directory's `robots.txt` disallows `/people/` for automated clients.
Pulls, reports and backups contain personal data and stay in the
git-ignored `rice_scraper/private/`.
