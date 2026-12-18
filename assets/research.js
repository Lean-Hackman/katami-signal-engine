const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=n=>new Intl.NumberFormat('en-US',{maximumFractionDigits:2}).format(n||0);
const money=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(n||0);
const date=s=>{const d=new Date(s);return !s||Number.isNaN(+d)?'Not provided':d.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});};
const safeUrl=s=>{try{const u=new URL(s);return u.protocol==='https:'&&['www.sec.gov','www.federalregister.gov'].includes(u.hostname)?u.href:'#';}catch{return '#';}};
const group=document.body.dataset.group,sec=group==='filings',base='/'+group;
const parts=location.pathname.replace(/\/$/,'').split('/').filter(Boolean).map(decodeURIComponent);
const page=parts[1]||'',identifier=parts[2]||'';
const directory=page===(sec?'companies':'agencies');
const detail=page==='documents';
const entity=page===(sec?'company':'agency')|| (!!page&&!['archive','purchases','sales','planned','rules','proposals','notices','companies','agencies','documents'].includes(page));
const entityId=identifier||(entity?page:'');
const params=new URLSearchParams(location.search);
const defaultKind=sec?({purchases:'purchases',sales:'sales',planned:'planned'}[page]||''):({rules:'Rule',proposals:'Proposed Rule',notices:'Notice'}[page]||'');
const kind=params.has('kind')?params.get('kind'):defaultKind;
let stats=null;
$('#year').textContent=new Date().getFullYear();
document.querySelector(`[data-nav="${sec?'sec':'policy'}"]`)?.classList.add('active');
document.querySelectorAll('.group-nav a').forEach(a=>{if(new URL(a.href).pathname===location.pathname.replace(/\/$/,''))a.setAttribute('aria-current','page');});
const titleMap=sec?{'':'SEC Intelligence',purchases:'Insider purchases',sales:'Reported sales',planned:'Scheduled-plan filings',companies:'Company directory',archive:'SEC filing archive'}:{'':'Policy Watch',rules:'Final rules',proposals:'Proposed rules',notices:'Agency notices',agencies:'Agency directory',archive:'Policy document archive'};
let heading=detail?'Document record':entity?(sec?entityId.toUpperCase():entityId.replaceAll('-',' ')):titleMap[page]||'Record archive';
$('#desk-title').textContent=heading;
$('#desk-description').textContent=detail?'The original filing, its reported facts, and any verified context.':directory?(sec?'Browse companies represented in the stored SEC archive.':'Browse agencies represented in the stored Federal Register archive.'):
  entity?(sec?'Reported ownership transactions for this company. Search its complete stored filing history.':'Rules, proposals, and notices associated with this agency in the stored archive.'):
  page==='archive'?'Search the full stored archive by keyword, type, and publication date.':sec?'Follow insider transactions and explore the companies behind the filings.':'Follow the regulatory record through final rules, proposals, and agency publications.';
$('#breadcrumb').innerHTML=`<a href="/">Katami</a><span>/</span><a href="${base}">${sec?'SEC Intelligence':'Policy Watch'}</a>${page?'<span>/</span><span>'+esc(heading)+'</span>':''}`;
document.title=heading+' — Katami Signal';
const shortcuts=sec?[
  ['/filings/purchases','01','Insider purchases','Reported purchases coded P.'],['/filings/companies','02','Company directory','Explore issuers and filing histories.'],['/filings/archive','03','Search the archive','Every retained ownership filing.']
]:[
  ['/policy/rules','01','Final rules','Published rules in the stored archive.'],['/policy/proposals','02','Proposed rules','Regulatory changes under consideration.'],['/policy/agencies','03','Agency directory','Explore the agencies behind the record.']
];
if(!page)$('#desk-shortcuts').innerHTML=shortcuts.map(([href,n,title,text])=>`<a href="${href}"><span class="eyebrow">${n} / EXPLORE</span><strong>${title} ↗</strong><p>${text}</p></a>`).join('');else $('#desk-shortcuts').hidden=true;
const kinds=sec?[['','All transactions'],['purchases','Purchases'],['sales','Sales'],['planned','Scheduled plans']]:[['','All document types'],['Rule','Final rules'],['Proposed Rule','Proposed rules'],['Notice','Notices'],['Presidential Document','Presidential documents']];
$('#kind').innerHTML=kinds.map(([v,label])=>`<option value="${v}">${label}</option>`).join('');
$('#kind').value=kind;$('#query').value=params.get('q')||'';$('#after').value=params.get('after')||'';$('#before').value=params.get('before')||'';$('#order').value=params.get('sort')||'newest';
$('#clear-search').href=entity?base+'/'+(sec?'company/':'agency/')+encodeURIComponent(entityId):directory?base+'/'+page:base+'/archive';
if(directory){
  document.body.classList.add('directory-view');
  document.querySelector('.query-field>span').textContent=sec?'SEARCH COMPANIES':'SEARCH AGENCIES';
  $('#query').placeholder=sec?'Ticker or company name…':'Agency name…';
  $('#archive-scope').textContent='ENTITIES REPRESENTED IN THE STORED ARCHIVE';
}
if(entity)$('#archive-scope').textContent=sec?'SEARCH COVERS THIS COMPANY’S STORED FILINGS':'SEARCH COVERS THIS AGENCY’S STORED DOCUMENTS';
if(entity)$('#desk-stats').hidden=true;
$('#archive-search').addEventListener('submit',event=>{
  event.preventDefault();const q=new URLSearchParams();
  for(const [key,val]of new FormData(event.currentTarget)){if(String(val).trim()&&(!directory||key==='q'))q.set(key,String(val).trim());}
  const path=directory||entity?location.pathname:base+'/archive';
  location.assign(path+(q.size?'?'+q:'') );
});
$('#first-page').addEventListener('click',()=>{const q=new URLSearchParams(location.search);q.delete('cursor');location.assign(location.pathname+(q.size?'?'+q:''));});
document.addEventListener('keydown',e=>{if(e.key==='/'&&!detail&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)){e.preventDefault();$('#query').focus();}});
async function request(path){const r=await fetch(path,{signal:AbortSignal.timeout(20000)});if(!r.ok){const error=new Error(r.status===404?'Document not found':'Archive temporarily unavailable');error.status=r.status;throw error;}return r.json();}
function recordUrl(d){return base+'/documents/'+encodeURIComponent(d.external_id);}
function entityUrl(d){const key=sec?d.ticker:d.agency;return key?base+'/'+(sec?'company/':'agency/')+encodeURIComponent(key):base;}
function card(d){
  const p=d.payload_json,en=d.status==='enriched'?p.enrichment:null;
  const owner=(p.owners||[]).join(', '),kind=sec?(d.purchase_value>0?'PURCHASE':d.sale_value>0?'SALE':'TRANSACTION'):p.document_type;
  const description=en?.summary||(sec?owner+' · '+(d.gate_reason||'Reported ownership activity.'):p.abstract)||'Read the original document for the source text.';
  const label=sec?(d.ticker||'SEC'):((p.agencies||[])[0]||d.agency||'Federal Register');
  return `<article class="archive-record"><div class="record-top"><span>${esc(sec?'FORM '+(p.form_type||'4'):'FEDERAL REGISTER')}</span><span class="record-kind">${esc(kind)}</span><time datetime="${esc(d.published_at)}">${date(d.published_at)}</time></div><h3><a href="${recordUrl(d)}">${esc(sec?(p.company||d.title):d.title)} <span>↗</span></a></h3><p>${esc(description.slice(0,270))}${description.length>270?'…':''}</p>${sec?`<div class="record-trades"><span>PURCHASES <b>${money(d.purchase_value)}</b></span><span>SALES <b>${money(d.sale_value)}</b></span><span>PLAN <b>${p.scheduled_plan?'Disclosed':'Not indicated'}</b></span></div>`:''}<div class="record-bottom"><a href="${entityUrl(d)}">${esc(label)} ↗</a><span>${en?'QUOTE VERIFIED / AI CONTEXT':'SOURCE FACTS'}</span><a href="${recordUrl(d)}">READ ${sec?'FILING':'DOCUMENT'} →</a></div></article>`;
}
function pagination(data){
  if(!page){
    $('#first-page').hidden=true;
    $('#page-summary').textContent=`${num(data.documents.length)} latest records / ${num(data.total)} stored`;
    $('#next-page').href=base+'/archive';$('#next-page').textContent='BROWSE ARCHIVE →';$('#next-page').hidden=false;
    return;
  }
  $('#first-page').hidden=!params.has('cursor');
  $('#page-summary').textContent=`${num(data.documents?.length??data.entities?.length)} on this page / ${num(data.total)} matching`;
  if(data.next_cursor){const next=new URLSearchParams(location.search);next.set('cursor',data.next_cursor);$('#next-page').href=location.pathname+'?'+next;$('#next-page').hidden=false;}else $('#next-page').hidden=true;
}
function renderStats(s){
  const items=sec?[['STORED FILINGS',num(s.records)],['COMPANIES',num(s.entities)],['REPORTED PURCHASES',money(s.purchase_value)],['EARLIEST STORED',date(s.earliest)]]:[['STORED DOCUMENTS',num(s.records)],['AGENCIES',num(s.entities)],['RULES + PROPOSALS',num((s.types||[]).filter(t=>['Rule','Proposed Rule'].includes(t.document_type)).reduce((n,t)=>n+t.count,0))],['EARLIEST STORED',date(s.earliest)]];
  $('#desk-stats').innerHTML=items.map(([label,value])=>`<article><span>${label}</span><strong>${value}</strong></article>`).join('');
  const run=s.latest_run;
  $('#desk-status').textContent=(run?.error?'SOURCE RETRIEVAL DELAYED / SHOWING STORED RECORDS':run?.finished_at?'LAST SOURCE RUN '+date(run.finished_at).toUpperCase():'NO COMPLETED SOURCE RUN')+' / COVERAGE IS THE STORED ARCHIVE, NOT ALL SOURCE HISTORY';
}
function renderDirectory(data){
  $('#archive-count').textContent=num(data.total)+' '+(sec?'companies':'agencies')+(params.get('q')?' matching your search':' in the archive');
  $('#archive-results').innerHTML=data.entities.length?`<div class="entity-grid">${data.entities.map(e=>`<a class="entity-card" href="${base}/${sec?'company':'agency'}/${encodeURIComponent(e.identifier)}"><span class="eyebrow">${sec?esc(e.identifier):'FEDERAL AGENCY'} ↗</span><h3>${esc(e.name||e.identifier)}</h3><div><span>${num(e.records)} records</span><span>Latest ${date(e.latest)}</span></div>${sec?'<p>Reported purchases '+money(e.purchase_value)+'</p>':''}</a>`).join('')}</div>`:'<div class="empty">No matching entities in the stored archive.</div>';
  pagination(data);
}
function renderDetail(d){
  const p=d.payload_json,en=d.status==='enriched'?p.enrichment:null;
  const title=sec?(p.company||d.title):d.title;
  $('#desk-title').textContent=sec?'Filing intelligence':'Policy document';
  $('#desk-description').textContent=d.external_id+' / '+date(d.published_at);
  document.title=title+' — Katami Signal';
  const transactionRows=(p.transactions||[]).map(t=>`<tr><td>${esc(t.date||'—')}</td><td>${esc(t.security||'—')}</td><td>${esc(t.code)} / ${esc(t.acquired_disposed)}</td><td>${num(t.shares)}</td><td>${money(t.price)}</td><td>${money(t.value)}</td><td>${esc(t.ownership||'—')}</td></tr>`).join('');
  const facts=sec?[['Issuer',p.company||'—'],['Ticker',d.ticker||'—'],['Reporting owners',(p.owners||[]).join(', ')||'—'],['Form',p.form_type||'4'],['10b5-1 plan',p.scheduled_plan?'Disclosed':'Not indicated']]:[['Agencies',(p.agencies||[]).join(', ')||'—'],['Document type',p.document_type||'—'],['Effective date',date(p.effective_on)],['Comments close',date(p.comments_close_on)]];
  $('#document-detail').innerHTML=`<div class="document-layout"><article><div class="eyebrow">${esc(sec?'SEC OWNERSHIP RECORD':'FEDERAL REGISTER DOCUMENT')}</div><h2>${esc(title)}</h2><p class="document-lead">${esc(en?.summary||p.abstract||(sec?'Ownership activity reported by '+(p.owners||[]).join(', ')+'.':'No abstract was provided. Consult the original document.'))}</p><a class="original-source" href="${safeUrl(d.source_url)}" target="_blank" rel="noopener noreferrer">OPEN ORIGINAL SOURCE ↗</a>${en?`<section class="evidence-section"><div class="eyebrow">VERBATIM SOURCE EVIDENCE</div><blockquote>${esc(en.exact_quote)}</blockquote><p class="note">AI context / quote verified against retrieved source text. Text presence does not establish that an interpretation is correct.</p>${en.risk_flags.length?'<p class="note">Flags: '+esc(en.risk_flags.join(' · '))+'</p>':''}</section>`:'<p class="note">SOURCE FACTS ONLY / This record has no published AI enrichment.</p>'}${sec?`<section class="transaction-section"><h3>Reported transactions</h3><p class="note">Non-derivative transactions. Codes: P purchase, S sale, A grant/award, M exercise, F tax withholding, G gift. Values reflect reported shares × price.</p><div class="transaction-scroll"><table><thead><tr><th>DATE</th><th>SECURITY</th><th>CODE / A-D</th><th>SHARES</th><th>PRICE</th><th>VALUE</th><th>D/I</th></tr></thead><tbody>${transactionRows||'<tr><td colspan="7">No non-derivative transactions recorded.</td></tr>'}</tbody></table></div></section>${p.footnotes?'<section class="footnotes"><h3>Filing footnotes</h3><p>'+esc(p.footnotes)+'</p></section>':''}`:''}</article><aside class="document-facts"><div class="eyebrow">RECORD DETAILS</div><dl><div><dt>Published / filed</dt><dd>${date(d.published_at)}</dd></div><div><dt>Source identifier</dt><dd>${esc(d.external_id)}</dd></div>${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}<div><dt>Context status</dt><dd>${en?'Enriched · quote verified':esc(d.status)}</dd></div></dl><a href="${entityUrl(d)}">MORE FROM THIS ${sec?'COMPANY':'AGENCY'} →</a><a href="${base}/archive">BACK TO THE ARCHIVE →</a></aside></div>`;
}
function renderConnections(items){
  const section=document.createElement('section');section.className='filing-connections';
  section.innerHTML=`<div class="eyebrow">CROSS-FILING RESEARCH / LAST 30 CALENDAR DAYS</div><h2>Connections in the record</h2><p class="note">Computed from stored filings. AI interpretation is labeled separately; related timing does not establish coordination.</p>`;
  section.innerHTML+=items.length?items.map(c=>{const f=c.facts_json,a=c.status==='enriched'?c.analysis_json:null;return `<article class="connection-card"><div class="record-top"><span>${f.kind==='cluster_buying'?'CLUSTER BUYING':'REPEATED BUYING'}</span><span>${a?'AI CONTEXT / QUOTE VERIFIED':'COMPUTED FACTS'}</span></div><h3>${esc(f.owners.join(' · '))}</h3><p>${num(f.distinct_buyers)} distinct reporting owner${f.distinct_buyers===1?'':'s'} · ${money(f.total_value)} reported purchases · ${date(f.start)}–${date(f.end)}</p><p class="note">${f.calendar_days}-calendar-day detection window. Observed filing coverage: ${date(f.observed_filing_from)}–${date(f.observed_filing_through)}.</p>${a?`<div class="connection-analysis"><span class="eyebrow">AI INTERPRETATION</span><p>${esc(a.summary)}</p><blockquote>${esc(a.exact_quote)}</blockquote><a href="/filings/documents/${encodeURIComponent(a.quote_filing)}">QUOTE SOURCE ↗</a>${a.risk_flags.length?'<p class="note">'+esc(a.risk_flags.join(' · '))+'</p>':''}</div>`:''}<div class="connection-evidence">${f.evidence.map(e=>`<a href="/filings/documents/${encodeURIComponent(e.external_id)}">${esc(e.external_id)} / filed ${date(e.filed_at)} ↗</a>`).join('')}</div><p class="note">${esc(f.limitations)}</p></article>`;}).join(''):'<p class="empty">No qualifying cross-filing patterns in the current scan. This does not establish an absence of insider activity.</p>';
  $('#desk-content').before(section);
}
async function load(){
  if(detail){
    $('#desk-content').hidden=true;$('#desk-stats').hidden=true;$('#desk-shortcuts').hidden=true;$('#document-detail').hidden=false;
    const data=await request('/api'+base+'/documents/'+encodeURIComponent(identifier));
    $('#desk-status').textContent='ORIGINAL SOURCE / '+data.document.external_id;
    renderDetail(data.document);return;
  }
  const q=new URLSearchParams();q.set('limit',!page?'6':'20');
  for(const key of ['q','after','before','sort','cursor'])if(params.get(key))q.set(key,params.get(key));
  if(kind&&!directory)q.set('kind',kind);
  let endpoint='/api'+base;
  if(directory)endpoint+='/directory';
  else if(entity)endpoint+='/'+(sec?'company/':'agency/')+encodeURIComponent(entityId);
  const [data,summary]=await Promise.all([request(endpoint+'?'+q),request('/api'+base+'/stats')]);
  stats=summary;renderStats(summary);
  if(entity&&data.documents.length){const first=data.documents[0];const name=sec?first.payload_json.company:(first.payload_json.agencies||[])[0];if(name){$('#desk-title').textContent=sec?entityId.toUpperCase()+' / '+name:name;document.title=name+' — Katami Signal';}}
  if(sec&&entity)renderConnections(data.connections||[]);
  if(directory)renderDirectory(data);
  else{
    $('#archive-count').textContent=!page?'Latest '+num(data.documents.length)+' of '+num(data.total)+' stored '+(sec?'filings':'policy documents'):num(data.total)+' matching '+(sec?'filings':'policy documents');
    $('#archive-results').innerHTML=data.documents.length?data.documents.map(card).join(''):'<div class="empty">No records match these filters in the stored archive.<br>Try another search or date range.</div>';
    pagination(data);
  }
}
load().catch(error=>{
  $('#desk-status').textContent=error.message.toUpperCase();
  const message=error.status===404?'This document is not in the stored archive.':'The archive could not be loaded. Please retry in a moment.';
  const target=detail?$('#document-detail'):$('#archive-results');
  target.innerHTML=`<div class="empty"><p>${esc(message)}</p><a href="${base}">Return to ${sec?'SEC Intelligence':'Policy Watch'} →</a></div>`;
  $('#archive-count').textContent='Records unavailable';
});
