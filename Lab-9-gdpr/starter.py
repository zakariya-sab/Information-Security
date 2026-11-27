from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
import tldextract
from datetime import datetime, timezone
import json
from pathlib import Path
extract = tldextract.TLDExtract(
    suffix_list_urls=(),
    include_psl_private_domains=True,
)


def get_domain(url):
    host = urlsplit(url).hostname or ""
    return extract(host).top_domain_under_public_suffix or host
requests = []


def capture_request(request):
    if request.url.startswith(("http://", "https://")):
        requests.append({
            "url": request.url,
            "method": request.method,
        })
        print(request.method, request.url)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()

    # Register the listener before loading the website.
    page.on("request", capture_request)

    page.goto("https://example.com")
    page.wait_for_timeout(5000)

    print("\nTitle:", page.title())
    print("Total HTTP requests:", len(requests))
    cookies = page.context.cookies()
    cookie_records = []

    for cookie in cookies:
        if cookie["expires"] == -1:
            expiry = "Session cookie"
        else:
            expiry = datetime.fromtimestamp(
                cookie["expires"], timezone.utc
            ).isoformat()

        record = {
            "name": cookie["name"],
            "domain": cookie["domain"],
            "expiry": expiry,
        }
        cookie_records.append(record)
        print(record)

    print("Total cookies:", len(cookie_records))    
    site_domain = get_domain(page.url)
    first_party = 0
    third_party = 0

    for request in requests:
        if get_domain(request["url"]) == site_domain:
            request["party"] = "first-party"
            first_party += 1
        else:
            request["party"] = "third-party"
            third_party += 1

    print("First-party requests:", first_party)
    print("Third-party requests:", third_party)
    output_dir = Path(__file__).resolve().parent / "evidence"
    output_dir.mkdir(exist_ok=True)

    evidence = {
        "website": page.url,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_requests": len(requests),
        "first_party_requests": first_party,
        "third_party_requests": third_party,
        "total_cookies": len(cookie_records),
        "requests": requests,
        "cookies": cookie_records,
    }

    output_file = output_dir / "mission1.json"
    output_file.write_text(
        json.dumps(evidence, indent=4),
        encoding="utf-8",
    )

    print("Evidence saved to:", output_file)
    browser.close()