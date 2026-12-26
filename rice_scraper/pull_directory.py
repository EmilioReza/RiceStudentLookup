#!/usr/bin/env python3
"""Pull the Rice directory's college pages into one separate file.

The directory's robots.txt disallows /people/ for automated clients, so only
run this with Rice's permission.

The output includes NetIDs and emails, so it goes in the git-ignored
rice_scraper/private/ folder. Nothing on the site is touched; use
update_majors.py for that. Any error stops the pull without retrying.
"""
import argparse
import base64
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from scrape_rice_people import BASE_URL, COLLEGES, PeopleParser

PRIVATE_DIR = Path(__file__).resolve().parent / "private"


class DirectoryParser(PeopleParser):
    """PeopleParser plus the NetID and the list of separate major links."""

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        attrs = dict(attrs)
        if self.current is None or tag != "a":
            return
        if self.in_name and attrs.get("id"):
            self.current["netid"] = base64.b64decode(attrs["id"]).decode("ascii").lower()
        elif self.current_field == "major":
            self.current.setdefault("major_list", []).append("")
            self.in_major_link = True

    def handle_endtag(self, tag):
        if tag == "a":
            self.in_major_link = False
        super().handle_endtag(tag)

    def handle_data(self, data):
        super().handle_data(data)
        if self.current is not None and getattr(self, "in_major_link", False):
            self.current["major_list"][-1] = " ".join((self.current["major_list"][-1] + data).split())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--delay", type=float, default=15, help="seconds between pages (default 15)")
    args = ap.parse_args()
    people, counts = [], {}
    started = datetime.now(timezone.utc)
    for i, (college, slug) in enumerate(COLLEGES):
        if i:
            time.sleep(args.delay)
        url = f"{BASE_URL}/people/college/{slug}/"
        with urlopen(Request(url, headers={"User-Agent": "directory-export/1.0"}), timeout=60) as r:
            if r.geturl() != url:
                raise SystemExit(f"{college}: redirected to {r.geturl()}; stopping")
            html = r.read().decode("utf-8", errors="replace")
        parser = DirectoryParser()
        parser.feed(html)
        stated = html.split(" results found")[0].split()[-1].replace(",", "")
        if not stated.isdigit() or int(stated) != len(parser.records):
            raise SystemExit(f"{college}: page says {stated} results but {len(parser.records)} were parsed; stopping")
        for p in parser.records:
            p.pop("phone", None)
            p.pop("address", None)
            p.setdefault("college", college)
        counts[college] = len(parser.records)
        people += parser.records
        print(f"{college}: {len(parser.records)}", flush=True)
    PRIVATE_DIR.mkdir(exist_ok=True)
    out = PRIVATE_DIR / f"pull_{started:%Y-%m-%dT%H%M%SZ}.json"
    out.write_text(json.dumps({"pulled_at_utc": started.isoformat(), "counts": counts, "people": people},
                              indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(people)} people -> {out}")


if __name__ == "__main__":
    main()
