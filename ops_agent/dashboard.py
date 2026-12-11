"""Static, self-contained HTML dashboard builder (no network, no API calls)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def _load(path: Path):
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _glob(d: Path):
    return [x for x in (_load(p) for p in sorted(d.glob("*.json"))) if isinstance(x, dict)]


def build_dashboard(root: Path) -> Path:
    root = Path(root)
    deploys = (_load(root / "deploys" / "recent.json") or {}).get("deploys", [])
    data = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "triage": _glob(root / "reports" / "triage"),
        "compliance": _glob(root / "reports" / "compliance"),
        "issues": _glob(root / "issues"),
        "deploys": deploys if isinstance(deploys, list) else [],
    }
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = TEMPLATE.replace("__DATA__", blob)
    out = root / "reports" / "dashboard.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Always-On Ops Agent</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#1b1f24;--mut:#5f6b7a;--bd:#dde2e8;--acc:#2563eb;--p0:#b91c1c;--p1:#ea580c;--p2:#ca8a04;--p3:#2f855a;--ok:#16a34a;--bad:#dc2626;--warn:#d97706;--bar:#e5e9ef}
@media (prefers-color-scheme:dark){:root{--bg:#0f1317;--card:#181e25;--fg:#e6eaef;--mut:#93a0b0;--bd:#2a3340;--acc:#60a5fa;--p0:#ef4444;--p1:#fb923c;--p2:#facc15;--p3:#4ade80;--ok:#4ade80;--bad:#f87171;--warn:#fbbf24;--bar:#2a3340}}
*{box-sizing:border-box}
html,body{margin:0;overflow-x:hidden}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;padding:16px;max-width:1100px;margin:0 auto}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:16px}
h1{font-size:22px;margin:0}h2{font-size:17px;margin:24px 0 10px}
.mut{color:var(--mut);font-size:13px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
.card,.kpi{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px}
.kpi b{display:block;font-size:28px}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0 0}
nav button{background:var(--card);color:var(--fg);border:1px solid var(--bd);border-radius:8px;padding:8px 14px;cursor:pointer;font:inherit}
nav button[aria-selected=true]{background:var(--acc);color:#fff;border-color:var(--acc)}
section[hidden]{display:none}
.badge{display:inline-block;border-radius:6px;padding:1px 8px;font-size:12px;font-weight:700;color:#fff;margin-right:6px}
.P0{background:var(--p0)}.P1{background:var(--p1)}.P2{background:var(--p2);color:#111}.P3{background:var(--p3);color:#111}.PX{background:var(--mut)}
.rb{background:var(--bad)}.norb{background:var(--mut)}
.inc{margin-bottom:12px}
.inc>button{all:unset;display:block;width:100%;cursor:pointer}
.inc .t{font-weight:600;overflow-wrap:anywhere}
.det{margin-top:10px;border-top:1px solid var(--bd);padding-top:10px;overflow-wrap:anywhere}
.det h4{margin:10px 0 4px;font-size:13px;color:var(--mut);text-transform:uppercase}
.bar{height:8px;background:var(--bar);border-radius:4px;overflow:hidden;min-width:80px}
.bar i{display:block;height:100%;background:var(--acc)}
.chip{display:inline-block;background:var(--bar);border-radius:99px;padding:1px 10px;margin:2px 4px 2px 0;font-size:12px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.tl{border-left:2px solid var(--bd);margin-left:6px;padding-left:16px}
.dep{position:relative;margin-bottom:14px}
.dep:before{content:"";position:absolute;left:-23px;top:6px;width:12px;height:12px;border-radius:50%;background:var(--acc);border:2px solid var(--bg)}
.dep.hit:before{background:var(--bad)}
.mx{overflow-x:auto;border:1px solid var(--bd);border-radius:10px;background:var(--card)}
table{border-collapse:collapse;width:100%}
th,td{padding:8px 10px;border-bottom:1px solid var(--bd);text-align:center;font-size:14px}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--card)}
td[title]{cursor:help}
.risk{display:grid;grid-template-columns:minmax(120px,220px) 1fr 50px;gap:10px;align-items:center;margin:8px 0}
.risk .bar{height:12px}
</style></head><body>
<header><h1>Always-On Ops Agent</h1><span class="mut" id="gen"></span></header>
<div class="kpis" id="kpis"></div>
<nav role="tablist" id="tabs"></nav>
<section id="s-inc"><h2>Incident triage</h2><div id="incs"></div></section>
<section id="s-dep" hidden><h2>Deploy timeline</h2><div class="tl" id="tl"></div></section>
<section id="s-cmp" hidden><h2>Compliance</h2><div class="mx" id="mx"></div><h2>Risk scores</h2><div id="risk"></div></section>
<script type="application/json" id="data">__DATA__</script>
<script>
(function(){
var D=JSON.parse(document.getElementById('data').textContent);
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=String(x);return e}
function arr(v){if(v==null||v==='')return[];if(Array.isArray(v))return v;if(typeof v==='string')return v.split(/\n+/).map(function(s){return s.replace(/^\s*(?:[-*]|\d+[.)])\s*/,'')}).filter(Boolean);return[v]}
function str(v){return v==null?'':(typeof v==='string'?v:(typeof v==='object'?JSON.stringify(v):String(v)))}
var SEV={P0:0,P1:1,P2:2,P3:3};
function sevc(s){return SEV.hasOwnProperty(s)?s:'PX'}
var issues={};D.issues.forEach(function(i){issues[i.id]=i});
var tri=D.triage.slice().sort(function(a,b){var x=SEV[a.severity],y=SEV[b.severity];return (x==null?9:x)-(y==null?9:y)});
function top(t){var d=arr(t.suspected_deploys).filter(function(x){return x&&typeof x==='object'});d.sort(function(a,b){return (b.confidence||0)-(a.confidence||0)});return d[0]}
document.getElementById('gen').textContent='Generated '+D.generated;
// KPIs
var nonc=D.compliance.filter(function(c){return c.overall!=='compliant'&&(c.findings||[]).some(function(f){return f.status!=='compliant'})}).length;
var rs=D.compliance.map(function(c){return Number(c.risk_score)}).filter(function(n){return !isNaN(n)});
var avg=rs.length?(rs.reduce(function(a,b){return a+b},0)/rs.length).toFixed(1):'-';
var open=D.issues.filter(function(i){return !i.status||i.status==='open'}).length||tri.length;
[['Open incidents',open],['P0 incidents',tri.filter(function(t){return t.severity==='P0'}).length],['Contracts non-compliant',nonc],['Avg risk (0-10)',avg]].forEach(function(k){var d=el('div','kpi');d.appendChild(el('b',0,k[1]));d.appendChild(el('span','mut',k[0]));document.getElementById('kpis').appendChild(d)});
// tabs
var secs=[['Incident triage','s-inc'],['Deploy timeline','s-dep'],['Compliance','s-cmp']];
secs.forEach(function(s,i){var b=el('button',0,s[0]);b.setAttribute('role','tab');b.setAttribute('aria-selected',i==0);b.onclick=function(){secs.forEach(function(x,j){document.getElementById(x[1]).hidden=j!=i});Array.prototype.forEach.call(document.querySelectorAll('nav button'),function(n,j){n.setAttribute('aria-selected',j==i)})};document.getElementById('tabs').appendChild(b)});
function conf(c){var w=el('div','row');var b=el('div','bar');b.style.width='120px';var i=el('i');i.style.width=Math.max(0,Math.min(1,Number(c)||0))*100+'%';b.appendChild(i);w.appendChild(b);w.appendChild(el('span','mut',Math.round((Number(c)||0)*100)+'%'));return w}
// incidents
var incs=document.getElementById('incs');
if(!tri.length)incs.appendChild(el('p','mut','No triage reports.'));
tri.forEach(function(t){
 var is=issues[t.issue_id]||{};var c=el('div','card inc');var h=el('button');h.setAttribute('aria-expanded','false');
 var r=el('div','row');r.appendChild(el('span','badge '+sevc(t.severity),t.severity||'?'));r.appendChild(el('span','mut',t.issue_id));if(t.status==='failed')r.appendChild(el('span','badge rb','FAILED'));if(t.status==='dry_run')r.appendChild(el('span','badge norb','DRY-RUN'));
 r.appendChild(el('span','badge '+(t.rollback_recommended?'rb':'norb'),t.rollback_recommended?'ROLLBACK':'no rollback'));h.appendChild(r);
 h.appendChild(el('div','t',is.title||t.issue_id));h.appendChild(el('div','mut',str(t.summary)));
 var tp=top(t);if(tp){var l=el('div','row');l.appendChild(el('span','mut','Top suspect: '+str(tp.service)+' '+str(tp.version)));l.appendChild(conf(tp.confidence));h.appendChild(l)}
 var d=el('div','det');d.hidden=true;
 function sec(n,v){if(!v)return;d.appendChild(el('h4',0,n));d.appendChild(typeof v==='string'?el('div',0,v):v)}
 sec('Runbook',str(t.runbook));sec('Root cause',str(t.root_cause));
 var fx=arr(t.recommended_fix);if(fx.length){var ol=el('ol');fx.forEach(function(f){ol.appendChild(el('li',0,str(f)))});sec('Recommended fix',ol)}
 var sd=arr(t.suspected_deploys).filter(function(x){return x&&typeof x==='object'});if(sd.length){var w=el('div');sd.forEach(function(x){var p=el('div');p.appendChild(el('b',0,str(x.service)+' '+str(x.version)));p.appendChild(conf(x.confidence));p.appendChild(el('div','mut',str(x.rationale)));p.style.marginBottom='8px';w.appendChild(p)});sec('Suspected deploys',w)}
 var nf=arr(t.notify);if(nf.length){var w2=el('div');nf.forEach(function(n){w2.appendChild(el('span','chip',str(n)))});sec('Notify',w2)}
 c.appendChild(h);c.appendChild(d);
 h.onclick=function(){d.hidden=!d.hidden;h.setAttribute('aria-expanded',!d.hidden)};
 incs.appendChild(c)});
// timeline
var blame={};tri.forEach(function(t){arr(t.suspected_deploys).forEach(function(x){if(x&&x.service){var k=x.service+'@'+x.version;(blame[k]=blame[k]||[]).push({id:t.issue_id,c:x.confidence})}})});
var dl=D.deploys.slice().sort(function(a,b){return str(b.deployed_at).localeCompare(str(a.deployed_at))});
var tl=document.getElementById('tl');
dl.forEach(function(d){var k=d.service+'@'+d.version,bl=blame[k]||[];var e=el('div','dep'+(bl.length?' hit':''));
 var r=el('div','row');r.appendChild(el('b',0,str(d.service)+' '+str(d.version)));r.appendChild(el('span','mut',str(d.deployed_at)));
 if(d.rollback_available)r.appendChild(el('span','chip','rollback available'));e.appendChild(r);
 e.appendChild(el('div',0,str(d.summary)));
 bl.forEach(function(b){var a=el('a','chip','blamed by '+b.id+(b.c!=null?' ('+Math.round(b.c*100)+'%)':''));a.href='#';a.style.color='var(--bad)';a.onclick=function(ev){ev.preventDefault();document.querySelector('nav button').click();var i=tri.findIndex(function(t){return t.issue_id===b.id});var card=incs.children[i];if(card){card.querySelector('button').click();card.scrollIntoView({behavior:'smooth'})}};e.appendChild(a)});
 tl.appendChild(e)});
if(!dl.length)tl.appendChild(el('p','mut','No deploys.'));
// compliance
var cs=D.compliance,rules=[];cs.forEach(function(c){(c.findings||[]).forEach(function(f){if(rules.indexOf(f.rule)<0)rules.push(f.rule)})});
var tb=el('table'),hr=el('tr');hr.appendChild(el('th',0,'Rule'));cs.forEach(function(c){var th=el('th',0,str(c.vendor||c.contract));th.title=str(c.contract);hr.appendChild(th)});tb.appendChild(hr);
var IC={compliant:'\u2705',violation:'\u274C',needs_review:'\u26A0\uFE0F'};
rules.forEach(function(r){var tr=el('tr');tr.appendChild(el('td',0,r));cs.forEach(function(c){var f=(c.findings||[]).filter(function(x){return x.rule===r})[0];var td=el('td',0,f?(IC[f.status]||'?'):'-');if(f){td.title=str(f.status)+': '+str(f.explanation)+(f.evidence?'\n\nEvidence: '+str(f.evidence):'')}tr.appendChild(td)});tb.appendChild(tr)});
document.getElementById('mx').appendChild(tb);
cs.forEach(function(c){var s=Number(c.risk_score)||0;var r=el('div','risk');r.appendChild(el('span',0,str(c.vendor||c.contract)));var b=el('div','bar'),i=el('i');i.style.width=Math.min(10,s)*10+'%';i.style.background=s>=7?'var(--bad)':s>=4?'var(--warn)':'var(--ok)';b.appendChild(i);r.appendChild(b);r.appendChild(el('b',0,s+'/10'));document.getElementById('risk').appendChild(r)});
})();
</script></body></html>
"""
