"""Verify full saved texts, pool quotas, caps, provenance and literal exclusions."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq

from crawlres_features import ROOT, LiteralGuard, dedup_url
from sample_crawlres import NearDuplicates
from pipeline import read_json, unpacked, write_json
from text_utils import digest, visible_markdown


def equivalent(left,right):
    """Compare values across JSON and typed Arrow numeric representations."""
    if isinstance(left,dict) and isinstance(right,dict):
        return left.keys()==right.keys() and all(equivalent(left[key],right[key]) for key in left)
    if isinstance(left,list) and isinstance(right,list):
        return len(left)==len(right) and all(equivalent(a,b) for a,b in zip(left,right))
    if isinstance(left,bool) or isinstance(right,bool):return type(left) is type(right) and left==right
    if isinstance(left,float) and isinstance(right,float) and math.isnan(left) and math.isnan(right):return True
    return left==right


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir',type=Path,default=ROOT/'crawlres_sample_10k')
    args=parser.parse_args();output=args.dataset_dir
    manifest=read_json(output/'manifest.json');p=manifest['policy'];cache=ROOT/p['cache_dir']
    assert read_json(cache/'manifest.json')==manifest
    assert read_json(output/'sampling_policy.json')==p
    for name,expected in manifest['input_sha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
    for name,expected in manifest['code_sha256'].items():
        path=ROOT/('mapping/'+name if name=='text_utils.py' else 'sampling/'+name)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==expected,name
    rows=pq.read_table(output/'sample.parquet').to_pylist()
    assert len(rows)==sum(p['pools'].values())
    assert dict(Counter(r['sampling_pool'] for r in rows))==p['pools']
    for filename in ['sample.jsonl','sample.json']:
        with (output/filename).open() as handle:
            other=[json.loads(line) for line in handle] if filename.endswith('jsonl') else json.load(handle)
        assert equivalent(other,rows),filename
    assert len({r['source_locator'] for r in rows})==len(rows)
    ids=[r['id'] for r in rows if r.get('id')]
    assert len(set(ids))==len(ids)
    urls=[dedup_url(r.get('url')) for r in rows if dedup_url(r.get('url'))]
    assert len(set(urls))==len(urls)
    state=unpacked((cache/'protected.json.zlib').read_bytes());guard=LiteralGuard(state,p,final=True)
    near_policy=dict(p,near_duplicate_index_keys=32,near_duplicate_bucket_limit=1024)
    near=NearDuplicates(near_policy);handles={};hashes=set();compacts=set();near_pairs=[]
    db=sqlite3.connect(cache/'catalog.sqlite')
    assert db.execute('SELECT COUNT(*) FROM documents WHERE excluded IS NOT NULL').fetchone()[0]==read_json(cache/'population.json')['protected']
    for row in rows:
        loc=row['source_locator'];file,number=loc.rsplit(':',1);stem=Path(file).stem
        if stem not in handles:handles[stem]=sqlite3.connect(cache/'shards'/(stem+'.sqlite'))
        payload=handles[stem].execute('SELECT payload FROM docs WHERE rowno=?',(int(number),)).fetchone()[0]
        original=unpacked(payload)
        for key,value in original.items():assert equivalent(row[key],value),(loc,key)
        normal=visible_markdown(row['text']);assert len(normal)==row['normalized_length']
        hash_=digest(normal);compact=digest(normal.replace(' ',''))
        assert hash_==row['normalized_text_sha256'] and hash_ not in hashes and compact not in compacts
        hashes.add(hash_);compacts.add(compact)
        assert guard.reason(original,normal) is None,loc
        assert db.execute('SELECT 1 FROM documents WHERE loc=? AND excluded IS NOT NULL',(loc,)).fetchone() is None
        assert db.execute('SELECT 1 FROM eligible WHERE loc=?',(loc,)).fetchone()
        index,item=near.check(normal)
        if index is not None:near_pairs.append(dict(locator=loc,other_index=index))
        else:near.add(item)
    sites=Counter(r['domain_cap_group'] for r in rows)
    assert max(sites.values())<=int(len(rows)*p['domain_cap_fraction'])
    wiki=[r for r in rows if r['domain_cap_group']=='wikipedia.org']
    wiki_short=sum(r['length_bin']=='short' for r in wiki)
    assert len(wiki)<=p['wikipedia_cap']
    assert not wiki or wiki_short/len(wiki)<=p['wikipedia_short_fraction']
    profile_rows=0;completed=0
    for file in manifest['crawl']['files']:
        conn=sqlite3.connect(cache/'shards'/(Path(file['path']).stem+'.sqlite'))
        n,complete=conn.execute('SELECT next_row,complete FROM checkpoint WHERE id=1').fetchone()
        assert complete;profile_rows+=n;completed+=1;conn.close()
    assert profile_rows==read_json(output/'summary.json')['population']['scanned']
    result=dict(validated_rows=len(rows),profiled_corpus_rows=profile_rows,completed_shards=completed,
        pool_counts=dict(Counter(r['sampling_pool'] for r in rows)),full_text_and_original_metadata_verified=len(rows),
        golden_and_reserved_test_guard_passed=len(rows),golden_ids_protected=state['golden_ids'],
        maximum_domain_group_count=max(sites.values()),wikipedia_count=len(wiki),wikipedia_short=wiki_short,
        stronger_near_duplicate_retrieval_pairs=near_pairs,
        sample_sha256={name:hashlib.sha256((output/name).read_bytes()).hexdigest() for name in ['sample.parquet','sample.jsonl','sample.json']},
        note='Literal leakage and near-duplicate audits are approximate; no semantic matching or model calls.')
    write_json(output/'validation.json',result)
    write_json(ROOT/'sampling/reports/crawlres_10k_validation.json',result)
    assert not near_pairs,'Review stronger-index near-duplicate findings before treating the sample as final'
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
