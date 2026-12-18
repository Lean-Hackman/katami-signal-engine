const $=s=>document.querySelector(s);
const number=n=>new Intl.NumberFormat('en-US').format(n);
const money=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',notation:n>=1e6?'compact':'standard',maximumFractionDigits:0}).format(n);
$('#edition-date').textContent=new Date().toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}).toUpperCase();
$('#year').textContent=new Date().getFullYear();
document.querySelector('[data-nav="feed"]')?.classList.add('active');
async function get(path){const r=await fetch(path,{signal:AbortSignal.timeout(15000)});if(!r.ok)throw Error('Unavailable');return r.json();}
async function load(){
  const [metrics,sec]=await Promise.all([get('/api/metrics'),get('/api/filings/stats')]);
  const sources=Object.values(metrics.sources),total=sources.reduce((n,s)=>n+s.total_ingested,0),skipped=sources.reduce((n,s)=>n+s.gated_out_zero_cost,0);
  $('#metric-total').textContent=number(total);$('#metric-value').textContent=money(sec.purchase_value);$('#metric-policy').textContent=number(metrics.sources.federal_register.total_ingested);$('#metric-filtered').textContent=total?Math.round(skipped/total*100)+'%':'—';
  $('#data-status').textContent='PUBLIC ARCHIVES / SEC INTELLIGENCE + POLICY WATCH';
}
load().catch(()=>{$('#data-status').textContent='ARCHIVE STATUS UNAVAILABLE / RESEARCH SECTIONS REMAIN ACCESSIBLE';});
