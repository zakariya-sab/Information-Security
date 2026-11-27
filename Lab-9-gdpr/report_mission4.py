"""Validate saved paired visits and build the Mission 4 report."""
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'mission4'
results=json.loads((OUT/'results.json').read_text())
config=json.loads((OUT/'configuration.json').read_text())
review=json.loads((OUT/'visual_review.json').read_text())
assert len(results)==3
for result in results:
    for mode in ['baseline','protected']:
        s=result[mode]
        path=OUT/'evidence'/urlsplit(s['url']).hostname/mode
        requests=json.loads((path/'requests.json').read_text())
        cookies=json.loads((path/'cookies.json').read_text())
        assert s['total_attempts']==len(requests)
        assert s['total_cookies']==len(cookies)
        assert s['blocked_attempts']==sum(r['route_action']=='blocked' for r in requests)
        assert all(r['status'] is None and r['party']=='third' for r in requests if r['route_action']=='blocked')
        assert s['third_party_hosts_with_response']==len({r['host'] for r in requests if r['party']=='third' and r['status'] is not None})
        if mode=='baseline': assert s['blocked_attempts']==0
    b,p=result['baseline'],result['protected']
    expected=100*(b['total_cookies']-p['total_cookies'])/b['total_cookies'] if b['total_cookies'] else None
    assert expected==result['cookie_reduction_percent']

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False})
fig,axes=plt.subplots(1,2,figsize=(12,4.5))
x=np.arange(3)
for ax,metric,title in zip(axes,['total_cookies','third_party_hosts_with_response'],['Stored cookies','Third-party hosts with responses']):
    for offset,mode,color,label in [(-.19,'baseline','#245687','Baseline'),(.19,'protected','#D48332','Protected')]:
        bars=ax.bar(x+offset,[r[mode][metric] for r in results],.36,label=label,color=color)
        ax.bar_label(bars,padding=3)
    ax.set_xticks(x,[r['name'] for r in results]);ax.set_title(title,loc='left',weight='bold');ax.set_ylabel('Count')
    ax.set_ylim(0,max(r[m][metric] for r in results for m in ['baseline','protected'])*1.25+1)
    ax.set_axisbelow(True);ax.grid(axis='y',alpha=.18)
axes[0].legend(frameon=False)
fig.text(.02,.015,'One fresh baseline/protected pair per site. Response-confirmed hosts are a conservative contact measure.',fontsize=9,color='#555555')
fig.tight_layout(rect=[0,.05,1,1]);fig.savefig(OUT/'protection_comparison.png',dpi=180);plt.close(fig)

def esc(v):return html.escape(str(v))
def pair(r,key):return f"{r['baseline'][key]} / {r['protected'][key]}"
summary_rows='';failure_rows='';observations=''
for r in results:
    pct='N/A' if r['cookie_reduction_percent'] is None else f"{r['cookie_reduction_percent']:.1f}%"
    summary_rows+=f"<tr><td><b>{esc(r['name'])}</b><br>{esc(r['group'])}</td><td>{pair(r,'third_party_hosts_with_response')}</td><td>{pair(r,'third_party_attempts')}</td><td>{r['protected']['third_party_blocked_attempts']}</td><td>{pair(r,'third_party_requests_with_response')}</td><td>{pair(r,'total_cookies')}</td><td>{pct}</td></tr>"
    failure_rows+=f"<tr><td>{esc(r['name'])}</td><td>{pair(r,'navigation_status')}</td><td>{pair(r,'nonblocked_failed_requests')}</td><td>{pair(r,'http_error_responses')}</td><td>{pair(r,'script_error_count')}</td><td>{pair(r,'visible_broken_images')}</td></tr>"
    observations+=f"<h3>{esc(r['name'])}</h3><p>{esc(review[r['name']])}</p>"
totals={m:sum(r[m]['total_cookies'] for r in results) for m in ['baseline','protected']}
aggregate=100*(totals['baseline']-totals['protected'])/totals['baseline'] if totals['baseline'] else None
overall=f"Across these three paired visits, stored cookies changed from {totals['baseline']} to {totals['protected']}. The pooled reduction was {aggregate:.1f}% (computed from summed counts, not an average of site percentages)." if aggregate is not None else 'The baseline stored no cookies, so a pooled reduction is undefined.'

doc=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Mission 4 - Privacy protection comparison</title><style>
@page {{size:A4 landscape;margin:13mm 15mm}} body {{font:12px/1.45 Arial,sans-serif;color:#233348;margin:0}} .page {{break-after:page}} .page:last-child {{break-after:auto}}
h1 {{font-size:26px;color:#183d60;margin:7px 0 12px}} h2 {{font-size:21px;color:#183d60;margin:7px 0 12px}} h3 {{font-size:14px;margin:12px 0 4px}} p {{margin:7px 0}} .eyebrow {{font-size:10px;color:#607385;letter-spacing:1px}}
table {{width:100%;border-collapse:collapse;font-size:11px;table-layout:fixed;margin:12px 0}} th {{background:#203f63;color:white;text-align:left;padding:8px}} td {{padding:8px;border-bottom:1px solid #dae3ec;vertical-align:top}} tr:nth-child(even) td {{background:#f1f5f9}}
.note {{background:#edf3f8;padding:12px;margin:12px 0}} .chart {{width:85%;display:block;margin:10px auto}} a {{color:#205c8c}} .mono {{font:10px monospace;overflow-wrap:anywhere}} .small {{font-size:10px;color:#516577}}
</style></head><body>
<section class="page"><div class="eyebrow">GRC DETECTIVE / MISSION 4 / 26 NOVEMBER 2026</div><h1>Deploy the privacy shield</h1>
<p>TryHackMe and YouTube represent the daily-use group; JavaScript.info represents the Tranco comparison group. Each site received a new baseline visit and a fresh protected visit. All values below are <b>baseline / protected</b> except blocked attempts and reduction.</p>
<table><tr><th>Website / group</th><th>Third-party hosts with responses</th><th>Third-party request attempts</th><th>Protected attempts blocked</th><th>Third-party requests with responses</th><th>Stored cookies</th><th>Cookie reduction</th></tr>{summary_rows}</table>
<p><b>Formula:</b> Cookie reduction (%) = 100 x (baseline cookies - protected cookies) / baseline cookies. If the baseline is zero, the percentage is undefined.</p>
<img class="chart" src="protection_comparison.png" alt="Baseline and protected cookie counts and third-party hosts with responses">
<p>{esc(overall)}</p>
<div class="note">Blocked attempts were stopped by the route handler. They are <b>not transmitted requests</b>. A request event or a continued route alone is not evidence that traffic reached its destination. Received HTTP responses provide the separate conservative contacted-host measure.</div>
</section>
<section class="page"><div class="eyebrow">OBSERVED FAILURES AND BREAKAGE</div><h2>Did the pages still load?</h2>
<p>Values are baseline / protected. Intentional blocks are excluded from the network-failure column. HTTP errors and uncaught page-script exceptions are separate measures and may overlap with other events.</p>
<table><tr><th>Website</th><th>Main page HTTP status</th><th>Other network failures</th><th>HTTP responses 400+</th><th>Uncaught script errors</th><th>Visible broken images</th></tr>{failure_rows}</table>
{observations}
<div class="note">The visual review covers the initial viewport, page headings and visible images. No account login, form submission, video playback or complete user workflow was tested. An intact landing page does not prove that every feature works. Dynamic content can differ between visits independently of blocking.</div>
<h3>Interpretation</h3><p>The measured changes describe this custom blocker under these visit conditions. Blocking a script can prevent downstream requests from being attempted at all; therefore the fall in attempts need not equal the number explicitly blocked. Fewer cookies or contacted hosts do not establish anonymity, complete tracking prevention or GDPR compliance.</p>
<p>Comparison uses freshly collected baselines rather than subtracting against older Mission 2 visits, to reduce timing and configuration differences. The original Mission 2 evidence remains unchanged.</p>
</section>
<section class="page"><div class="eyebrow">REPRODUCIBLE CONFIGURATION</div><h2>Protection tool, list and measurement settings</h2>
<table><tr><th style="width:23%">Setting</th><th>Recorded configuration</th></tr>
<tr><td>Product / version</td><td>LabShield {config['protection_version']}: custom Playwright request blocker. This is not a test of the Disconnect browser extension or uBlock Origin.</td></tr>
<tr><td>Browser</td><td>{esc(config['browser'])}; Playwright {esc(config['playwright_version'])}; headless.</td></tr>
<tr><td>Tracker list</td><td>Disconnect services.json snapshot downloaded 26 November 2026. Categories: {esc(', '.join(config['categories']))}.</td></tr>
<tr><td>Matching / protection</td><td>Abort matching third-party hosts and their subdomains. First-party domains are retained. No entity exceptions, path rules or CNAME uncloaking. Redirect hops may not be re-intercepted; request records distinguish non-intercepted hops.</td></tr>
<tr><td>Context and timing</td><td>Fresh isolated context for every visit; same requested URLs; 15 seconds after DOMContentLoaded with a 30-second navigation timeout. One baseline/protected pair per site, baseline first.</td></tr>
<tr><td>Controls</td><td>1365 x 768 viewport, en-US locale, Africa/Casablanca timezone. Network location not independently verified. Service workers blocked in both conditions. Both conditions use routing to keep cache behavior comparable.</td></tr>
<tr><td>User interaction</td><td>No sign-in, consent-button clicks, scrolling or submission of personal data. Cookie defaults retained; no additional browser privacy preference changed.</td></tr>
</table>
<p><b>List SHA-256:</b> <span class="mono">{config['list_sha256']}</span></p>
<h3>Limits and evidence</h3><p>These are single paired observations, not repeated randomized experiments. Counts can vary with network timing, geographic treatment, advertisements and content. Cookie snapshots count stored cookies, not all attempted writes. HTTP(S) page traffic is measured; other channels and server-side tracking are not assessed.</p>
<p>Evidence is saved under mission4/evidence/[host]/baseline and protected: requests.json, cookies.json, summary.json, page_quality.json, script_errors.json, page_text.txt and page.png. Block decisions, response statuses and failures are recorded separately. Configuration and comparisons are retained in configuration.json and results.json.</p>
<h3>Sources and reproduction</h3><p><a href="https://github.com/disconnectme/disconnect-tracking-protection">Disconnect tracking-protection data</a> (CC BY-NC-SA 4.0). <a href="https://playwright.dev/python/docs/api/class-browsercontext#browser-context-route">Playwright browser-context routing documentation</a>.</p>
<p class="small">From /home/ilyass/gdpr: .venv/bin/python mission4.py; .venv/bin/python report_mission4.py. Existing evidence is reused. Archive it before changing the collection destination for a new measurement; visual_review.json contains the human-readable snapshot assessment.</p>
</section></body></html>'''
(OUT/'report.html').write_text(doc,encoding='utf-8')
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page()
    page.goto((OUT/'report.html').as_uri(),wait_until='load')
    page.pdf(path=str(OUT/'mission4_report.pdf'),prefer_css_page_size=True,print_background=True)
    browser.close()
print(overall)
print('Counts, blocked-response separation, host sets and reduction calculations verified.')
