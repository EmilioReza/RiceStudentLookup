#!/usr/bin/env python3
"""Update only the majors of people already on the site from a new pull.

    python3 rice_scraper/pull_directory.py            # needs Rice's permission
    python3 rice_scraper/update_majors.py             # dry run + report
    python3 rice_scraper/update_majors.py --apply     # write majors
    python3 docs/build_data.py                        # rebuild docs/data.js

Matching, in order:
  1. NetID, for people whose NetID is known from an earlier private file.
  2. Exact name + college + start term, when unique on both sides.
Anything else that looks like the same person is listed as uncertain and left
unchanged. Nobody is added or removed, and a blank or "Undeclared/None" major
never replaces an existing one. Reports hold personal data, so they are written
to the git-ignored private folder.
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "docs"))
from build_data import MIN_INTEGRATED_MATRICULATION_YEAR, build_atomic_dict, parse_matriculation_year, segment
from scrape_rice_people import classify_records

DATA, PRIVATE = ROOT / "data", ROOT / "private"
NETID_MAP = PRIVATE / "site_netids.json"
OLD_FILE = DATA / "combined_rice_students_calculated.json"
BLANK = {"", "None", "Undeclared/None"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def key(p):
    return (p["name"], p.get("college", ""), p.get("matriculation_term") or "")


def name_term(p):
    return (p["name"], p.get("matriculation_term") or p.get("matric") or "")


def index(people, fn):
    out = defaultdict(list)
    for p in people:
        out[fn(p)].append(p)
    return out


def on_site(flagged_person):
    year = parse_matriculation_year(flagged_person.get("matriculation_term"))
    return year is not None and year >= MIN_INTEGRATED_MATRICULATION_YEAR


def check_complete(new):
    previous = Counter(p.get("college") for f in ("rice_people", "flagged_people", "removed_people")
                       for p in load(DATA / f"{f}.json"))
    current = Counter(p["college"] for p in new)
    problems = []
    if len(new) < 0.9 * sum(previous.values()):
        problems.append(f"total is {len(new)}, was {sum(previous.values())}")
    problems += [f"{c}: {current[c]}, was {n}" for c, n in previous.items() if current[c] < 0.8 * n]
    students = [p for p in new if p.get("matriculation_term") not in (None, "None")]
    blank = sum(p.get("major", "") in BLANK for p in students)
    if blank > 0.02 * len(students):
        problems.append(f"{blank} of {len(students)} students have no major")
    if len({p["netid"] for p in new}) != len(new):
        problems.append("duplicate NetIDs")
    if problems:
        raise SystemExit("Pull looks incomplete, nothing changed:\n  " + "\n  ".join(problems))
    print(f"Complete: {len(new)} records (was {sum(previous.values())}); {blank} of {len(students)} students without a major")


def match(site, new):
    by_netid = {p["netid"]: p for p in new}
    new_key, new_nt = index(new, key), index(new, name_term)
    site_key, site_nt = index(site, key), index(site, name_term)
    old_nt = index(load(OLD_FILE)["all_students"], name_term) if OLD_FILE.exists() else {}
    saved = load(NETID_MAP) if NETID_MAP.exists() else {}

    def known_netid(p):
        if "|".join(key(p)) in saved:
            return saved["|".join(key(p))]
        olds = old_nt.get(name_term(p), [])
        return olds[0]["netid"].lower() if len(olds) == 1 and len(site_nt[name_term(p)]) == 1 else None

    matched, uncertain, left = [], [], []
    for p in site:
        netid = known_netid(p)
        hits = new_key.get(key(p), [])
        if netid in by_netid:
            q = by_netid[netid]
            # Same name+college+term now belongs to someone else: don't guess.
            if hits and q not in hits:
                uncertain.append((p, [q] + hits, "NetID and name disagree"))
            else:
                matched.append((p, q, "netid"))
        elif len(site_key[key(p)]) > 1:
            uncertain.append((p, hits, "same name, college and start term as someone else"))
        elif len(hits) == 1 and netid is None:
            matched.append((p, hits[0], "name+college+term"))
        elif hits:
            uncertain.append((p, hits, "name matches but the known NetID is gone"))
        else:
            left.append((p, netid))
    taken = Counter(q["netid"] for _, q, _ in matched)
    if any(n > 1 for n in taken.values()):
        raise SystemExit("Two site people matched the same NetID; nothing changed")
    free = [q for q in new if q["netid"] not in taken and q.get("matriculation_term")]
    deleted = []
    for p, netid in left:
        first, last = p["name"].split()[0], p["name"].split()[-1]
        same = [q for q in free if name_term(q) == name_term(p)]
        why = "same name and start term, different college"
        if not same:
            same = [q for q in free if q["name"] == p["name"] and q["college"] == p.get("college")]
            why = "same name and college, different start term"
        if not same:
            same = [q for q in free if q["college"] == p.get("college")
                    and q["matriculation_term"] == p.get("matriculation_term")
                    and (q["name"].split()[-1] == last or (q["name"].split()[0] == first and q["major"] == p["major"]))]
            why = "similar name, same college and start term"
        # A known NetID that is absent from the pull means the person is gone.
        if same and netid is None:
            uncertain.append((p, same, why))
        else:
            deleted.append(p)
    return matched, uncertain, deleted, free


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pull", type=Path, help="pull file (default: newest in private/)")
    ap.add_argument("--apply", action="store_true", help="write the new majors")
    args = ap.parse_args()
    pull = args.pull or max(PRIVATE.glob("pull_*.json"))
    new = load(pull)["people"]
    check_complete(new)

    main_rows, flagged = load(DATA / "rice_people.json"), load(DATA / "flagged_people.json")
    site = main_rows + [p for p in flagged if on_site(p)]
    matched, uncertain, deleted, free = match(site, new)

    atoms = build_atomic_dict()
    bad = {q["major"] for _, q, _ in matched
           if q.get("major", "") not in BLANK and segment(q["major"], atoms) != q["major_list"]}
    bad |= {m for _, q, _ in matched for m in q.get("major_list", []) if m not in atoms and m not in BLANK}
    if bad:
        raise SystemExit("Majors docs/build_data.py can't split or doesn't know; add them there first:\n  " + "\n  ".join(sorted(bad)))

    changes, kept_blank = [], []
    for p, q, how in matched:
        if q.get("major", "") in BLANK:
            kept_blank.append(p)
        elif q["major"] != p["major"]:
            changes.append({"name": p["name"], "college": p["college"], "netid": q["netid"], "matched_by": how,
                            "old": p["major"], "new": q["major"]})
            if args.apply:
                p["major"] = q["major"]

    maybe = {q["netid"] for _, qs, _ in uncertain for q in qs}
    pool = [dict(q) for q in free if q["netid"] not in maybe]
    eligible, review, other = classify_records(pool)
    added = eligible + [p for p in review if on_site(p)]
    brief = lambda p: {k: p.get(k) for k in ("name", "college", "matriculation_term", "affiliation", "major")}
    report = {
        "pull": pull.name, "site_people": len(site), "matched_by": Counter(h for *_, h in matched),
        "changes": changes, "kept_because_new_major_blank": [brief(p) for p in kept_blank],
        "uncertain": [{"site": brief(p), "why": w, "candidates": [dict(brief(q), netid=q["netid"]) for q in qs]}
                      for p, qs, w in uncertain],
        "added": [dict(brief(p), netid=p["netid"]) for p in added],
        "deleted": [brief(p) for p in deleted],
        "name_changed": [{"site": p["name"], "directory": q["name"], "netid": q["netid"]}
                         for p, q, _ in matched if p["name"] != q["name"]],
        "college_changed": [{"name": p["name"], "site": p["college"], "directory": q["college"]}
                            for p, q, _ in matched if p["college"] != q["college"]],
        "new_records_not_site_material": len(pool) - len(added),
    }
    # A dry run and the apply that follows it get separate files, so rerunning
    # after an apply never overwrites the record of what was changed.
    out = PRIVATE / f"report_{pull.stem[5:]}_{'applied' if args.apply else 'dry_run'}.json"
    if args.apply and out.exists():
        raise SystemExit(f"{out} exists: this pull was already applied")
    dump(out, report)
    for k, v in report.items():
        print(f"{k}: {len(v) if isinstance(v, list) else v}")

    if args.apply:
        dump(DATA / "rice_people.json", main_rows)
        dump(DATA / "flagged_people.json", flagged)
        dump(DATA / "review_people.json", flagged)
        path = DATA / "rice_people.csv"
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            fields, rows = reader.fieldnames, list(reader)
        assert [r["name"] for r in rows] == [p["name"] for p in main_rows], "CSV and JSON are out of step"
        for r, p in zip(rows, main_rows):
            r["major"] = p["major"]
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        saved = load(NETID_MAP) if NETID_MAP.exists() else {}
        saved.update({"|".join(key(p)): q["netid"] for p, q, _ in matched})
        dump(NETID_MAP, saved)
    print(("APPLIED. " if args.apply else "Dry run, no site data changed. ") + f"Report: {out}")


if __name__ == "__main__":
    main()
