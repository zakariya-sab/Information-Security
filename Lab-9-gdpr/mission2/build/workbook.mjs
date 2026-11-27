import fs from 'node:fs/promises';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const base = new URL('../outputs/', import.meta.url);
const rows = JSON.parse(await fs.readFile(new URL('results.json', base), 'utf8'));
const stats = JSON.parse(await fs.readFile(new URL('group_statistics.json', base), 'utf8'));
const wb = Workbook.create();
const network = wb.worksheets.add('Network');
const cookies = wb.worksheets.add('Cookies');
const visits = wb.worksheets.add('Visits');
const groups = {daily_use:'Daily use', tranco_comparison:'Tranco comparison'};

function style(sheet, range, widths) {
  sheet.showGridLines = false;
  sheet.getRange(range).format.font = { name:'Arial', size:10, color:'#202B38' };
  sheet.getRange(range).format.rowHeight = 24;
  sheet.getRange(range).format.verticalAlignment = 'center';
  widths.forEach((width,i)=>sheet.getRangeByIndexes(0,i,40,1).format.columnWidthPx=width);
  sheet.getRange('A2').format.font = {name:'Arial',size:16,bold:true,color:'#203D60'};
  sheet.tabColor='#203D60';
}
function header(sheet, range) {
  sheet.getRange(range).format = {fill:'#203D60',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},wrapText:true,horizontalAlignment:'center',verticalAlignment:'center',rowHeight:42};
}
function stripes(sheet,start,end,lastColumn) {
  for(let row=start;row<=end;row++) if(row%2) sheet.getRange(`A${row}:${lastColumn}${row}`).format.fill='#F0F4F8';
}
style(network,'A1:K34',[155,145,85,90,90,90,110,105,110,90,165]);
network.getRange('A2').values=[['Mission 2: network activity']];
network.getRange('A4').values=[['26 November 2026. One fresh visit per site; challenge and login pages are included.']];
network.getRange('A6:K6').values=[['Website','Group','Tranco rank','Total requests','First-party requests','Third-party requests','Third-party domains','Tracker-list matches','Requests with response','Failed requests','Page observed']];
network.getRange('A7:K16').values=rows.map(r=>[r.name,groups[r.group],r.tranco_rank,r.total_requests,r.first_party_requests,r.third_party_requests,r.distinct_third_party_domains,r.tracker_matches,r.requests_with_response,r.failed_requests,r.page_observed]);
header(network,'A6:K6');stripes(network,7,16,'K');
network.getRange('C7:J16').setNumberFormat('#,##0');
network.freezePanes.freezeRows(6);network.freezePanes.freezeColumns(2);
network.getRange('A19').values=[['Group comparison: medians']];
network.getRange('A19').format.font.bold=true;
network.getRange('A21:C21').values=[['Metric','Daily use (n=5)','Comparison (n=5)']];
header(network,'A21:C21');
const networkMetrics=[['Total requests','D','total_requests'],['Third-party requests','F','third_party_requests'],['Third-party domains','G','distinct_third_party_domains'],['Tracker-list matches','H','tracker_matches']];
for(let i=0;i<networkMetrics.length;i++) {
  const [label,col,metric]=networkMetrics[i],row=22+i;
  network.getRange(`A${row}`).values=[[label]];
  network.getRange(`B${row}:C${row}`).formulas=[[`=MEDIAN(${col}7:${col}11)`,`=MEDIAN(${col}12:${col}16)`]];
}
network.getRange('B22:C25').setNumberFormat('0.0');
network.getRange('A28').values=[['Requests are observed attempts. Failed attempts are included; response counts are separate.']];
network.getRange('A29').values=[['Domain-list matches include first-party hosts and do not establish tracking or a legal violation.']];
network.getRange('A30').values=[['Party classification uses registrable domains relative to the final page, including private suffixes.']];
network.getRange('A31').values=[['Source: archived Playwright evidence, 26 November 2026. Source list versions and visit settings are on Visits.']];

style(cookies,'A1:I32',[155,145,100,100,100,100,100,140,140]);
cookies.getRange('A2').values=[['Mission 2: stored cookies']];
cookies.getRange('A4').values=[['Lifetimes are remaining days at collection. A blank means no persistent cookie was stored.']];
cookies.getRange('A6:I6').values=[['Website','Group','Total cookies','First-party cookies','Third-party cookies','Session cookies','Persistent cookies','Median remaining days','Maximum remaining days']];
for(let i=0;i<rows.length;i++) {
  const n=i+7,r=rows[i];
  cookies.getRange(`A${n}:B${n}`).formulas=[[`='Network'!A${n}`,`='Network'!B${n}`]];
  cookies.getRange(`C${n}:I${n}`).values=[[r.total_cookies,r.first_party_cookies,r.third_party_cookies,r.session_cookies,r.persistent_cookies,r.median_remaining_days,r.max_remaining_days]];
}
header(cookies,'A6:I6');stripes(cookies,7,16,'I');
cookies.getRange('C7:G16').setNumberFormat('#,##0');cookies.getRange('H7:I16').setNumberFormat('0.00');
cookies.freezePanes.freezeRows(6);cookies.freezePanes.freezeColumns(2);
cookies.getRange('A19').values=[['Cookie counts by group']];cookies.getRange('A19').format.font.bold=true;
cookies.getRange('A21:C21').values=[['Statistic','Daily use (n=5)','Comparison (n=5)']];header(cookies,'A21:C21');
['MEDIAN','AVERAGE','MIN','MAX'].forEach((fn,i)=>{
  const n=22+i;
  cookies.getRange(`A${n}`).values=[[[ 'Median','Mean','Minimum','Maximum'][i]]];
  cookies.getRange(`B${n}:C${n}`).formulas=[[`=${fn}(C7:C11)`,`=${fn}(C12:C16)`]];
});
cookies.getRange('B22:C25').setNumberFormat('0.0');
cookies.getRange('A28').values=[['Counts cover stored cookies in the entire fresh context, including authentication redirects.']];
cookies.getRange('A29').values=[['Cookie count does not measure all attempted writes or establish the purpose of a cookie.']];
cookies.getRange('A30').values=[['Source: per-site cookie inventories collected 26 November 2026. See report.txt for interpretation.']];

style(visits,'A1:F36',[155,330,210,180,145,190]);
visits.getRange('A2').values=[['Visit protocol and ranking sources']];
visits.getRange('A4').values=[['Canvas and Outlook ranks describe parent domains. TryHackMe overlaps the comparison rank band.']];
visits.getRange('A6:F6').values=[['Website','Requested URL','Measurement (UTC)','Ranked domain','Tranco rank','Page observed']];
visits.getRange('A7:F16').values=rows.map(r=>[r.name,r.url,new Date(r.measurement_utc),r.tranco_rank_domain,r.tranco_rank,r.page_observed]);
header(visits,'A6:F6');stripes(visits,7,16,'F');
visits.getRange('C7:C16').setNumberFormat('yyyy-mm-dd hh:mm:ss');visits.getRange('E7:E16').setNumberFormat('#,##0');
visits.getRange('A19:B19').values=[['Setting','Value']];header(visits,'A19:B19');
const settings=[
 ['Browser','Chromium 159.0.8154.6 / Playwright 1.65.2'],
 ['Profile','Fresh, headless; no login or consent action'],
 ['Timing','15 s after DOM load; navigation timeout 30 s'],
 ['Viewport / locale','1365 x 768 / en-US'],
 ['Timezone','Africa/Casablanca; location not verified'],
 ['Service workers','Blocked; browser cookie defaults retained'],
 ['Tranco list','947P2, generated 25 November 2026'],
 ['Tranco source','https://tranco-list.eu/list/947P2'],
 ['Tracker source','Disconnect services.json, archived 26 Nov 2026'],
];
visits.getRange('A20:B28').values=settings;
visits.getRange('A30').values=[['Disconnect: https://github.com/disconnectme/disconnect-tracking-protection (CC BY-NC-SA 4.0).']];
visits.getRange('A31').values=[['Categories: Advertising, Analytics, Social, FingerprintingInvasive, FingerprintingGeneral.']];
visits.getRange('A32').values=[['Matches use exact hosts and subdomains, counted once per request. No entity exceptions or URL-path rules.']];
visits.getRange('A33').values=[['The ten sites form a convenience sample. These are one-visit observations, not general popularity effects.']];
visits.freezePanes.freezeRows(6);
wb.recalculate();
for(let i=0;i<networkMetrics.length;i++) {
  const metric=networkMetrics[i][2];
  const actual=network.getRange(`B${22+i}:C${22+i}`).values[0];
  ['daily_use','tranco_comparison'].forEach((g,j)=>{
    const expected=stats.find(s=>s.group===g&&s.metric===metric).median;
    if(actual[j]!==expected) throw new Error(`Median mismatch ${g} ${metric}: ${actual[j]} != ${expected}`);
  });
}
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!',options:{useRegex:true,maxResults:10},maxChars:1000});
console.log(errors.ndjson);
for(const sheet of [network,cookies,visits]) {
  const preview=await wb.render({sheetName:sheet.name,range:sheet===visits?'A1:F34':sheet===network?'A1:K32':'A1:I31',scale:1,format:'png'});
  await fs.writeFile(new URL(`${sheet.name.toLowerCase()}_preview.png`,import.meta.url),new Uint8Array(await preview.arrayBuffer()));
}
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(new URL('mission2.xlsx',base).pathname);
console.log('Workbook exported; medians verified against independent Python calculations.');
