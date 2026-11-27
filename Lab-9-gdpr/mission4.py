"""Mission 4: paired fresh-context baseline and protected visits.
Protection: LabShield 1.0, a third-party domain blocker using frozen Disconnect data.
Run: .venv/bin/python mission4.py
"""
import hashlib
import json
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, Error
from crawler import domain
from mission2 import tracker_index, matches, CATEGORIES

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "mission4"
SITES = [("TryHackMe", "https://tryhackme.com/", "daily_use"),
         ("YouTube", "https://www.youtube.com/", "daily_use"),
         ("JavaScript.info", "https://javascript.info/", "tranco_comparison")]
VERSION = "1.0"
SECONDS = 15


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def visit(browser, site, protected, index):
    name, url, group = site
    mode = "protected" if protected else "baseline"
    target = OUT / "evidence" / urlsplit(url).hostname / mode
    target.mkdir(parents=True, exist_ok=True)
    if (target / "summary.json").exists():
        return json.loads((target / "summary.json").read_text())
    started = now()
    root_domain = domain(urlsplit(url).hostname)
    rows, by_request, errors, script_errors = [], {}, [], []
    active = True
    context = browser.new_context(viewport={"width":1365,"height":768}, locale="en-US",
                                  timezone_id="Africa/Casablanca", service_workers="block")
    page = context.new_page()

    def record(request):
        if not active or urlsplit(request.url).scheme not in ("http", "https"):
            return None
        if request not in by_request:
            host = urlsplit(request.url).hostname
            row = {"id":len(rows)+1,"time_utc":now(),"url":request.url,"method":request.method,
                   "host":host,"party":"first" if domain(host)==root_domain else "third",
                   "resource_type":request.resource_type,"route_action":"not_intercepted",
                   "status":None,"failure":None,"tracker_matches":matches(host,index)}
            rows.append(row)
            by_request[request]=row
        return by_request[request]

    def route_handler(route):
        request=route.request
        row=record(request)
        host=urlsplit(request.url).hostname
        block=protected and domain(host)!=root_domain and bool(matches(host,index))
        if row is not None:
            row['route_action']='blocked' if block else 'continued'
        if block:
            route.abort('blockedbyclient')
        else:
            route.continue_()

    def response_handler(response):
        if active and response.request in by_request:
            by_request[response.request]['status']=response.status

    def failure_handler(request):
        if active and request in by_request:
            by_request[request]['failure']=request.failure

    def script_error(error):
        if active:
            script_errors.append(str(error)[:1000])

    # Routing also disables cache, so baseline uses the same routing infrastructure.
    context.route('**/*',route_handler)
    context.on('request',record)
    context.on('response',response_handler)
    context.on('requestfailed',failure_handler)
    page.on('pageerror',script_error)
    navigation_status=None
    try:
        response=page.goto(url,wait_until='domcontentloaded',timeout=30000)
        navigation_status=response.status if response else None
    except Error as e:
        errors.append(str(e))
    page.wait_for_timeout(SECONDS*1000)
    active=False
    ended=now()
    # Snapshots are taken immediately after the observation window; their requests are excluded.
    cookies=context.cookies()
    inventory=[]
    for c in cookies:
        inventory.append({k:v for k,v in c.items() if k!='value'} | {'value_length':len(c['value']),
                          'party':'first' if domain(c['domain'])==root_domain else 'third'})
    final_url=page.url
    title=page.title()
    text=page.locator('body').inner_text(timeout=5000)
    (target/'page_text.txt').write_text(text,encoding='utf-8')
    quality=page.evaluate('''() => ({
       headings: [...document.querySelectorAll('h1,h2')].map(e=>e.innerText).filter(Boolean).slice(0,12),
       links: document.querySelectorAll('a[href]').length,
       visible_broken_images: [...document.images].filter(i=>{const r=i.getBoundingClientRect();
         return r.width>0 && r.height>0 && r.top<innerHeight && r.bottom>0 && i.complete && i.naturalWidth===0;}).length,
       visible_images: [...document.images].filter(i=>{const r=i.getBoundingClientRect();return r.width>0&&r.height>0&&r.top<innerHeight&&r.bottom>0;}).length
    })''')
    try:
        page.screenshot(path=str(target/'page.png'),timeout=10000)
    except Error as e:
        errors.append(str(e))
    context.close()
    third=[r for r in rows if r['party']=='third']
    blocked=[r for r in rows if r['route_action']=='blocked']
    assert all(r['status'] is None for r in blocked), 'Blocked route received a response'
    summary={'name':name,'url':url,'group':group,'mode':mode,'started_utc':started,'ended_utc':ended,
             'title':title,'final_url':final_url,'navigation_status':navigation_status,
             'total_attempts':len(rows),'third_party_attempts':len(third),
             'blocked_attempts':len(blocked),
             'third_party_blocked_attempts':sum(r['route_action']=='blocked' for r in third),
             'third_party_hosts_attempted':len({r['host'] for r in third}),
             'third_party_hosts_with_response':len({r['host'] for r in third if r['status'] is not None}),
             'third_party_requests_with_response':sum(r['status'] is not None for r in third),
             'requests_with_response':sum(r['status'] is not None for r in rows),
             'nonblocked_failed_requests':sum(r['failure'] is not None and r['route_action']!='blocked' for r in rows),
             'http_error_responses':sum(r['status'] is not None and r['status']>=400 for r in rows),
             'unresolved_nonblocked_attempts':sum(r['status'] is None and r['failure'] is None and r['route_action']!='blocked' for r in rows),
             'total_cookies':len(cookies),'third_party_cookies':sum(c['party']=='third' for c in inventory),
             'script_error_count':len(script_errors),'visible_broken_images':quality['visible_broken_images'],
             'challenge_detected':any(s in (title+' '+text).lower() for s in ['just a moment','performing security verification','verify you are human']),
             'errors':errors}
    for filename,data in [('summary.json',summary),('requests.json',rows),('cookies.json',inventory),
                          ('page_quality.json',quality),('script_errors.json',script_errors)]:
        save(target/filename,data)
    print(f"{name} {mode}: {len(cookies)} cookies; {summary['third_party_hosts_with_response']} third-party hosts with responses; {len(blocked)} blocked attempts",flush=True)
    return summary


def main():
    OUT.mkdir(exist_ok=True)
    index=tracker_index()
    source=ROOT/'mission2/sources/disconnect.json'
    config={'protection_product':'LabShield','protection_version':VERSION,
            'implementation':'Custom Playwright domain route blocker; not the Disconnect browser extension.',
            'list_source':'https://github.com/disconnectme/disconnect-tracking-protection',
            'list_snapshot':'mission2/sources/disconnect.json','list_downloaded_date':'2026-11-26',
            'list_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'categories':CATEGORIES,
            'rule':'Block only third-party requests whose host equals a listed domain or a dot-delimited subdomain. No entity exceptions, URL-path rules or CNAME uncloaking.',
            'party_rule':'Registrable domain relative to requested site; private suffixes included. Chosen sites are checked for cross-domain redirects.',
            'baseline':'Fresh baseline visits use a pass-through route; original Mission 2 baseline is retained separately.',
            'headless':True,'viewport':[1365,768],'locale':'en-US','timezone':'Africa/Casablanca',
            'network_location':'Not independently verified','service_workers':'blocked in both conditions',
            'cache':'Routing enabled in both conditions, disabling HTTP cache',
            'wait_after_domcontentloaded_seconds':SECONDS,'navigation_timeout_seconds':30,
            'fresh_context_each_visit':True,'consent_action':'none','login':False,
            'order':'baseline then protected for each site; one pair per site',
            'playwright_version':version('playwright'),'tldextract_version':version('tldextract'),
            'limitations':['Routing may not re-intercept redirect hops. Non-intercepted requests are recorded separately.',
                           'Response-confirmed hosts are a conservative contacted-host measure, not a packet-level audit.',
                           'A continued route or an attempt is not proof of successful transmission.',
                           'Script, iframe and page layout checks are observational; login, media playback and workflows are not exercised.']}
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch()
        config['browser']='Chromium '+browser.version
        save(OUT/'configuration.json',config)
        for site in SITES:
            pair=[visit(browser,site,mode,index) for mode in [False,True]]
            b,s=pair
            assert domain(urlsplit(b['final_url']).hostname)==domain(urlsplit(site[1]).hostname)
            assert domain(urlsplit(s['final_url']).hostname)==domain(urlsplit(site[1]).hostname)
            results.append({'name':site[0],'group':site[2],'baseline':b,'protected':s,
                            'cookie_reduction_percent':100*(b['total_cookies']-s['total_cookies'])/b['total_cookies'] if b['total_cookies'] else None})
        browser.close()
    save(OUT/'results.json',results)
    print('Completed three paired visits.',flush=True)


if __name__=='__main__':
    main()
