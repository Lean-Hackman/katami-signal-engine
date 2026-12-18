const $ = s => document.querySelector(s);
const escape = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => new Intl.NumberFormat('en-US', {style:'currency',currency:'USD',maximumFractionDigits:0,notation:value >= 1e6?'compact':'standard'}).format(value);
const count = n => new Intl.NumberFormat('en-US').format(n);
const purchases = d => (d.payload_json.transactions || []).filter(t => t.code === 'P' && t.acquired_disposed === 'A');
const value = d => purchases(d).reduce((a,t) => a+t.value,0);
const date = s => {const d = new Date(s); return Number.isNaN(+d) ? 'Date unavailable' : d.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});};
const safeUrl = s => {try{const u=new URL(s);return u.protocol==='https:' && ['www.sec.gov','www.federalregister.gov'].includes(u.hostname)?u.href:'#';}catch{return '#';}};
let records=[], metrics=null, demo=false, filter='all', route='', offset=0, hasMore=false;
const pathname = location.pathname.replace(/\/$/,'');
const segments=pathname.split('/').filter(Boolean);
const architecture=pathname==='/architecture';
if(segments[0]==='filings'){route='/filings'+(segments[1]?'/'+encodeURIComponent(segments[1]):'');filter='sec';}
if(segments[0]==='policy'){route='/policy'+(segments[1]?'/'+encodeURIComponent(segments[1]):'');filter='federal_register';}
document.body.dataset.view=route||architecture?'research':'home';
document.querySelector(`[data-nav="${architecture?'architecture':filter==='sec'?'sec':filter==='federal_register'?'policy':'feed'}"]`)?.classList.add('active');
$('#edition-date').textContent=new Date().toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}).toUpperCase();
$('#year').textContent=new Date().getFullYear();
if(route) $('#feed-title').textContent=segments[1]?(filter==='sec'?segments[1].toUpperCase()+' · Insider activity':segments[1].replaceAll('-',' ')+' · Policy watch'):(filter==='sec'?'Insider activity':'Policy watch');
document.title=(architecture?'Architecture':segments[1]?decodeURIComponent(segments[1]):filter==='sec'?'Insider activity':filter==='federal_register'?'Policy watch':'Public data. Clearer signals.')+' — Katami Signal';

function status(message,live=false){$('#data-status').innerHTML=`<i class="status-dot ${live?'live':''}"></i>${escape(message)}`;}
function updateMetrics(){
  const sources=metrics?.sources;
  const total=sources?Object.values(sources).reduce((a,s)=>a+s.total_ingested,0):records.length;
  const skipped=sources?Object.values(sources).reduce((a,s)=>a+s.gated_out_zero_cost,0):records.filter(r=>r.status==='skipped').length;
  $('#metric-total').textContent=count(total);
  $('#metric-value').textContent=money(records.reduce((a,r)=>a+value(r),0));
  $('#metric-policy').textContent=count(sources?.federal_register?.total_ingested??records.filter(r=>r.source_type==='federal_register').length);
  $('#metric-filtered').textContent=total?Math.round(skipped/total*100)+'%':'—';
}
function card(d){
  const p=d.payload_json,sec=d.source_type==='sec',trades=purchases(d),total=value(d),enriched=d.status==='enriched'&&p.enrichment;
  const title=sec?`<a href="/filings/${encodeURIComponent(d.ticker||'')}" aria-label="Explore ${escape(d.ticker)} filings">${escape(d.ticker||'SEC')}</a> <span>· ${escape(p.company||d.title)}</span>`:escape(d.title);
  const description=enriched?p.enrichment.summary:sec?`${(p.owners||[]).join(', ')||'Reporting owner'} reported ${trades.length?'purchases of '+count(trades.reduce((a,t)=>a+t.shares,0))+' shares':'non-purchase transactions'}. ${p.scheduled_plan?'A 10b5-1 plan is disclosed. ':''}${d.gate_reason||'Meets the purchase threshold; context is pending.'}`:p.abstract||'Open the original document to read the full rule.';
  const type=sec?(trades.length?'PURCHASE':'TRANSACTION'):(p.document_type||'POLICY').toUpperCase();
  const details=sec?`<div class="trade-stats"><div><span>PURCHASE VALUE</span><strong>${money(total)}</strong></div><div><span>SHARES PURCHASED</span><strong>${count(trades.reduce((a,t)=>a+t.shares,0))}</strong></div><div><span>PLAN DISCLOSED</span><strong>${p.scheduled_plan?'Yes':'Not indicated'}</strong></div></div>`:'';
  return `<article class="signal-card ${sec?'':'policy'}"><div class="card-top"><span class="source-label">${sec?'SEC FORM '+escape(p.form_type||'4'):'FEDERAL REGISTER'}</span><span class="signal-type">${escape(type)}</span><span class="card-date">${demo?'ILLUSTRATIVE':date(d.published_at)}</span></div><h3 class="card-title">${title}</h3><p class="card-description">${escape(description.slice(0,330))}${description.length>330?'…':''}</p>${details}<div class="card-bottom"><span>${demo?'Sample record':enriched?'✓ Quote verified · AI context':'◇ Source facts · No AI note'}</span>${!sec&&d.agency?`<a href="/policy/${encodeURIComponent(d.agency)}">${escape((p.agencies||[])[0]||d.agency)} ↗</a>`:''}<button data-detail="${escape(d.external_id)}">Inspect evidence ↗</button></div></article>`;
}
function render(){
  const term=$('#search').value.toLowerCase().trim();
  let shown=records.filter(d=>(filter==='all'||d.source_type===filter)&&(!term||JSON.stringify([d.title,d.ticker,d.agency,d.payload_json]).toLowerCase().includes(term)));
  shown.sort($('#sort').value==='value'?(a,b)=>value(b)-value(a):(a,b)=>b.published_at.localeCompare(a.published_at));
  $('#count-all').textContent=records.length;
  $('#result-count').textContent=`${shown.length} ${demo?'illustrative':'loaded'} records${term?' matching “'+$('#search').value+'”':''}`;
  $('#feed').innerHTML=shown.length?shown.map(card).join(''):'<div class="empty">No records match this view.<br>Try another search or source filter.</div>';
  document.querySelectorAll('[data-filter]').forEach(b=>{b.classList.toggle('selected',b.dataset.filter===filter);b.setAttribute('aria-pressed',String(b.dataset.filter===filter));});
  $('#load-more').hidden=!hasMore||demo;
  updateMetrics();
}
function renderArchitecture(){
  $('#research-layout').hidden=true;
  const el=$('#architecture');el.hidden=false;
  const stages=[['01 / INGEST','Read the record','SEC ownership XML and Federal Register JSON, deduplicated by source identifier.'],['02 / FILTER','Keep the evidence','All records are retained. Purchase thresholds and document types determine the enrichment queue.'],['03 / ENRICH','Add bounded context','A noninteractive Codex worker returns schema-validated JSON. Verbatim quotes are checked before publishing.'],['04 / SERVE','Read once. Cache often.','A read-only API serves stored results with a five-minute edge cache. Visitors never invoke a model.']];
  const rows=Object.entries(metrics?.sources||{}).map(([source,s])=>`<tr><td>${source==='sec'?'SEC EDGAR':'Federal Register'}</td><td>${count(s.total_ingested)}</td><td>${count(s.gated_out_zero_cost)}</td><td>${count(s.llm_enriched)}</td><td>${count(s.schema_or_quote_failures)}</td><td>${count(s.pending)}</td></tr>`).join('');
  el.innerHTML=`<div class="architecture-content"><div class="eyebrow">THE ENGINE, EXPLAINED</div><h2>A small pipeline. An inspectable record.</h2><p>Ingest once, enrich once, serve many. Financial facts are parsed from public documents. AI context is optional and separate from the source. ${demo?'You are viewing illustrative records; no production metrics are shown.':''}</p><div class="pipeline">${stages.map(([n,t,p])=>`<article><div class="eyebrow">${n}</div><strong>${t}</strong><p>${p}</p></article>`).join('')}</div><h2>Processing ledger</h2><p>${metrics?'Actual database counts, including records excluded from enrichment.':'Connect the production database to populate this ledger.'}</p><div class="architecture-scroll"><table class="architecture-table"><thead><tr><th>SOURCE</th><th>INGESTED</th><th>FILTERED</th><th>ENRICHED</th><th>FAILED</th><th>PENDING</th></tr></thead><tbody>${rows||'<tr><td colspan="6">No production metrics available.</td></tr>'}</tbody></table></div><h2>Freshness & ingestion</h2><div class="run-list">${(metrics?.runs||[]).map(r=>`<p>${escape(r.source_type)} · ${escape(r.finished_at||r.started_at)} · ${r.error?'FAILED':r.finished_at?'Completed · '+r.inserted+' new records':'In progress'}</p>`).join('')||'<p>No ingestion runs recorded.</p>'}</div><h2>What the filters mean</h2><p>SEC enrichment prioritizes non-derivative purchases coded P and acquired A totaling at least $100,000 per filing. Scheduled plans are retained and labeled. This first version does not infer purchase clusters or policy exposure to a company. Amended filings are retained as separate records, so totals may include amendments and overlapping reporting owners.</p><p>Federal Register enrichment accepts Rules and Proposed Rules with an abstract of at least 80 characters. All other document types remain visible. Policy context is limited to the retrieved abstract. AI prioritization scores are subjective, and a quote match verifies text presence rather than the interpretation.</p><p>Account-based enrichment defaults to 3 attempts per run, 20 per UTC day, and 300 per month. The input cap is 16,000 characters with a 120-second timeout. Quotas bound invocations, not exact token spending. Enrichment is disabled until authentication is configured. Read caching is implemented; platform-level request rate limits still require deployment configuration.</p><p>Sources: <a href="https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data" target="_blank" rel="noopener noreferrer">SEC EDGAR ↗</a> · <a href="https://www.federalregister.gov/developers/documentation/api/v1" target="_blank" rel="noopener noreferrer">Federal Register API ↗</a></p></div>`;
}
async function request(url){const response=await fetch(url,{signal:AbortSignal.timeout(15000)});if(!response.ok)throw Error('Data unavailable');return response.json();}
async function load(more=false){
  $('#refresh').disabled=true;
  try{
    const next=more?offset+40:0;
    const data=await request('/api'+(route||'/feed')+'?limit=40&offset='+next);
    if(!data.documents.length&&!more&&!route&&!architecture)throw Error('Empty database');
    records=more?[...records,...data.documents]:data.documents;offset=next;hasMore=data.documents.length===40;demo=false;
    try{metrics=await request('/api/metrics');}catch{metrics=null;}
    const success=metrics?.runs?.find(r=>r.finished_at&&!r.error);
    const latestRuns=Object.values(Object.fromEntries([...(metrics?.runs||[])].reverse().map(r=>[r.source_type,r])));
    const failed=latestRuns.some(r=>r.error);
    status(failed?'Some sources delayed · Showing stored records':success?'PUBLIC RECORDS / LAST SCAN '+date(success.finished_at).toUpperCase():'Stored public records · No successful scan recorded',!failed&&!!success);
  }catch{
    if(more){status('Could not load more records · Try again');return;}
    records=await request('/assets/sample.json');demo=true;metrics=null;hasMore=false;
    if(segments[1]) records=records.filter(d=>filter==='sec'?d.ticker===decodeURIComponent(segments[1]).toUpperCase():d.agency===decodeURIComponent(segments[1]));
    status('Preview mode · Illustrative records · Live data not connected');
  }finally{$('#refresh').disabled=false;}
  render();if(architecture)renderArchitecture();
}
document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{filter=b.dataset.filter;render();}));
$('#search').addEventListener('input',render);$('#sort').addEventListener('change',render);
$('#refresh').addEventListener('click',()=>load());$('#load-more').addEventListener('click',()=>load(true));
document.addEventListener('keydown',event=>{if(event.key==='/'&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)&&!$('#detail').open){event.preventDefault();$('#search').focus();}});
$('#feed').addEventListener('click',event=>{
  const button=event.target.closest('[data-detail]');if(!button)return;
  const d=records.find(r=>r.external_id===button.dataset.detail);if(!d)return;
  const p=d.payload_json,en=p.enrichment;
  $('#detail-body').innerHTML=`<div class="eyebrow">${demo?'ILLUSTRATIVE SAMPLE':escape(d.external_id)}</div><h2>${escape(d.title)}</h2><p>${escape(en?.summary||p.abstract||d.gate_reason||'Source facts are available; AI context is pending.')}</p>${en?`<div class="eyebrow">VERBATIM SOURCE QUOTE</div><blockquote>${escape(en.exact_quote)}</blockquote><p class="flags">AI prioritization: ${en.materiality_score}/100 · ${escape(en.risk_flags.join(' · ')||'No model flags')}</p>`:'<p>This record has no AI enrichment. No quote or model score is implied.</p>'}${d.source_type==='sec'?`<p>Reporting owners: ${escape((p.owners||[]).join(', '))}<br>Purchase value: ${money(value(d))}<br>10b5-1 plan: ${p.scheduled_plan?'Disclosed':'Not indicated'}</p>`:''}<p>${demo?'This example demonstrates the interface and is not an actual filing.':'Filed/published '+date(d.published_at)+'. Review the original record before drawing conclusions.'}</p><a class="detail-link" href="${safeUrl(d.source_url)}" target="_blank" rel="noopener noreferrer">${demo?'Visit source portal':'Open original source'} ↗</a>`;
  $('#detail').showModal();
});
$('#close-detail').addEventListener('click',()=>$('#detail').close());
$('#detail').addEventListener('click',e=>{if(e.target===$('#detail')){const r=$('#detail').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('#detail').close();}});
load().catch(()=>{status('Unable to load records · Please retry');$('#feed').innerHTML='<div class="empty">The feed is temporarily unavailable.</div>';});
