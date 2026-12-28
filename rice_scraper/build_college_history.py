#!/usr/bin/env python3
"""Find people whose residential college changed between directory snapshots.

    python3 rice_scraper/build_college_history.py
    python3 docs/build_data.py

Snapshots, oldest first: last year's file, the site's own scrape, then every
private pull. People are followed by NetID, but the output (data/college_history.json)
holds none: it is keyed by the site's name|college|start term. The site's own
records are not modified; docs/build_data.py shows the latest college.
"""
import json
from datetime import datetime

from update_majors import DATA, NETID_MAP, OLD_FILE, PRIVATE, dump, index, key, load, name_term, on_site

OLD_LABEL = "2025–26"


def term(iso):
    """Only the term: the exact transfer date isn't known."""
    d = datetime.fromisoformat(iso)
    return f"{'Spring' if d.month < 6 else 'Summer' if d.month < 8 else 'Fall'} {d.year}"


def full_name(college):
    return college if college.endswith(" College") else college + " College"


def main():
    site = load(DATA / "rice_people.json") + [p for p in load(DATA / "flagged_people.json") if on_site(p)]
    old = load(OLD_FILE)["all_students"]
    old_by_netid = {p["netid"].lower(): p for p in old}
    old_nt, site_nt = index(old, name_term), index(site, name_term)
    site_key = index(site, key)
    saved = load(NETID_MAP)
    pulls = []
    for path in sorted(PRIVATE.glob("pull_*.json")):
        d = load(path)
        pulls.append((term(d["pulled_at_utc"]), {p["netid"]: p for p in d["people"]}))
    site_label = term(load(DATA / "scrape_metadata.json")["scraped_at_utc"])

    out, check = {}, []
    for p in site:
        if len(site_key[key(p)]) > 1:
            continue  # can't tell these people apart
        netid = saved.get("|".join(key(p)))
        olds = old_nt.get(name_term(p), [])
        if netid is None and len(olds) == 1 and len(site_nt[name_term(p)]) == 1:
            netid = olds[0]["netid"].lower()
        if netid is None:
            continue
        seen = []
        before = old_by_netid.get(netid)
        if before:
            seen.append((OLD_LABEL, full_name(before["college"])))
            if before["name"] != p["name"] or before["matric"] != p["matriculation_term"]:
                check.append((before["name"], before["matric"], p["name"], p["matriculation_term"]))
        seen.append((site_label, p["college"]))
        seen += [(label, people[netid]["college"]) for label, people in pulls if netid in people]
        steps = [s for i, s in enumerate(seen) if i == 0 or s[1] != seen[i - 1][1]]
        if len(steps) > 1:
            out["|".join(key(p))] = [{"college": c, "seen": label} for label, c in steps]
    dump(DATA / "college_history.json", dict(sorted(out.items())))
    print(f"{len(out)} people changed college; {sum(len(v) > 2 for v in out.values())} more than once")
    print("Same NetID, different name or start term (worth a look):")
    for c in check:
        print("  ", *c, sep=" | ")


if __name__ == "__main__":
    main()
