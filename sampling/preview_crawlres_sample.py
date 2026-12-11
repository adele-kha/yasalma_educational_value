"""Build an offline HTML preview of the saved 40-record diagnostic subset."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir',type=Path,default=ROOT/'crawlres_sample_10k')
    args = parser.parse_args()
    rows = json.loads((args.dataset_dir/'diagnostic_review.json').read_text())
    summary = json.loads((args.dataset_dir/'summary.json').read_text())
    payload = json.dumps(dict(rows=rows,counts=summary['pool_counts']),ensure_ascii=False).replace('<','\\u003c')
    html = '''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>crawl-res 10k sample preview</title>
<style>
body{font:16px/1.55 system-ui,sans-serif;max-width:1060px;margin:35px auto;padding:0 20px;color:#182332;background:#f5f7fa}
h1{margin-bottom:8px} .note{color:#526174} .controls{position:sticky;top:0;background:#f5f7fa;padding:15px 0;display:flex;gap:12px;flex-wrap:wrap}
select,input{font:inherit;padding:9px;border:1px solid #b8c4d2;border-radius:6px} input{flex:1;min-width:220px}
article{background:white;border:1px solid #d6dee8;border-radius:9px;margin:18px 0;padding:20px;overflow-wrap:anywhere}
.badge{background:#eaf0fa;border-radius:5px;padding:4px 8px;font-size:14px} h2{font-size:19px} a{color:#1959a0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.65 ui-monospace,monospace;background:#f8fafc;padding:15px;border-radius:5px}
summary{cursor:pointer;font-weight:600;padding:8px 0}dl{display:grid;grid-template-columns:180px 1fr;gap:6px}dt{color:#526174}dd{margin:0}
</style>
<h1>crawl-res 10k sample preview</h1>
<p id="counts"></p>
<p class="note">40 saved diagnostic records: 10 per pool, drawn from the final 10,000-document sample.
These examples are a diagnostic subset, not representative estimates of the corpus. Pools are heuristic sampling intents, not educational labels.
Full source texts are retained below; headings and links inside the source Markdown are displayed as literal text.</p>
<div class="controls"><select id="pool" aria-label="Sampling pool"><option value="">All pools</option></select>
<input id="search" type="search" aria-label="Search preview" placeholder="Search domain, URL, ID or full text"></div>
<p id="result" class="note" aria-live="polite"></p><main id="cards"></main>
<script id="data" type="application/json">PAYLOAD</script>
<script>
const data=JSON.parse(document.getElementById('data').textContent);
const pool=document.getElementById('pool'),search=document.getElementById('search');
document.getElementById('counts').textContent=Object.entries(data.counts).map(([k,v])=>`${k}: ${v.toLocaleString()}`).join(' · ');
for(const key of Object.keys(data.counts)){const option=document.createElement('option');option.value=key;option.textContent=key;pool.append(option);}
function node(tag,text,parent){const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;}
function draw(){
 const q=search.value.toLocaleLowerCase();
 const rows=data.rows.filter(r=>(!pool.value||r.sampling_pool===pool.value)&&(!q||JSON.stringify(r).toLocaleLowerCase().includes(q)));
 const cards=document.getElementById('cards');cards.replaceChildren();
 document.getElementById('result').textContent=`Showing ${rows.length} of ${data.rows.length} diagnostic records`;
 for(const r of rows){
  const card=node('article','',cards);node('span',r.sampling_pool,card).className='badge';node('h2',r.title||r.domain||r.id,card);
  if(r.url){try{const u=new URL(r.url);if(['http:','https:'].includes(u.protocol)){const link=node('a',r.url,card);link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';}}catch{node('p',r.url,card);}}
  const info=node('dl','',card);
  for(const [key,value] of Object.entries({'ID':r.id,'Source':r.source,'Length':`${r.normalized_length} normalized characters (${r.length_bin})`,'Rule':r.sampling_rule,'Reasons':r.sampling_reasons.join(', '),'Heuristic scores':`high ${r.high_candidate_score} / none ${r.none_candidate_score}`,'Source locator':r.source_locator})){node('dt',key,info);node('dd',String(value??''),info);}
  const full=node('details','',card);node('summary',`Full text — ${r.text.length.toLocaleString()} characters (untruncated)`,full);node('pre',r.text,full);
  const metadata=node('details','',card);node('summary','All saved columns',metadata);node('pre',JSON.stringify(r,null,2),metadata);
 }
}
pool.addEventListener('change',draw);search.addEventListener('input',draw);draw();
</script></html>'''.replace('PAYLOAD',payload)
    destination=args.dataset_dir/'preview.html'
    destination.write_text(html)
    print(f'Saved {destination}: {len(rows)} records with full texts and metadata')


if __name__=='__main__':
    main()
