"""Investigate saved Mission 2 evidence; generate Mission 3 report and word cloud.

No websites are revisited. Vendor classifications are researched annotations,
not automatic legal conclusions. Run: .venv/bin/python mission3.py
"""
import hashlib
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import sync_playwright
from wordcloud import WordCloud

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "mission3"
OUT.mkdir(exist_ok=True)
EVIDENCE = ROOT / "mission2/evidence"
SOURCES = {
    "S1": ("Meta: fbp and fbc parameters", "https://developers.facebook.com/documentation/ads-commerce/conversions-api/parameters/fbp-and-fbc"),
    "S2": ("Twilio: client-side persistence in Analytics.js", "https://www.twilio.com/docs/segment/connections/sources/catalog/libraries/website/javascript/cookie-validity-update"),
    "S3": ("Cloudflare: cookies", "https://developers.cloudflare.com/fundamentals/reference/policies-compliances/cloudflare-cookies/"),
    "S4": ("Google: how cookies are used", "https://policies.google.com/technologies/cookies?hl=en"),
    "S5": ("Google Analytics: GA4 cookie usage", "https://support.google.com/analytics/answer/11397207?hl=en"),
    "S6": ("Google: reCAPTCHA FAQ", "https://developers.google.com/recaptcha/docs/faq"),
    "S7": ("Google Analytics: data collection", "https://support.google.com/analytics/answer/11593727?hl=en"),
    "S8": ("Twilio: managing identity in Analytics.js", "https://www.twilio.com/docs/segment/connections/sources/catalog/libraries/website/javascript/identity"),
    "S9": ("Microsoft: OAuth authorization code flow", "https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow"),
    "S10": ("GDPR, Regulation (EU) 2016/679", "https://eur-lex.europa.eu/eli/reg/2016/679/"),
    "S11": ("European Data Protection Board: FAQ", "https://www.edpb.europa.eu/contact/frequently-asked-questions_en"),
}


def read(host, file):
    return json.loads((EVIDENCE / host / file).read_text())


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def esc(value):
    return html.escape(str(value))


def cite(key):
    title, url = SOURCES[key]
    return f'<a href="{esc(url)}">[{key}]</a>'


# Site, exact cookie identity, likely category, purpose, identifier assessment, source.
definitions = [
    ("tryhackme.com", "_fbp", ".tryhackme.com", "Advertising", "Meta Pixel browser identification for advertising measurement.", "Potentially identifying browser ID; actual value not retained.", "S1"),
    ("tryhackme.com", "ajs_anonymous_id", ".tryhackme.com", "Analytics", "Segment anonymous visitor identifier for event association.", "Potentially identifying visitor ID. 'Anonymous' in its name does not establish anonymisation.", "S2"),
    ("tryhackme.com", "__cf_bm", ".hsforms.net", "Strictly necessary / security (vendor classification)", "Cloudflare bot detection for an embedded service.", "May include an encrypted session identifier. No proof of cross-site identity; value and partition key not retained.", "S3"),
    ("www.youtube.com", "YSC", ".youtube.com", "Strictly necessary / security (likely)", "Detects spam, fraud and abuse within a browsing session.", "Potential session-level linkage; cannot determine identifiable content from the inventory.", "S4"),
    ("www.youtube.com", "PREF", ".youtube.com", "Preferences", "Stores playback and page preferences.", "Not established as a unique ID; preferences can still relate to a user.", "S4"),
    ("www.youtube.com", "VISITOR_INFO1_LIVE", ".youtube.com", "Analytics / preferences; possible advertising", "Google documents several uses; exact active purpose depends on configuration.", "Potential visitor-level linkage; actual value and active use were not inspected.", "S4"),
    ("javascript.info", "_ga", ".javascript.info", "Analytics", "GA4 distinguishes visitors using a client identifier.", "Potentially identifying client ID; cookie-to-request equality cannot be checked without its value.", "S5"),
    ("javascript.info", "_ga_2LWB61WGYJ", ".javascript.info", "Analytics", "GA4 property cookie that persists session state.", "Potential session linkage with other analytics identifiers; actual value not retained.", "S5"),
    ("javascript.info", "_GRECAPTCHA", "www.google.com", "Strictly necessary / security (vendor classification)", "reCAPTCHA risk analysis.", "Opaque security state may permit linkage; identifiable content is unconfirmed.", "S6"),
]
cookies = []
for host, name, cookie_domain, category, purpose, identifying, source in definitions:
    matches = [c for c in read(host, "cookies.json") if c["name"] == name and c["domain"] == cookie_domain]
    assert len(matches) == 1, (host, name, cookie_domain)
    cookie = matches[0]
    cookies.append({"website": host, **cookie, "likely_category": category,
                    "likely_purpose": purpose, "potential_identification": identifying,
                    "source": SOURCES[source][1], "source_id": source,
                    "evidence": f"mission2/evidence/{host}/cookies.json", "assessment": "Purpose inferred from vendor documentation; actual site use not conclusively established."})
assert len(cookies) == 9 and len({c["website"] for c in cookies}) == 3
save("cookie_investigation.json", cookies)

# Frequency counts cover exactly the final ten-site cohort, not rejected candidate sites.
cohort = json.loads((ROOT / "mission2/outputs/results.json").read_text())
frequencies, occurrences, excluded = Counter(), [], []
query_count, body_count, request_count = 0, 0, 0
for site in cohort:
    host = urlsplit(site["url"]).hostname
    for request in read(host, "requests.json"):
        request_count += 1
        for location, field in [("query", "query_keys"), ("POST body", "post_keys")]:
            for key in request[field]:
                # Exclude raw query tails that parse as URL-valued keys rather than names.
                # Retain exact spelling/case, dots and brackets; no stemming/stop-word filtering.
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\[\]-]{0,79}", key):
                    excluded.append({"website": host, "request_id": request["id"], "location": location,
                                     "reason": "Nonstandard key (e.g. URL-shaped query tail), excluded from word cloud; original preserved in raw evidence."})
                    continue
                frequencies[key] += 1
                query_count += location == "query"
                body_count += location == "POST body"
                occurrences.append({"parameter": key, "website": host, "request_id": request["id"],
                                    "destination": request["host"], "location": location})
save("parameter_frequencies.json", [{"parameter": k, "count": v} for k, v in frequencies.most_common()])
save("parameter_occurrences.json", occurrences)
save("excluded_parameters.json", excluded)
WordCloud(width=1600, height=650, background_color="white", colormap="viridis",
          max_words=80, random_state=42, collocations=False, prefer_horizontal=.95,
          relative_scaling=.5).generate_from_frequencies(dict(frequencies)).to_file(str(OUT / "parameter_wordcloud.png"))

def investigate(host, number, parameter, location, meaning, assessment, source):
    request = next(r for r in read(host, "requests.json") if r["id"] == number)
    field = "query_keys" if location == "query" else "post_keys"
    assert parameter in request[field]
    url = urlsplit(request["url"])
    values = [v for k, v in parse_qsl(url.query, keep_blank_values=True) if k == parameter] if location == "query" else None
    return {"website": host, "request_id": number, "time_utc": request["time_utc"],
            "method": request["method"], "endpoint": f"{url.scheme}://{url.netloc}{url.path}",
            "destination": request["host"], "party": request["party"], "status": request["status"],
            "failure": request["failure"], "parameter": parameter, "location": location,
            "value_evidence": f"{len(values)} value(s); length(s): {[len(v) for v in values]}; values omitted from report." if values is not None else "Key recorded; raw POST body and values were not retained. Nonempty content cannot be established.",
            "possible_meaning": meaning, "privacy_assessment": assessment, "source_id": source,
            "source": SOURCES[source][1], "evidence": f"mission2/evidence/{host}/requests.json; id={number}"}

requests = [
    investigate("javascript.info", 23, "cid", "query", "Likely GA client identifier, inferred from the /g/collect destination and Google's client-ID documentation; the abbreviated wire key is not independently documented here.", "Nonempty identifier-like value may associate events with a browser. The co-occurring _ga cookie supports this interpretation, but value equality and persistence were not verified.", "S7"),
    investigate("tryhackme.com", 162, "anonymousId", "POST body", "Likely a pseudonymous visitor identifier on the site's anonymous-page-view endpoint. Segment uses this spelling, but the first-party endpoint's implementation is not proven to be Segment.", "The POST field names include anonymousId and device_id. Keys alone do not prove nonempty identifiers, identity or linkage to a person.", "S8"),
    investigate("outlook.office.com", 22, "client_id", "query", "Microsoft documents this as the registered application ID in an OAuth authorization request.", "An application identifier is not, by itself, a personal identifier. Other fields and network metadata can still involve personal data; no login was performed.", "S9"),
]
save("request_investigation.json", requests)

findings = [
    {"title": "Advertising-related cookie before any recorded consent action", "classification": "Potential issue",
     "technical_evidence": "TryHackMe's fresh context stored first-party _fbp with about 90 days remaining. The crawl metadata records consent_action=none and login=false. The saved page text shows Cookie Settings and Allow All. The cookie value was not retained, and its exact write time was not captured.",
     "possible_processing": "A browser identifier could support advertising measurement and association of visits. Meta's documentation supports the cookie's likely role; this capture does not prove that its value was sent to Meta.",
     "relevant_requirements": "GDPR Arts. 4(1), 5(1)(a), 6 and 12-13; Arts. 4(11) and 7 if consent is relied on. Device-access consent must also be assessed under applicable ePrivacy/national law.",
     "additional_evidence": "Verify visitor location and legal applicability, exact cookie-write timing, consent configuration, vendor requests and values, actual purpose, lawful basis, retention and notices. Repeat comparable fresh-profile no-choice, reject and accept visits in the applicable jurisdiction. No rejection experiment was performed here.",
     "recommended_control": "If consent is required, gate the relevant tags until a valid choice and verify rejection and withdrawal. Document vendor purposes and retention.",
     "evidence_refs": ["mission2/evidence/tryhackme.com/cookies.json: _fbp", "mission2/evidence/tryhackme.com/metadata.json", "mission2/evidence/tryhackme.com/page_text.txt"], "sources": ["S1", "S10", "S11"]},
    {"title": "Identifier-named fields in a first-party analytics POST", "classification": "Inconclusive",
     "technical_evidence": "TryHackMe request 162 was POST /api/v2/analytics/anonymous-page-view and received HTTP 200. Extracted body keys include anonymousId and device_id. The inventory also contains ajs_anonymous_id, but no body or cookie values were retained.",
     "possible_processing": "Potential association of page views with a browser or device. A field called anonymousId can be pseudonymous rather than anonymous. It is unknown whether these particular fields were empty or matched the cookie.",
     "relevant_requirements": "GDPR Art. 4(1) concerns identifiability; Arts. 5(1)(a), 6 and 12-13 concern lawful and transparent processing. Consent validity matters if consent is the claimed basis.",
     "additional_evidence": "Inspect a controlled capture of the field values, test persistence and cookie linkage, and review server-side uses, recipient access, retention, purposes and the applicable lawful basis. HTTP 200 alone does not prove storage or profiling.",
     "recommended_control": "Minimize analytics identifiers and define retention. Explain any visitor linkage accurately in the notice; verify that implementation matches its stated basis.",
     "evidence_refs": ["mission2/evidence/tryhackme.com/requests.json: id=162", "mission2/evidence/tryhackme.com/cookies.json: ajs_anonymous_id"], "sources": ["S2", "S8", "S10"]}
]
save("compliance_observations.json", findings)
manifest = {"measurement_date": "2026-11-26", "research_date": "2026-11-26",
            "sites": [s["name"] for s in cohort], "requests_examined": request_count,
            "parameter_occurrences": sum(frequencies.values()), "distinct_parameter_names": len(frequencies),
            "query_occurrences": query_count, "post_body_occurrences": body_count,
            "excluded_occurrences": len(excluded), "cloud_max_words": 80,
            "sources": {k: {"title": v[0], "url": v[1]} for k, v in SOURCES.items()},
            "evidence_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for s in cohort for p in (EVIDENCE / urlsplit(s['url']).hostname).glob('*.json')}}
save("methodology.json", manifest)

cookie_rows = ""
for c in cookies:
    lifetime = "Session" if c["type"] == "session" else f"Persistent<br>{c['remaining_days']:.2f} days"
    cookie_rows += f"<tr><td>{esc(c['website'])}</td><td><b>{esc(c['name'])}</b><br>{esc(c['domain'])}</td><td>{c['party']}-party</td><td>{lifetime}</td><td><b>{esc(c['likely_category'])}</b><br>{esc(c['likely_purpose'])} {cite(c['source_id'])}</td><td>{esc(c['potential_identification'])}</td></tr>"

request_blocks = ""
for r in requests:
    request_blocks += f"""<article><h3>{esc(r['parameter'])} <span class="muted">/ {esc(r['website'])}, request {r['request_id']}</span></h3>
    <table><tr><th>Observed request</th><th>Possible meaning</th><th>Privacy interpretation</th></tr>
    <tr><td><b>{r['method']} {esc(r['endpoint'])}</b><br>HTTP {r['status']}; {r['party']}-party relative to final page.<br>Key in {r['location']}.<br>{esc(r['value_evidence'])}</td><td>{esc(r['possible_meaning'])} {cite(r['source_id'])}</td><td>{esc(r['privacy_assessment'])}</td></tr></table></article>"""
finding_blocks = ""
for i, f in enumerate(findings, 1):
    finding_blocks += f"<article><h3>{i}. {esc(f['title'])} <span class='badge'>{f['classification']}</span></h3>"
    for key, label in [("technical_evidence", "Technical evidence"), ("possible_processing", "Possible processing"), ("relevant_requirements", "Relevant requirements"), ("additional_evidence", "Evidence still needed"), ("recommended_control", "Control to consider")]:
        finding_blocks += f"<p><b>{label}.</b> {esc(f[key])}</p>"
    finding_blocks += "<p>References: " + " ".join(cite(s) for s in f["sources"]) + "</p></article>"
source_items = "".join(f'<li><b>{key}.</b> <a href="{esc(url)}">{esc(title)}</a><br><span class="url">{esc(url)}</span></li>' for key, (title,url) in SOURCES.items())
top = "".join(f"<tr><td>{esc(key)}</td><td>{count}</td></tr>" for key,count in frequencies.most_common(10))

document = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Mission 3 - Follow the Data</title>
<style>
@page {{ size:A4 landscape; margin:12mm 14mm; }}
* {{box-sizing:border-box}} body {{font:11px/1.42 Arial,sans-serif;color:#223348;margin:0;background:white}}
.page {{break-after:page}} .page:last-child {{break-after:auto}}
h1 {{font-size:25px;margin:5px 0 9px;color:#173b60}} h2 {{font-size:20px;margin:7px 0 12px;color:#173b60}}
h3 {{font-size:14px;margin:12px 0 6px}} p {{margin:6px 0}} .eyebrow {{font-size:10px;letter-spacing:1px;color:#596d7c}}
.muted {{color:#596d7c;font-size:11px;font-weight:normal}} .intro {{font-size:12px;margin-bottom:14px}}
table {{width:100%;border-collapse:collapse;table-layout:fixed;font-size:10.5px}} th {{background:#203f63;color:white;text-align:left;padding:7px}}
td {{padding:7px;vertical-align:top;border-bottom:1px solid #dbe3ec;overflow-wrap:anywhere}} tr:nth-child(even) td {{background:#f3f6f9}}
.cookies td {{padding:6px}} .note {{background:#edf3f8;padding:10px;margin:10px 0}} a {{color:#205d8e;text-decoration:none}}
.cloud {{display:grid;grid-template-columns:4fr 1fr;gap:20px;align-items:center}} .cloud img {{width:100%}}
.badge {{font-size:10px;background:#e7edf4;color:#203f63;padding:4px 7px;margin-left:10px}}
.findings {{font-size:11px}} .findings article {{margin-bottom:15px}}
.sources {{columns:2;column-gap:30px;padding-left:0;list-style:none;font-size:10.5px}} .sources li {{break-inside:avoid;margin-bottom:10px}}
.url {{font-size:9px;overflow-wrap:anywhere;color:#596d7c}} .footer {{margin-top:14px;font-size:10px;color:#596d7c}}
</style></head><body>
<section class="page"><div class="eyebrow">GRC DETECTIVE / 26 NOVEMBER 2026 / TASK 3A</div><h1>Mission 3: Follow the Data</h1>
<p class="intro">Nine observed cookies across TryHackMe, YouTube and JavaScript.info. These public pages provide a mix of analytics, preferences and security technologies. Classifications are likely purposes supported by vendor documentation, not proven site-specific uses.</p>
<table class="cookies"><colgroup><col style="width:12%"><col style="width:19%"><col style="width:8%"><col style="width:10%"><col style="width:25%"><col style="width:26%"></colgroup>
<tr><th>Visited site</th><th>Cookie / stored domain</th><th>Party</th><th>Type / remaining lifetime</th><th>Likely purpose and source</th><th>Potentially identifying?</th></tr>{cookie_rows}</table>
</section>

<section class="page"><div class="eyebrow">TASK 3B / PARAMETER FREQUENCIES</div><h2>What parameter names appear most often?</h2>
<p class="intro">All {request_count} requests from the final ten-site Mission 2 cohort were examined. The word cloud uses the Python <b>wordcloud</b> library and displays the 80 most frequent eligible names.</p>
<div class="cloud"><img src="parameter_wordcloud.png" alt="Word cloud of HTTP query and available POST-body parameter names"><table><tr><th>Parameter</th><th>Count</th></tr>{top}</table></div>
<div class="note"><b>Counting rule:</b> one occurrence per extracted key occurrence, including repeated query keys and recursively extracted JSON keys. Names retain case; no stop words are removed. {sum(frequencies.values())} eligible occurrences cover {len(frequencies)} distinct names ({query_count} query, {body_count} POST). One URL-shaped query tail is excluded and logged. Figure size reflects frequency, not privacy risk.</div>
<p>The common names <b>v</b> and <b>ver</b> are consistent with version parameters in many requests; that is context-dependent, not a universal definition. Names such as <b>cid</b> require examination of their destination and values. A frequent key is not automatically a tracker or personal data.</p>
<p><b>Coverage limitation:</b> the original crawler extracted form-encoded and JSON POST keys. Other encodings, unavailable bodies, headers, WebSockets and raw POST values are absent. An empty post_keys list does not establish that a POST had no body.</p>
<p class="footer">Reproduce with: .venv/bin/python mission3.py. Frequencies and per-request provenance are exported as JSON.</p></section>

<section class="page"><div class="eyebrow">TASK 3B / THREE REQUEST INVESTIGATIONS</div><h2>Three identifiers with different meanings</h2>
<p class="intro">Request IDs refer to the saved requests.json file for the named site. URLs below omit query values. A received response supports contact with the endpoint; it does not prove how the recipient used the data.</p>
{request_blocks}
<div class="note">The word "anonymous" does not prove anonymisation. Conversely, an ID can identify an application rather than a person. We cannot join anonymousId, cid or any cookie value across systems because the necessary values were not retained.</div>
</section>

<section class="page findings"><div class="eyebrow">TASK 3C / EVIDENCE-BASED ASSESSMENT</div><h2>Two observations for further audit</h2>
{finding_blocks}
<div class="note"><b>Does detecting personal data automatically prove a GDPR violation?</b> No. Personal-data processing can be lawful. Assess applicability, purposes, legal basis, transparency, necessity and safeguards. Consent is not the only legal basis; device access has separate ePrivacy/national requirements. Here, some observations identify only keys or likely cookie roles, so they do not even conclusively establish identifiable personal data in the captured values. {cite('S10')} {cite('S11')}</div>
</section>

<section class="page"><div class="eyebrow">SOURCES / METHOD / LIMITATIONS</div><h2>Traceable evidence and references</h2>
<p>Vendor references were checked on 26 November 2026. The report reuses Mission 2 evidence without revisiting the sites. Sources describe typical behavior; the site's actual configuration remains a separate audit question.</p>
<ol class="sources">{source_items}</ol>
<h3>Observation conditions</h3>
<p>Chromium 159.0.8154.6; Playwright 1.65.2; fresh headless contexts; en-US; Africa/Casablanca timezone; 1365 x 768 viewport; 15 seconds after DOM load; service workers blocked. No sign-in or consent-button interaction. Network location was not independently verified. No rejection/acceptance comparison was performed.</p>
<p>LinkedIn's challenge and Canvas/Outlook login pages remain in the ten-site parameter corpus. The cookie case studies use three public pages. The snapshot cannot prove server-side use, legal applicability, notice contradictions, valid consent, or absence of unobserved tracking. Privacy notices were not comprehensively audited in this mission.</p>
<div class="note">Lifetimes are measured remaining expiry, not vendor defaults. Cookie values were not saved; length alone does not establish uniqueness or personal data. First/third party uses registrable domains. Security classification does not by itself establish a legal consent exemption. Partition attributes were not retained.</div>
<p class="footer">Evidence: the three sites' cookies.json inventories under mission2/evidence. Full expiry timestamps and source links are retained in cookie_investigation.json.</p>
<h3>Evidence index</h3>
<p>Cookie rows: mission2/evidence/[site]/cookies.json. Request rows: javascript.info id 23; tryhackme.com id 162; outlook.office.com id 22. Consent-action evidence: tryhackme.com/metadata.json and page_text.txt. JSON exports in mission3 retain all selections, source URLs, counts and SHA-256 hashes of input evidence.</p>
</section></body></html>"""
(OUT / "report.html").write_text(document, encoding="utf-8")
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto((OUT / "report.html").as_uri(), wait_until="load")
    page.pdf(path=str(OUT / "mission3_report.pdf"), prefer_css_page_size=True, print_background=True)
    browser.close()
print(json.dumps({"cookies": len(cookies), "sites": 3, "requests_investigated": len(requests),
                  "compliance_observations": len(findings), "parameter_occurrences": sum(frequencies.values()),
                  "unique_parameter_names": len(frequencies), "output": str(OUT)}, indent=2))
