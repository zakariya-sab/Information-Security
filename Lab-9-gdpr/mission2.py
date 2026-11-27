"""Run Mission 2 with frozen source lists and one fresh visit per site."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from crawler import audit, domain, write_csv

ROOT = Path(__file__).resolve().parent / "mission2"
SITES = [
    ("LinkedIn", "https://www.linkedin.com/", "daily_use", "linkedin.com"),
    ("YouTube", "https://www.youtube.com/", "daily_use", "youtube.com"),
    ("Canvas UM6P", "https://um6p.instructure.com/", "daily_use", "instructure.com"),
    ("TryHackMe", "https://tryhackme.com/", "daily_use", "tryhackme.com"),
    ("Outlook School", "https://outlook.office.com/", "daily_use", "office.com"),
    ("CSS-Tricks", "https://css-tricks.com/", "tranco_comparison", "css-tricks.com"),
    ("roadmap.sh", "https://roadmap.sh/", "tranco_comparison", "roadmap.sh"),
    ("Exercism", "https://exercism.org/", "tranco_comparison", "exercism.org"),
    ("JavaScript.info", "https://javascript.info/", "tranco_comparison", "javascript.info"),
    ("Standard Ebooks", "https://standardebooks.org/", "tranco_comparison", "standardebooks.org"),
]
CATEGORIES = ["Advertising", "Analytics", "Social", "FingerprintingInvasive", "FingerprintingGeneral"]


def tracker_index():
    data = json.loads((ROOT / "sources/disconnect.json").read_text())
    index = {}
    for category in CATEGORIES:
        for service in data["categories"][category]:
            for owner, mappings in service.items():
                for domains in mappings.values():
                    if isinstance(domains, list):
                        for host in domains:
                            index.setdefault(host.lower(), []).append({"category": category, "owner": owner})
    return index


def matches(host, index):
    parts = (host or "").lower().split(".")
    result = []
    for start in range(len(parts)):
        suffix = ".".join(parts[start:])
        if suffix in index:
            result.append({"listed_domain": suffix, "classifications": index[suffix]})
    return result


def enrich(site, output, ranks, index):
    name, url, group, rank_domain = site
    summary = json.loads((output / "summary.json").read_text())
    requests = json.loads((output / "requests.json").read_text())
    for request in requests:
        request["tracker_list_matches"] = matches(request["host"], index)
    third = [r for r in requests if r["party"] == "third"]
    summary.update({"name": name, "tranco_rank": ranks.get(rank_domain),
                    "tranco_rank_domain": rank_domain, "tranco_list_id": "947P2",
                    "tranco_list_date": "2026-11-25",
                    "tracker_matches": sum(bool(r["tracker_list_matches"]) for r in requests),
                    "third_party_tracker_matches": sum(bool(r["tracker_list_matches"]) for r in third),
                    "distinct_third_party_domains_with_response": len({domain(r["host"]) for r in third if r["status"] is not None}),
                    "main_document_status": next((r["status"] for r in reversed(requests) if r["resource_type"] == "document" and r["url"] == summary["final_url"]), None)})
    metadata = json.loads((output / "metadata.json").read_text())
    metadata.update({"tracker_source": "../../sources/disconnect.json", "tracker_categories": CATEGORIES,
                     "tracker_rule": "Request host equals listed domain or a dot-delimited subdomain; count each request once. All parties included. No entity exceptions or URL-path rules.",
                     "party_rule": "Registrable domain relative to final top-level URL, including private PSL suffixes. All navigation requests retained, including redirects.",
                     "collection_network_location": "Not independently verified; timezone setting does not establish visitor location.",
                     "cookie_lifetime_definition": "Remaining expiry minus collection time in days, not original Max-Age."})
    for filename, data in [("summary.json", summary), ("requests.json", requests), ("metadata.json", metadata)]:
        (output / filename).write_text(json.dumps(data, indent=2), encoding="utf-8")
    write_csv(output / "summary.csv", [summary])
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="Visit sites missing evidence; existing evidence is retained")
    args = parser.parse_args()
    ranks = {d: int(r) for r, d in (line.split(",") for line in (ROOT / "sources/tranco.csv").read_text().splitlines())}
    index = tracker_index()
    rows = []
    manifest = []
    for site in SITES:
        name, url, group, rank_domain = site
        assert group != "tranco_comparison" or 10001 <= ranks[rank_domain] <= 100000
        output = ROOT / "evidence" / urlsplit(url).hostname
        manifest.append({"name": name, "url": url, "group": group, "tranco_rank": ranks.get(rank_domain), "rank_domain": rank_domain})
        if args.collect and not (output / "summary.json").exists():
            print(f"Collecting {name}", flush=True)
            audit(url, output, seconds=15, group=group)
        if (output / "summary.json").exists():
            rows.append(enrich(site, output, ranks, index))
    (ROOT / "sites.json").write_text(json.dumps(manifest, indent=2))
    (ROOT / "results.json").write_text(json.dumps(rows, indent=2))
    write_csv(ROOT / "results.csv", rows)
    print(f"Exported {len(rows)}/10 site measurements.")


if __name__ == "__main__":
    main()
