"""Full-outer Tatar FineWeb/crawl-res alignment; golden rows remain the test split.

No semantic models or new educational annotations. Full texts are streamed into
bounded export shards and removed locally only after verified remote upload.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi,HfFileSystem,CommitOperationAdd,CommitOperationCopy,CommitOperationDelete,hf_hub_download
from rapidfuzz.fuzz import ratio

from pipeline import BASE,ROOT,packed,unpacked,read_json,write_json
from text_utils import canonical,visible_markdown,digest,url_key
from search_remaining import url_aliases
from search_print_urls import identity as print_identity
sys.path.insert(0,str(ROOT/'sampling'))
from crawlres_features import LiteralGuard,dedup_url

LABELS=['exact_match','same_page','near_match','weak_match','not_found']


def db_open(path):
    db=sqlite3.connect(path,timeout=120)
    db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=NORMAL')
    db.execute('PRAGMA cache_size=-262144');db.execute('PRAGMA cache_spill=OFF')
    return db


def key_hash(text):return hashlib.blake2b(text.encode(),digest_size=12).digest()


def aliases(url):
    result=set(url_aliases(url));key=dedup_url(url)
    if key:result.add('dedup:'+key)
    return result


def words(normal,p,n):
    return sorted({w for w in normal.split() if len(w)>=p['rare_word_min_chars'] and not w.isdigit()},key=lambda w:(-len(w),w))[:n]


def prepare(p):
    cache=ROOT/p['cache_dir'];cache.mkdir(parents=True,exist_ok=True)
    source=read_json(BASE/'data/manifest.json')
    paths=[ROOT/'golden_crawlres_fineweb/golden.parquet',ROOT/'golden_crawlres_fineweb/candidates.parquet',
        BASE/'data/guard.json.zlib',BASE/'data/reference_candidate_audit.parquet',
        ROOT/'sampling/configs/crawlres_10k.json',ROOT/'sampling/crawlres_features.py',
        BASE/'text_utils.py',BASE/'search_remaining.py']
    manifest=dict(policy=p,repositories=source['repositories'],
        input_sha256={str(path.relative_to(ROOT)):digest_bytes(path) for path in paths},
        implementation_sha256=digest_bytes(Path(__file__)),
        fineweb_index_stat=dict(bytes=(BASE/'data/fineweb.sqlite').stat().st_size,
            mtime_ns=(BASE/'data/fineweb.sqlite').stat().st_mtime_ns))
    old=cache/'manifest.json'
    if old.exists() and read_json(old)!=manifest:raise ValueError('Full-mapping inputs/code/policy changed; use a new cache directory.')
    write_json(old,manifest)
    if not (cache/'guard.zlib').exists():
        state=unpacked((BASE/'data/guard.json.zlib').read_bytes())
        golden=pq.read_table(paths[0]).to_pylist();golden_ids={r['reference_id'] for r in golden}
        variants=[(ref,text) for ref,text in state['variants'] if ref in golden_ids]
        urls=set();ids=set()
        for url,refs in state['urls'].items():
            if golden_ids.intersection(refs):urls.add(url)
        for row in golden:
            variants.append((row['reference_id'],canonical(row['fineweb_text'])))
            urls.update(row['fineweb_urls'])
            if row.get('crawl_res_url'):urls.add(row['crawl_res_url'])
            for id_ in [row.get('crawl_res_id'),row.get('upstream_fineweb_id')]:
                if id_:ids.add(id_)
            ids.update(match['id'] for match in row['fineweb_source_matches'])
        for row in pq.read_table(paths[1]).to_pylist():
            if row.get('crawl_res_id'):ids.add(row['crawl_res_id'])
            if row.get('url'):urls.add(row['url'])
            variants.append((row['reference_id'],visible_markdown(row['text_markdown'])))
        alias_set=set().union(*(aliases(url) for url in urls))
        unique={text:ref for ref,text in variants if text}
        protected=dict(ids=sorted(ids),aliases=sorted(alias_set),
            variants=[(unique[text],text) for text in sorted(unique)],golden_ids=len(golden))
        (cache/'guard.zlib').write_bytes(packed(protected))
    return cache,manifest


def digest_bytes(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(2**20),b''):h.update(block)
    return h.hexdigest()


def guard_for(cache):
    return LiteralGuard(unpacked((cache/'guard.zlib').read_bytes()),read_json(ROOT/'sampling/configs/crawlres_10k.json'))


def index_fineweb(cache,m):
    p=m['policy'];db=db_open(cache/'retrieval.sqlite')
    db.executescript('''CREATE TABLE IF NOT EXISTS aliases(key BLOB,fwrow INTEGER,PRIMARY KEY(key,fwrow)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS words(key BLOB,fwrow INTEGER,PRIMARY KEY(key,fwrow)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS blocked(fwrow INTEGER PRIMARY KEY,reason TEXT);
        CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY,next_row INTEGER,complete INTEGER);''')
    old=db.execute('SELECT next_row,complete FROM progress WHERE id=1').fetchone()
    if old and old[1]:db.close();return
    fw=sqlite3.connect(f'file:{BASE}/data/fineweb.sqlite?mode=ro',uri=True)
    guard=guard_for(cache);resume=old[0] if old else 0
    pending_aliases=[];pending_words=[];pending_blocks=[];last=resume
    for rowid,id_,url,payload in fw.execute('SELECT rowid,id,url,payload FROM fw WHERE rowid>? ORDER BY rowid',(resume,)):
        record=unpacked(payload);normal=canonical(record['text']);reason=guard.reason(record,normal)
        if reason:pending_blocks.append((rowid,reason))
        else:
            pending_aliases.extend((key_hash(a),rowid) for a in aliases(url))
            pending_words.extend((key_hash(w),rowid) for w in words(normal,p,p['rare_words_per_fineweb_record']))
        last=rowid
        if rowid%p['index_batch_size']==0:
            db.executemany('INSERT OR IGNORE INTO aliases VALUES (?,?)',sorted(pending_aliases));pending_aliases.clear()
            db.executemany('INSERT OR IGNORE INTO words VALUES (?,?)',sorted(pending_words));pending_words.clear()
            db.executemany('INSERT OR IGNORE INTO blocked VALUES (?,?)',pending_blocks);pending_blocks.clear()
            db.execute('INSERT OR REPLACE INTO progress VALUES(1,?,0)',(rowid,));db.commit()
        if rowid%100000==0:print(f'FineWeb retrieval index: {rowid:,}',flush=True)
    db.executemany('INSERT OR IGNORE INTO aliases VALUES (?,?)',sorted(pending_aliases))
    db.executemany('INSERT OR IGNORE INTO words VALUES (?,?)',sorted(pending_words))
    db.executemany('INSERT OR IGNORE INTO blocked VALUES (?,?)',pending_blocks);db.commit()
    db.execute('DELETE FROM words WHERE key IN (SELECT key FROM words GROUP BY key HAVING COUNT(*)>?)',(p['rare_word_max_reference_frequency'],))
    db.execute('INSERT OR REPLACE INTO progress VALUES(1,?,1)',(last,));db.commit();db.close();fw.close()
    print('FineWeb retrieval index complete',flush=True)


class Matcher:
    def __init__(self,cache,m):
        self.p=m['policy'];self.fw=sqlite3.connect(f'file:{BASE}/data/fineweb.sqlite?mode=ro',uri=True)
        self.idx=sqlite3.connect(f'file:{cache}/retrieval.sqlite?mode=ro',uri=True)
        self.blocked={r[0] for r in self.idx.execute('SELECT fwrow FROM blocked')}

    @lru_cache(maxsize=256)
    def record(self,rowid):
        key,id_,url,partition,hashed,payload=self.fw.execute('SELECT key,id,url,partition,hash,payload FROM fw WHERE rowid=?',(rowid,)).fetchone()
        record=unpacked(payload)
        return dict(rowid=rowid,key=key,id=id_,url=url,partition=partition,hash=hashed,text=record['text'])

    def retrieve(self,record,normal):
        exact={r[0] for r in self.fw.execute('SELECT rowid FROM fw WHERE hash=?',(digest(normal),)) if r[0] not in self.blocked} if normal else set()
        candidates=set(exact);url_matches=set();aa=aliases(record.get('url'))
        for alias in aa:
            url_matches.update(r[0] for r in self.idx.execute('SELECT fwrow FROM aliases WHERE key=?',(key_hash(alias),)))
        candidates.update(url_matches)
        if not candidates and normal:
            ww=words(normal,self.p,self.p['rare_words_per_crawl_record'])
            votes=Counter()
            for word in ww:votes.update(r[0] for r in self.idx.execute('SELECT fwrow FROM words WHERE key=?',(key_hash(word),)))
            candidates.update(rowid for rowid,n in votes.items() if n>=self.p['rare_word_min_shared'])
        result=[];p=self.p
        for rowid in sorted(candidates-self.blocked):
            other=self.record(rowid)
            censored=None
            if rowid in exact:label='exact_match';score=compact_score=dice=1.0
            elif url_key(record.get('url')) and url_key(record.get('url'))==url_key(other['url']):label='same_page';score=compact_score=dice=None
            elif print_identity(record.get('url')) and print_identity(record.get('url'))==print_identity(other['url']):label='same_page';score=compact_score=dice=None
            else:
                b=canonical(other['text']);a_counts=Counter(normal.split());b_counts=Counter(b.split())
                shared=sum((a_counts & b_counts).values());coverage=shared/max(1,sum(b_counts.values()))
                dice=2*shared/max(1,sum(a_counts.values())+sum(b_counts.values()))
                score=ratio(normal,b,score_cutoff=p['weak_character_similarity']*100)/100
                compact_score=ratio(normal.replace(' ',''),b.replace(' ',''),score_cutoff=p['weak_character_similarity']*100)/100
                quality=max(score,compact_score)
                contained=len(b.replace(' ',''))>=192 and b.replace(' ','') in normal.replace(' ','')
                compact_b=b.replace(' ','');compact_a=normal.replace(' ','')
                passages=[compact_b[i:i+96] for i in [0,max(0,len(compact_b)//2-48),max(0,len(compact_b)-96)]]
                partial=(len(compact_b)>=192 and coverage>=p['partial_reference_coverage'] and sum(fragment in compact_a for fragment in passages)>=2)
                if contained or partial or (quality>=p['near_character_similarity'] and dice>=p['near_token_dice']) or dice>=p['reordered_token_dice']:
                    label='near_match'
                elif rowid in url_matches or (quality>=p['weak_character_similarity'] and coverage>=p['weak_reference_coverage']):label='weak_match'
                else:continue
                if score==0 or compact_score==0:censored=p['weak_character_similarity']
                if score==0:score=None
                if compact_score==0:compact_score=None
            result.append(dict(fwrow=rowid,label=label,similarity=score,compact_similarity=compact_score,
                token_dice=dice,censored_below=censored))
        return result


def missing_records(cache,m,file):
    """Restore only source rows absent from the sample-profiling payload cache."""
    stem=Path(file['path']).stem;source=sqlite3.connect(ROOT/'sampling/cache/crawlres_10k/shards'/(stem+'.sqlite'))
    n=source.execute('SELECT next_row FROM checkpoint WHERE id=1').fetchone()[0]
    present={r[0] for r in source.execute('SELECT rowno FROM docs')}
    needed=(set(range(n))-present)|{r[0] for r in source.execute('SELECT rowno FROM docs WHERE payload IS NULL')}
    restored=db_open(cache/(stem+'_restored.sqlite'));restored.execute('CREATE TABLE IF NOT EXISTS records(rowno INTEGER PRIMARY KEY,payload BLOB)');restored.commit()
    needed-={r[0] for r in restored.execute('SELECT rowno FROM records')}
    # The earlier mapping already retained many protected source records.
    old_path=BASE/'data/crawl_shards'/(stem+'.sqlite')
    if needed and old_path.exists():
        old=sqlite3.connect(old_path)
        for key,blob in old.execute('SELECT key,markdown FROM excluded'):
            rowno=int(key.rsplit(':',1)[1])
            if rowno in needed:restored.execute('INSERT OR REPLACE INTO records VALUES (?,?)',(rowno,blob));needed.remove(rowno)
        old.close();restored.commit()
    if needed:
        fs=HfFileSystem();repo=m['repositories']['crawl']
        with fs.open(f'datasets/{repo["repo"]}@{repo["revision"]}/{file["path"]}','rb') as handle:
            parquet=pq.ParquetFile(handle);offset=0
            for group in range(parquet.num_row_groups):
                end=offset+parquet.metadata.row_group(group).num_rows
                positions=sorted(i for i in needed if offset<=i<end)
                if positions:
                    table=parquet.read_row_group(group)
                    for i in positions:restored.execute('INSERT OR REPLACE INTO records VALUES (?,?)',(i,packed(table.slice(i-offset,1).to_pylist()[0])))
                    restored.commit()
                offset=end
    restored.close();source.close();return n


def source_records(cache,file,n):
    stem=Path(file['path']).stem
    source=sqlite3.connect(ROOT/'sampling/cache/crawlres_10k/shards'/(stem+'.sqlite'))
    restored=sqlite3.connect(cache/(stem+'_restored.sqlite'))
    originals=iter(source.execute('SELECT rowno,payload FROM docs ORDER BY rowno'))
    current=next(originals,None)
    for rowno in range(n):
        if current and current[0]==rowno:
            blob=current[1];current=next(originals,None)
        else:blob=None
        if blob is None:blob=restored.execute('SELECT payload FROM records WHERE rowno=?',(rowno,)).fetchone()[0]
        yield rowno,unpacked(blob)
    source.close();restored.close()


INV_SCHEMA=pa.schema([('rowno',pa.int64()),('protected',pa.string()),
    ('candidates',pa.list_(pa.struct([('fwrow',pa.int64()),('label',pa.string()),('similarity',pa.float64()),
        ('compact_similarity',pa.float64()),('token_dice',pa.float64()),('censored_below',pa.float64())])))])


def align_file(task):
    file,cache,m=task;cache=Path(cache);stem=Path(file['path']).stem;destination=cache/(stem+'_inventory.parquet')
    if destination.exists():return
    n=missing_records(cache,m,file);matcher=Matcher(cache,m);guard=guard_for(cache)
    temp=destination.with_suffix('.tmp');writer=pq.ParquetWriter(temp,INV_SCHEMA,compression='zstd');batch=[];counts=Counter()
    for rowno,record in source_records(cache,file,n):
        normal=visible_markdown(record.get('text') or '')
        reason=guard.reason(record,normal)
        candidates=matcher.retrieve(record,normal) if not reason else []
        batch.append(dict(rowno=rowno,protected=reason,candidates=candidates))
        counts['protected' if reason else 'paired' if candidates else 'not_found']+=1
        if len(batch)>=1000:writer.write_table(pa.Table.from_pylist(batch,schema=INV_SCHEMA));batch.clear()
    if batch:writer.write_table(pa.Table.from_pylist(batch,schema=INV_SCHEMA))
    writer.close();temp.replace(destination)
    write_json(cache/(stem+'_summary.json'),dict(rows=n,counts=dict(counts)))
    print(f'Aligned {file["path"]}: {dict(counts)}',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['index','align'])
    parser.add_argument('--policy',type=Path,default=BASE/'full_mapping_policy.json')
    args=parser.parse_args();cache,m=prepare(read_json(args.policy))
    index_fineweb(cache,m)
    if args.stage=='align':
        with ProcessPoolExecutor(max_workers=m['policy']['workers']) as executor:
            futures=[executor.submit(align_file,(file,str(cache),m)) for file in m['repositories']['crawl']['files']]
            for future in as_completed(futures):future.result()


if __name__=='__main__':main()
