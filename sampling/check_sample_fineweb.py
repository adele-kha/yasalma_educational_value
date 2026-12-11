"""Check every sampled document for global exact-text and same-URL FineWeb matches.

This is a direct-match audit, not an exhaustive near-text search.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'mapping'))
from pipeline import unpacked, write_json
from text_utils import canonical, url_key
import pyarrow as pa
import pyarrow.parquet as pq
from rapidfuzz.fuzz import ratio


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir',type=Path,default=ROOT/'crawlres_sample_10k')
    args=parser.parse_args();folder=args.dataset_dir;out=folder/'fineweb_check';out.mkdir(exist_ok=True)
    rows=pq.read_table(folder/'sample.parquet').to_pylist()
    db=sqlite3.connect(f'file:{ROOT}/mapping/data/fineweb.sqlite?mode=ro',uri=True)
    db.execute('PRAGMA cache_size=-262144')
    statuses=[];pairs=[];counts=defaultdict(Counter)
    for number,row in enumerate(rows,1):
        key=url_key(row.get('url'))
        exact=db.execute('SELECT key,id,url,partition FROM fw WHERE hash=? ORDER BY key',(row['normalized_text_sha256'],)).fetchall()
        url_rows=db.execute('SELECT key,id,url,partition FROM fw WHERE url_key=? ORDER BY key',(key,)).fetchall() if key else []
        chosen=None;similarity=None
        if exact:
            chosen=min(exact,key=lambda r:(url_key(r[2])!=key,r[3]!='retained',r[0]))
            status='exact_match';similarity=1.0
        elif url_rows:
            scored=[]
            # Sample normalized hashes already come from full Markdown parsing.
            from text_utils import visible_markdown
            visible=visible_markdown(row['text'])
            for candidate in url_rows:
                original=unpacked(db.execute('SELECT payload FROM fw WHERE key=?',(candidate[0],)).fetchone()[0])
                score=ratio(visible,canonical(original['text']))/100
                scored.append((score,candidate))
            similarity,chosen=min(scored,key=lambda x:(-x[0],x[1][0]))
            status='same_page'
        else:status='unresolved'
        counts[row['sampling_pool']][status]+=1
        statuses.append(dict(crawl_res_id=row.get('id'),source_locator=row['source_locator'],url=row.get('url'),
            domain=row['domain'],sampling_pool=row['sampling_pool'],check_status=status,
            exact_fineweb_candidates=len(exact),same_url_fineweb_candidates=len(url_rows),
            fineweb_id=chosen[1] if chosen else None,fineweb_url=chosen[2] if chosen else None,
            fineweb_locator=chosen[0] if chosen else None,fineweb_partition=chosen[3] if chosen else None,
            character_similarity=similarity))
        if chosen:
            original=unpacked(db.execute('SELECT payload FROM fw WHERE key=?',(chosen[0],)).fetchone()[0])
            pairs.append(dict(crawl_res_id=row.get('id'),crawl_res_url=row.get('url'),crawl_res_text=row['text'],
                source_locator=row['source_locator'],sampling_pool=row['sampling_pool'],
                fineweb_id=chosen[1],fineweb_url=chosen[2],fineweb_text=original['text'],fineweb_locator=chosen[0],
                fineweb_partition=chosen[3],match_label=status,character_similarity=similarity))
        if number%1000==0:print(f'Checked {number:,}/{len(rows):,}',flush=True)
    pq.write_table(pa.Table.from_pylist(statuses),out/'status.parquet',compression='zstd')
    if pairs:pq.write_table(pa.Table.from_pylist(pairs),out/'pairs.parquet',compression='zstd')
    summary=dict(sample_rows=len(rows),direct_matches=len(pairs),
        status_counts=dict(Counter(r['check_status'] for r in statuses)),
        pools={key:dict(value) for key,value in counts.items()},
        same_page_below_085=sum(r['check_status']=='same_page' and r['character_similarity']<.85 for r in statuses),
        source_sample_sha256=hashlib.sha256((folder/'sample.parquet').read_bytes()).hexdigest(),
        fineweb_partitions=dict(db.execute('SELECT partition,COUNT(*) FROM fw GROUP BY partition')),
        limitation='Unresolved means no exact normalized-text or same normalized-URL match in the pinned Tatar FineWeb index. Broader URL aliases and global near-text search were not performed; unresolved is not proof of absence.')
    write_json(out/'summary.json',summary)
    write_json(out/'unresolved.json',[r for r in statuses if r['check_status']=='unresolved'])
    lines=['# FineWeb coverage of the current 10k sample','',summary['limitation'],'',
        '| Sampling pool | Exact text | Same URL, changed text | Unresolved |','|---|---:|---:|---:|']
    lines += [f'| {pool} | {c["exact_match"]} | {c["same_page"]} | {c["unresolved"]} |' for pool,c in counts.items()]
    lines += ['',f'Directly recovered pairs: **{len(pairs):,}/{len(rows):,}**. Same-URL pairs below 0.85 character similarity: **{summary["same_page_below_085"]:,}**.','',
        '`pairs.parquet` preserves both full texts and native IDs/URLs. `status.parquet` covers every sampled row. The original sample and published dataset are unchanged.']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
