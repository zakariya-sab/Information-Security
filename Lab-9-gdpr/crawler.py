"""GRC lab: reproducible, fresh-profile browser evidence collection."""
import argparse
import csv
import json
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import tldextract
from playwright.sync_api import Error, sync_playwright

# Use the package's pinned PSL snapshot, including private suffixes (e.g. github.io).
extract = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)


def domain(host):
    host = (host or "").lstrip(".").lower()
    return extract(host).top_domain_under_public_suffix or host


def utc(timestamp=None):
    return datetime.fromtimestamp(timestamp or time.time(), timezone.utc).isoformat()


def body_keys(request):
    body = request.post_data
    if not body:
        return []
    content_type = request.headers.get("content-type", "")
    if "application/x-www-form-urlencoded" in content_type:
        return [key for key, _ in parse_qsl(body, keep_blank_values=True)]
    if "json" in content_type:
        try:
            value = json.loads(body)
        except ValueError:
            return []
        def walk(obj):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    yield key
                    yield from walk(value)
            elif isinstance(obj, list):
                for item in obj:
                    yield from walk(item)
        return list(walk(value))
    return []


def write_csv(path, rows):
    if rows:
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def audit(url, output, seconds=10, headed=False, group="demo"):
    output.mkdir(parents=True, exist_ok=True)
    requests, lookup, errors = [], {}, []
    started = utc()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        context = browser.new_context(viewport={"width": 1365, "height": 768},
                                      locale="en-US", timezone_id="Africa/Casablanca",
                                      service_workers="block")
        page = context.new_page()

        def on_request(request):
            parsed = urlsplit(request.url)
            if parsed.scheme not in ("http", "https"):
                return
            try:
                post_keys = body_keys(request)
            except Error:
                post_keys = []
            row = {"id": len(requests) + 1, "time_utc": utc(),
                   "url": request.url, "method": request.method,
                   "host": parsed.hostname, "resource_type": request.resource_type,
                   "query_keys": [k for k, _ in parse_qsl(parsed.query, keep_blank_values=True)],
                   "post_keys": post_keys, "status": None, "failure": None}
            requests.append(row)
            lookup[request] = row

        def on_response(response):
            if response.request in lookup:
                lookup[response.request]["status"] = response.status

        def on_failure(request):
            if request in lookup:
                lookup[request]["failure"] = request.failure

        context.on("request", on_request)
        context.on("response", on_response)
        context.on("requestfailed", on_failure)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Error as exc:
            errors.append(str(exc))
        page.wait_for_timeout(seconds * 1000)
        context.remove_listener("request", on_request)
        context.remove_listener("response", on_response)
        context.remove_listener("requestfailed", on_failure)
        final_url = page.url
        site_domain = domain(urlsplit(final_url if final_url.startswith("http") else url).hostname)
        observed = time.time()
        cookies = context.cookies()
        title = page.title()
        (output / "page_text.txt").write_text(page.locator("body").inner_text(timeout=5000), encoding="utf-8")
        try:
            page.screenshot(path=str(output / "page.png"), full_page=True, timeout=10000)
        except Error as exc:
            errors.append(str(exc))
        browser_version = browser.version
        context.close()
        browser.close()

    for row in requests:
        row["party"] = "first" if domain(row["host"]) == site_domain else "third"
    cookie_rows = []
    for cookie in cookies:
        persistent = cookie["expires"] > 0
        cookie_rows.append({"name": cookie["name"], "domain": cookie["domain"],
                            "path": cookie["path"],
                            "party": "first" if domain(cookie["domain"]) == site_domain else "third",
                            "type": "persistent" if persistent else "session",
                            "expires_utc": utc(cookie["expires"]) if persistent else "",
                            "remaining_days": max(0, (cookie["expires"] - observed) / 86400) if persistent else None,
                            "value_length": len(cookie["value"]),
                            "secure": cookie["secure"], "http_only": cookie["httpOnly"],
                            "same_site": cookie["sameSite"]})
    third = [r for r in requests if r["party"] == "third"]
    lifetimes = [c["remaining_days"] for c in cookie_rows if c["type"] == "persistent"]
    summary = {"url": url, "final_url": final_url, "title": title, "group": group,
               "measurement_utc": started, "total_requests": len(requests),
               "first_party_requests": len(requests) - len(third), "third_party_requests": len(third),
               "distinct_third_party_domains": len({domain(r["host"]) for r in third}),
               "distinct_third_party_hosts": len({r["host"] for r in third}),
               "requests_with_response": sum(r["status"] is not None for r in requests),
               "failed_requests": sum(r["failure"] is not None for r in requests),
               "tracker_matches": None,
               "total_cookies": len(cookies),
               "first_party_cookies": sum(c["party"] == "first" for c in cookie_rows),
               "third_party_cookies": sum(c["party"] == "third" for c in cookie_rows),
               "session_cookies": len(cookies) - len(lifetimes), "persistent_cookies": len(lifetimes),
               "median_remaining_days": statistics.median(lifetimes) if lifetimes else None,
               "max_remaining_days": max(lifetimes) if lifetimes else None}
    metadata = {"browser": "chromium", "browser_version": browser_version,
                "playwright_version": version("playwright"), "tldextract_version": version("tldextract"),
                "psl": "tldextract bundled snapshot, private suffixes included",
                "headless": not headed, "locale": "en-US", "timezone": "Africa/Casablanca",
                "viewport": [1365, 768], "wait_after_domcontentloaded_seconds": seconds,
                "fresh_context": True, "service_workers": "blocked",
                "consent_action": "none", "login": False, "errors": errors,
                "limitations": ["Requests are observed attempts, not proof of transmission.",
                                "Cookie lifetimes are remaining lifetimes at collection.",
                                "Stored cookies do not capture all attempted writes.",
                                "Tracker matching is not configured by this base collector; see Mission 2 enrichment.",
                                "Cookie values and raw POST bodies are omitted; URLs may contain identifiers."]}
    for name, data in [("requests", requests), ("cookies", cookie_rows), ("metadata", metadata), ("summary", summary)]:
        (output / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    write_csv(output / "summary.csv", [summary])
    write_csv(output / "cookies.csv", cookie_rows)
    keys = Counter(key for r in requests for key in r["query_keys"] + r["post_keys"])
    write_csv(output / "parameters.csv", [{"parameter": key, "count": count} for key, count in keys.most_common()])
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "evidence" / "demo")
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--group", default="demo")
    args = parser.parse_args()
    if urlsplit(args.url).scheme not in ("http", "https"):
        parser.error("URL must start with http:// or https://")
    if args.seconds < 0:
        parser.error("--seconds must be nonnegative")
    audit(args.url, args.output, args.seconds, args.headed, args.group)
