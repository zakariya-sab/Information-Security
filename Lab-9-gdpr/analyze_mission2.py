"""Validate Mission 2 evidence and produce descriptive statistics and figures."""
import json
import statistics
from pathlib import Path
from urllib.parse import urlsplit

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from crawler import write_csv

ROOT = Path(__file__).resolve().parent / "mission2"
OUTPUT = ROOT / "outputs"
OUTPUT.mkdir(exist_ok=True)
rows = json.loads((ROOT / "results.json").read_text())
assert len(rows) == 10, "Collect all ten sites first"
groups = ["daily_use", "tranco_comparison"]
metrics = ["total_requests", "third_party_requests", "distinct_third_party_domains",
           "distinct_third_party_domains_with_response", "tracker_matches", "total_cookies"]

for row in rows:
    evidence = ROOT / "evidence" / urlsplit(row["url"]).hostname
    requests = json.loads((evidence / "requests.json").read_text())
    cookies = json.loads((evidence / "cookies.json").read_text())
    assert row["total_requests"] == len(requests) == row["first_party_requests"] + row["third_party_requests"]
    assert row["total_cookies"] == len(cookies) == row["first_party_cookies"] + row["third_party_cookies"]
    assert row["total_cookies"] == row["session_cookies"] + row["persistent_cookies"]
    assert row["tracker_matches"] == sum(bool(r["tracker_list_matches"]) for r in requests)
    text = (evidence / "page_text.txt").read_text()
    if any(s in (row["title"] + text).lower() for s in ["just a moment", "performing security verification", "verify you are human", "checking your browser"]):
        row["page_observed"] = "Security challenge"
    elif row["name"] in ["Canvas UM6P", "Outlook School"]:
        row["page_observed"] = "Login page"
    elif row["main_document_status"] and row["main_document_status"] >= 400:
        row["page_observed"] = f"HTTP {row['main_document_status']}"
    else:
        row["page_observed"] = "Public page"

stats = []
for group in groups:
    subset = [r for r in rows if r["group"] == group]
    assert len(subset) == 5
    for metric in metrics:
        values = [r[metric] for r in subset]
        stats.append({"group": group, "metric": metric, "n": len(values),
                      "mean": statistics.mean(values), "median": statistics.median(values),
                      "minimum": min(values), "maximum": max(values)})

def median(group, metric):
    return next(s["median"] for s in stats if s["group"] == group and s["metric"] == metric)

write_csv(OUTPUT / "results.csv", rows)
write_csv(OUTPUT / "group_statistics.csv", stats)
(OUTPUT / "results.json").write_text(json.dumps(rows, indent=2))
(OUTPUT / "group_statistics.json").write_text(json.dumps(stats, indent=2))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                     "axes.spines.top": False, "axes.spines.right": False})
colors = ["#245687", "#D48332"]
fig, ax = plt.subplots(figsize=(10, 5.8))
x = np.arange(3)
for offset, group, color, label in zip([-.19, .19], groups, colors, ["Daily use (n=5)", "Tranco comparison (n=5)"]):
    values = [median(group, m) for m in ["total_requests", "third_party_requests", "tracker_matches"]]
    bars = ax.bar(x + offset, values, .36, color=color, label=label)
    ax.bar_label(bars, padding=4, fmt="%g")
ax.set_xticks(x, ["Total HTTP requests", "Third-party requests", "Tracker-list matches"])
ax.set_ylabel("Median observed request attempts per visit")
ax.set_title("Network activity by website group", loc="left", weight="bold", pad=18)
ax.legend(frameon=False)
ax.set_ylim(0, max(s["median"] for s in stats if s["metric"] in ["total_requests", "third_party_requests", "tracker_matches"]) * 1.3 + 1)
ax.set_axisbelow(True)
ax.grid(axis="y", alpha=.18)
fig.text(.02, .025, "One fresh visit per site; 15 s after DOM load. Includes challenge/login pages.\nDomain-list matches are clues, not confirmed tracking or legal violations.", fontsize=9, color="#444444")
fig.tight_layout(rect=[0, .09, 1, 1])
fig.savefig(OUTPUT / "group_comparison.png", dpi=180)
plt.close(fig)

fig, ax = plt.subplots(figsize=(11, 7.5))
y = np.arange(len(rows))
first = [r["first_party_requests"] for r in rows]
third = [r["third_party_requests"] for r in rows]
ax.barh(y, first, color=colors[0], label="First-party")
ax.barh(y, third, left=first, color=colors[1], label="Third-party")
for i, r in enumerate(rows):
    ax.text(r["total_requests"] + 2, i, str(r["total_requests"]), va="center", fontsize=10)
ax.set_yticks(y, [r["name"] + (" *" if r["page_observed"] != "Public page" else "") for r in rows])
ax.invert_yaxis()
ax.axhline(4.5, color="#777777", linewidth=.8, linestyle="--")
ax.set_xlim(0, max(r["total_requests"] for r in rows) * 1.12 + 1)
ax.set_xlabel("Observed HTTP request attempts")
ax.set_title("First-party and third-party requests by website", loc="left", weight="bold", pad=18)
ax.legend(frameon=False, loc="lower right")
ax.set_axisbelow(True)
ax.grid(axis="x", alpha=.18)
fig.text(.02, .02, "Top five: daily use. Bottom five: Tranco comparison. * Challenge/login/error page.\nParty is determined by registrable domain relative to the final top-level page.", fontsize=9, color="#444444")
fig.tight_layout(rect=[0, .08, 1, 1])
fig.savefig(OUTPUT / "requests_by_site.png", dpi=180)
plt.close(fig)

# Spearman coefficient: Pearson correlation of average ranks handles tied cookie counts.
def ranks(values):
    ordered = sorted(values)
    return [statistics.mean(i + 1 for i, v in enumerate(ordered) if v == x) for x in values]

rho = statistics.correlation(ranks([r["tranco_rank"] for r in rows]), ranks([r["total_cookies"] for r in rows]))
most = max(rows, key=lambda r: r["total_requests"])
findings = [
    f"Median distinct third-party domains attempted: daily-use {median('daily_use', 'distinct_third_party_domains'):g}, comparison {median('tranco_comparison', 'distinct_third_party_domains'):g}. Response-confirmed medians are {median('daily_use', 'distinct_third_party_domains_with_response'):g} and {median('tranco_comparison', 'distinct_third_party_domains_with_response'):g}, respectively.",
    f"Median stored cookies: daily-use {median('daily_use', 'total_cookies'):g}, comparison {median('tranco_comparison', 'total_cookies'):g}. Across ten visits, the descriptive Spearman correlation between numeric Tranco rank and cookie count is {rho:.3f}. Higher numeric rank means lower popularity. This small convenience sample cannot establish a general relationship.",
    f"{most['name']} had the largest observed request count ({most['total_requests']}), including {most['third_party_requests']} third-party requests and {most['tracker_matches']} tracker-list matches. Group median tracker-list matches were {median('daily_use', 'tracker_matches'):g} and {median('tranco_comparison', 'tracker_matches'):g}."
]
(OUTPUT / "findings.json").write_text(json.dumps(findings, indent=2))
browser = json.loads((ROOT / "evidence/www.youtube.com/metadata.json").read_text())
quality = "\n".join(f"- {r['name']}: {r['page_observed']}; title: {r['title']}; failed requests: {r['failed_requests']}." for r in rows)
report = f"""MISSION 2 - QUANTITATIVE WEBSITE AUDIT
Measurement date: {rows[0]['measurement_utc'][:10]}

SAMPLE AND METHOD
Five user-selected daily-use sites: LinkedIn, YouTube, Canvas UM6P, TryHackMe and school Outlook.
Five convenience-selected public comparison sites: CSS-Tricks, roadmap.sh, Exercism, JavaScript.info and Standard Ebooks. Real Python and Budget Bytes were initially attempted but returned security challenges; A List Apart returned HTTP 429. These sites were replaced before final group analysis and their raw evidence is retained. This availability-based selection can bias the sample. Four comparison sites concern programming or web development.
All comparison sites rank 10,001-100,000 in Tranco list 947P2, generated 25 November 2026. This is not random or representative sampling. TryHackMe is itself inside that rank band, so group membership is not a strict high/low popularity split. The Canvas and Outlook ranks refer to instructure.com and office.com, not the institution or mailbox subdomain.

Chromium {browser['browser_version']}, Playwright {browser['playwright_version']}, headless; 1365 x 768 viewport; en-US locale; Africa/Casablanca timezone. Each site used a fresh context with no login, no consent-button interaction, no scrolling, and service workers blocked. Native browser cookie defaults were retained. Network location was not independently verified; timezone is not geolocation. Navigation waited for DOMContentLoaded (30 s timeout), then observed 15 additional seconds. The total navigation duration can differ. One visit per site; no estimate of repeat-run uncertainty.

METRIC DEFINITIONS
Counts describe observed HTTP(S) request attempts, including failed requests. Requests with responses and distinct third-party domains with responses provide a separate conservative contact measure. A response is not proof that every attempted request succeeded. Non-HTTP traffic and browser-internal activity are excluded.
First/third party is based on registrable domains with the bundled Public Suffix List and private suffixes enabled, relative to the final top-level page. Redirects remain included, so an initial navigation can become third-party relative to a login provider. A different domain can still belong to the same organization.
Tracker-list matches use the archived Disconnect Advertising, Analytics, Social, FingerprintingInvasive and FingerprintingGeneral categories. Exact hosts and dot-delimited subdomains match; each request is counted once, even if listed in multiple categories. All first- and third-party requests are eligible. This is domain matching, not Disconnect's full blocking behavior; entity exceptions, URL-level rules and CNAME detection are not implemented. Matches do not prove a request tracks an individual. Other Disconnect categories are excluded.
Cookie counts cover stored cookies at the end of observation, not attempted writes. Session cookies have no fixed expiry. Persistent lifetime values are remaining days from collection until expiry, not the original cookie Max-Age. Empty lifetime fields mean no persistent cookies. All cookies in the fresh context, including login/redirect cookies, are included.

THREE DATA-SUPPORTED OBSERVATIONS
""" + "\n".join(f"{i+1}. {finding}" for i, finding in enumerate(findings)) + f"""

INTERPRETATION AND REPORT QUESTIONS
The first observation compares the groups' third-party domain activity, using both attempts and response-confirmed contacts. The second compares cookie counts and provides a descriptive rank association. These measurements describe the pages reached under this protocol. Security challenges, login redirects, content type, browser behavior and consent state limit comparisons and prevent attributing differences to popularity alone.

Can these measurements alone establish GDPR non-compliance? No. Request/cookie counts do not establish processing purpose, whether a person is identifiable, a valid legal basis, transparency or territorial applicability. Consent is one possible GDPR legal basis. For device access, applicable ePrivacy/national rules and any strictly necessary exemption also need assessment. An auditor would need cookie purposes, transmitted data, notices, consent timing and applicable jurisdiction before a legal conclusion. Sources: GDPR Articles 5, 6 and 12-13; EDPB FAQ below.

OBSERVED PAGE LIMITATIONS
{quality}

FILES
results.csv: ten rows containing all requested measurements and quality flags.
mission2.xlsx: readable network and cookie tables, plus formula-based group medians.
group_statistics.csv: mean, median, minimum and maximum by group.
group_comparison.png: group medians for total requests, third-party requests and list matches.
requests_by_site.png: first/third-party request distribution for all ten sites.
Raw evidence, screenshots and browser metadata are retained in mission2/evidence; frozen source datasets and checksums are in mission2/sources.

REPRODUCING
From /home/ilyass/gdpr, activate .venv and run: python mission2.py --collect
Existing site evidence is reused, not overwritten. To make a new measurement, preserve this folder and use a fresh evidence directory in the script. Then run: python analyze_mission2.py
The workbook is a presentation of this saved measurement, not a live crawler.

REFERENCES
Tranco list 947P2: https://tranco-list.eu/list/947P2
Le Pochat et al. (2019), Tranco: A Research-Oriented Top Sites Ranking Hardened Against Manipulation. https://doi.org/10.14722/ndss.2019.23386
Disconnect tracking-protection dataset (CC BY-NC-SA 4.0): https://github.com/disconnectme/disconnect-tracking-protection
GDPR: https://eur-lex.europa.eu/eli/reg/2016/679/ojv
EDPB FAQ: https://www.edpb.europa.eu/contact/frequently-asked-questions_en
"""
(OUTPUT / "report.txt").write_text(report, encoding="utf-8")
print("\n".join(findings))
print("Evidence reconciliation checks passed for all ten sites.")
