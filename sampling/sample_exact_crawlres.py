"""Resample exact FineWeb/crawl-res pairs with the established URL/value policy."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi, HfFileSystem, CommitOperationAdd
from huggingface_hub.utils import disable_progress_bars

from crawlres_features import ROOT, LiteralGuard, FeatureExtractor, dedup_url, stable_priority
from sample_crawlres import database, catalog, paragraph_profile, classify_corpus, Selection, NearDuplicates
from pipeline import packed, unpacked, read_json, write_json
from text_utils import canonical, visible_markdown, digest
from search_remaining import url_aliases
from audit_crawlres_sample import equivalent
from publish_full_mapping import retry_hub

REPORT = ROOT/'sampling/reports/crawlres_10k_exact'
PROFILE_COLUMNS = ['fineweb_id','fineweb_text','fineweb_urls','upstream_fineweb_id','upstream_fineweb_url',
    'crawl_res_id','crawl_res_url','crawl_res_text','crawl_res_locator','crawl_res_metadata_json',
    'fineweb_partition','match_label','mapping_direction']
_GUARD = _FEATURES = None
disable_progress_bars()


def file_hash(path):
    value = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda:handle.read(2**20),b''):value.update(block)
    return value.hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp');write_json(temp,value);temp.replace(path)


def load_policy(path):
    settings=read_json(path);p=read_json(ROOT/settings.pop('base_policy'));p.update(settings)
    assert p['required_match_label']=='exact_match'
    assert p['primary_text'] in ['fineweb','markdown']
    assert sum(p['pools'].values())>0 and all(isinstance(n,int) and n>=0 for n in p['pools'].values())
    return p


def read_remote(fs,repo,revision,path,columns):
    with fs.open(f'datasets/{repo}@{revision}/{path}','rb') as handle:
        return pq.read_table(handle,columns=columns).to_pylist()


def prepare(p):
    cache=ROOT/p['cache_dir'];cache.mkdir(parents=True,exist_ok=True);(cache/'shards').mkdir(exist_ok=True)
    api=HfApi();current=retry_hub(lambda:api.dataset_info(p['mapped_repo'],revision=p['mapped_revision'],files_metadata=True))
    ancestor=retry_hub(lambda:api.dataset_info(p['mapped_repo'],revision=p['metadata_revision'],files_metadata=True))
    lineage=read_json(ROOT/'mapping/reports/column_projection/source_snapshot.json')
    projection=read_json(ROOT/'mapping/reports/column_projection/upload_receipts.json')
    assert lineage['parent_revision']==p['metadata_revision']
    actual={item.rfilename:item for item in current.siblings}
    old={item.rfilename:item for item in ancestor.siblings}
    for path,receipt in projection.items():
        assert actual[path].lfs.sha256==receipt['sha256']
        assert old[path].lfs.sha256==receipt['source_sha256']
        assert receipt['retained_values_equal']
    files=[dict(path=name,sha256=item.lfs.sha256,bytes=item.size) for name,item in old.items() if name.startswith('data/train/') and name.endswith('.parquet')]
    files.sort(key=lambda item:item['path'])
    code=[Path(__file__),ROOT/'sampling/sample_crawlres.py',ROOT/'sampling/crawlres_features.py',
          ROOT/'mapping/text_utils.py',ROOT/'mapping/search_remaining.py',ROOT/'sampling/audit_crawlres_sample.py',
          ROOT/'sampling/exact_high_rules.py']
    manifest=dict(policy=p,crawl=dict(repo=p['mapped_repo'],revision=p['metadata_revision'],files=files),
        mapped_revision=current.sha,metadata_revision=ancestor.sha,
        lineage_sha256=file_hash(ROOT/'mapping/reports/column_projection/upload_receipts.json'),
        code_sha256={str(path.relative_to(ROOT)):file_hash(path) for path in code},
        original_sources=read_json(ROOT/'mapping/reports/full_mapping/publication.json')['source_repositories'])
    path=cache/'manifest.json'
    manifest['target_parent_revision']=(read_json(path)['target_parent_revision'] if path.exists()
        else retry_hub(lambda:api.dataset_info(p['target_repo'])).sha)
    if path.exists() and read_json(path)!=manifest:raise ValueError('Sampling inputs/code/policy changed; use a new cache directory.')
    save(path,manifest)
    if not (cache/'protected.json.zlib').exists():
        fs=HfFileSystem();golden=read_remote(fs,p['mapped_repo'],p['mapped_revision'],'data/test/golden.parquet',
            ['fineweb_id','upstream_fineweb_id','fineweb_urls','upstream_fineweb_url','crawl_res_id','crawl_res_url','fineweb_text','crawl_res_text'])
        variants={};ids=set();aliases=set()
        def add(record,key,texts,urls,id_values):
            for text in texts:
                if text:variants[text]=key
            ids.update(value for value in id_values if value)
            for url in urls:
                if url:aliases.update(url_aliases(url))
        for i,row in enumerate(golden):
            add(row,f'golden:{i}',[canonical(row['fineweb_text']),visible_markdown(row.get('crawl_res_text') or '')],
                row['fineweb_urls']+[row.get('upstream_fineweb_url'),row.get('crawl_res_url')],
                [row.get('fineweb_id'),row.get('upstream_fineweb_id'),row.get('crawl_res_id')])
        reserved=[]
        if p['reserve_existing_fineweb_test_guard']:
            reserved=read_remote(fs,p['reserved_test_repo'],p['reserved_test_revision'],p['reserved_test_file'],['id','url','text'])
            for i,row in enumerate(reserved):add(row,f'reserved:{i}',[canonical(row['text'])],[row.get('url')],[row.get('id')])
        state=dict(variants=[(variants[text],text) for text in sorted(variants)],ids=sorted(ids),aliases=sorted(aliases),
                   golden_ids=len(golden),reserved_native_test_rows=len(reserved))
        (cache/'protected.json.zlib').write_bytes(packed(state))
        save(REPORT/'guard_summary.json',dict(golden_rows=len(golden),reserved_native_test_rows=len(reserved),
            variants=len(variants),ids=len(ids),url_aliases=len(aliases),
            inherited_global_golden_quarantine=True))
    save(REPORT/'manifest.json',manifest)
    return cache,manifest


def exact_record(row,loc,p):
    if row['match_label']!='exact_match' or row['mapping_direction']!='paired':
        raise ValueError('Only exact paired rows are eligible')
    normal=visible_markdown(row['crawl_res_text'])
    if not normal or normal!=canonical(row['fineweb_text']):
        raise ValueError('Exact-match text validation failed: '+loc)
    record=json.loads(row['crawl_res_metadata_json'])
    assert record.get('id')==row['crawl_res_id'] and record.get('url')==row['crawl_res_url']
    record.update(text=row['crawl_res_text'],crawl_res_text=row['crawl_res_text'],
        crawl_res_locator=row['crawl_res_locator'],fineweb_id=row['fineweb_id'],fineweb_text=row['fineweb_text'],
        fineweb_urls=row['fineweb_urls'],upstream_fineweb_id=row['upstream_fineweb_id'],
        upstream_fineweb_url=row['upstream_fineweb_url'],match_label='exact_match',mapping_direction='paired',
        mapping_locator=loc,mapping_dataset=p['mapped_repo'],mapping_revision=p['mapped_revision'])
    return record,normal


def init_profile(cache,p):
    global _GUARD,_FEATURES
    _GUARD=LiteralGuard(unpacked((Path(cache)/'protected.json.zlib').read_bytes()),p)
    _FEATURES=FeatureExtractor(p)


def profile_shard(task):
    file,cache,manifest=task;cache=Path(cache);p=manifest['policy'];path=file['path']
    db=database(cache/'shards'/(Path(path).stem+'.sqlite'))
    db.executescript('''CREATE TABLE IF NOT EXISTS docs(rowno INTEGER PRIMARY KEY,loc TEXT UNIQUE,id TEXT,urlkey TEXT,
        domain TEXT,site TEXT,source TEXT,hash TEXT,compact_hash TEXT,length INTEGER,priority INTEGER,
        excluded TEXT,features BLOB,payload BLOB);
        CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY,next_row INTEGER,complete INTEGER,summary TEXT);''')
    prior=db.execute('SELECT next_row,complete,summary FROM checkpoint WHERE id=1').fetchone()
    if prior and prior[1]:db.close();return json.loads(prior[2])
    resume=prior[0] if prior else 0
    summary=json.loads(prior[2]) if prior else dict(file=path,rows=0,valid=0,exact_pair_rows=0,exclusions={})
    excluded=Counter(summary['exclusions']);fs=HfFileSystem()
    with fs.open(f'datasets/{p["mapped_repo"]}@{p["metadata_revision"]}/{path}','rb') as handle:
        parquet=pq.ParquetFile(handle)
        physical=next(i for i in range(parquet.metadata.row_group(0).num_columns)
                      if parquet.metadata.row_group(0).column(i).path_in_schema=='match_label')
        offset=0
        for group in range(parquet.num_row_groups):
            end=offset+parquet.metadata.row_group(group).num_rows
            if end<=resume:offset=end;continue
            stats=parquet.metadata.row_group(group).column(physical).statistics
            possible=not stats or not stats.has_min_max or stats.min<='exact_match'<=stats.max
            positions=[]
            if possible:
                labels=parquet.read_row_group(group,columns=['match_label'])['match_label'].to_pylist()
                positions=[i for i,label in enumerate(labels) if label=='exact_match']
            if positions:
                table=parquet.read_row_group(group,columns=PROFILE_COLUMNS).take(pa.array(positions,pa.int64()))
                for position,row in zip(positions,table.to_pylist()):
                    rowno=offset+position;loc=path+':'+str(rowno);record,normal=exact_record(row,loc,p)
                    summary['exact_pair_rows']+=1;f=_FEATURES.extract(record,normal)
                    reason=_GUARD.reason(record,normal)
                    if p['reserve_existing_fineweb_test_guard'] and row['fineweb_partition']=='test':reason='reserved_native_fineweb_test'
                    if row['fineweb_id'] in _GUARD.ids:reason='protected_fineweb_id'
                    if reason:excluded[reason]+=1
                    summary['valid']+=1
                    priority=stable_priority(p['seed'],row['crawl_res_locator'] or loc)
                    db.execute('INSERT OR REPLACE INTO docs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (rowno,loc,record.get('id'),dedup_url(record.get('url')),f['domain'],f['site'],f['source'],
                         digest(normal),digest(normal.replace(' ','')),len(normal),priority,reason,
                         packed(f) if not reason else None,packed(record) if not reason else None))
            summary.update(rows=end,exclusions=dict(excluded))
            db.execute('INSERT OR REPLACE INTO checkpoint VALUES(1,?,0,?)',(end,json.dumps(summary)));db.commit();offset=end
        assert summary['rows']==parquet.metadata.num_rows
    db.execute('UPDATE checkpoint SET complete=1 WHERE id=1');db.commit();db.close()
    print(f'Exact profile {path}: {summary["exact_pair_rows"]:,} pairs',flush=True)
    return summary


def profile(cache,manifest):
    p=manifest['policy'];totals=Counter()
    with ProcessPoolExecutor(max_workers=p['workers'],initializer=init_profile,initargs=(str(cache),p)) as executor:
        jobs=[executor.submit(profile_shard,(file,str(cache),manifest)) for file in manifest['crawl']['files']]
        for future in as_completed(jobs):
            result=future.result();totals['completed_shards']+=1;totals['mapped_rows']+=result['rows'];totals['exact_pair_rows']+=result['exact_pair_rows']
            save(REPORT/'profile_progress.json',dict(totals))
    expected=read_json(ROOT/'mapping/reports/column_projection/publication.json')['match_labels']['exact_match']
    assert totals['exact_pair_rows']==expected
    save(REPORT/'profile_summary.json',dict(totals))


def migrate_expansion(p):
    """Explicitly reuse immutable profiles, adding only approved literal features."""
    from crawlres_features import expanded_terms
    cache=ROOT/p['cache_dir'];old=read_json(cache/'manifest.json')
    changed={key for key in set(p)|set(old['policy']) if p.get(key)!=old['policy'].get(key)}
    assert changed=={'high_rule_expansion','expanded_min_educational_hits','pool_fallbacks'}
    assert old==read_json(REPORT/'manifest.json')
    save(REPORT/'manifest_before_expansion.json',old)
    count=0
    for file in old['crawl']['files']:
        db=sqlite3.connect(cache/'shards'/(Path(file['path']).stem+'.sqlite'))
        updates=[]
        for rowno,features,payload in db.execute('SELECT rowno,features,payload FROM docs WHERE features IS NOT NULL'):
            f=unpacked(features);record=unpacked(payload)
            f['educational_terms_prefix']=expanded_terms(canonical(record['fineweb_text']),p)
            updates.append((packed(f),rowno));count+=1
        db.executemany('UPDATE docs SET features=? WHERE rowno=?',updates);db.commit();db.close()
    db=sqlite3.connect(cache/'catalog.sqlite')
    db.execute("DELETE FROM stages WHERE name='classified'");db.commit();db.close()
    manifest=dict(old,policy=p,code_sha256={name:file_hash(ROOT/name) for name in old['code_sha256']})
    manifest['code_sha256']['sampling/exact_high_rules.py']=file_hash(ROOT/'sampling/exact_high_rules.py')
    save(cache/'manifest.json',manifest);save(REPORT/'manifest.json',manifest)
    save(REPORT/'expansion_migration.json',dict(approved_policy='Original high rules plus literal definition/instruction expansion; retain 4k/4k/1k/1k, record tiers.',
        transformed_profiles=count,changed_policy_keys=sorted(changed),
        reused=['immutable source payloads','source lineage','golden guards','deduplication','paragraph frequencies','length quantiles'],
        invalidated=['heuristic classification'],before_code=old['code_sha256'],after_code=manifest['code_sha256']))
    print(f'Migrated {count:,} profiles; derived classification will be recalculated.',flush=True)


def choose(db,cache,manifest):
    p=manifest['policy'];selector=Selection(db,cache,manifest)
    near_policy=dict(p,near_duplicate_index_keys=p['selection_near_duplicate_index_keys'],
                     near_duplicate_bucket_limit=p['selection_near_duplicate_bucket_limit'])
    selector.near=NearDuplicates(near_policy)
    for (loc,) in db.execute('SELECT loc FROM eligible ORDER BY priority,loc'):
        selector.accept(loc,'random_control',enforce_caps=p['random_control_enforce_caps'])
        if len(selector.selected)>=p['pools']['random_control']:break
    for pool in ['high_candidates','none_candidates','uncertain']:
        count=selector.fill(pool,pool,p['pools'][pool])
        for fallback in p['pool_fallbacks'][pool]:
            if count>=p['pools'][pool]:break
            count+=selector.fill(pool,fallback,p['pools'][pool]-count)
        if count<p['pools'][pool]:
            save(REPORT/'selection_shortfall.json',dict(pool=pool,selected=count,target=p['pools'][pool],
                eligible_pools=dict(db.execute('SELECT pool,COUNT(*) FROM eligible GROUP BY pool')),
                selected_sites=dict(selector.site_counts),rejections=dict(selector.rejections)))
            raise RuntimeError(f'Cannot fill {pool}: {count}/{p["pools"][pool]} under the unchanged caps. See selection_shortfall.json.')
    expected=sum(p['pools'].values());assert len(selector.selected)==expected
    assert dict(Counter(row['sampling_pool'] for row in selector.selected))==p['pools']
    assert max(selector.site_counts.values())<=math.floor(expected*p['domain_cap_fraction'])
    assert selector.site_counts['wikipedia.org']<=p['wikipedia_cap']
    assert not selector.site_counts['wikipedia.org'] or selector.wiki_short/selector.site_counts['wikipedia.org']<=p['wikipedia_short_fraction']
    selector.selected.sort(key=lambda row:stable_priority(p['seed'],row['source_locator']+':output'))
    return selector


def audit(selector,db,cache,manifest):
    p=manifest['policy'];rows=selector.selected;hashes=set();compacts=set();ids=set();urls=set()
    near=NearDuplicates(dict(p,near_duplicate_index_keys=p['audit_near_duplicate_index_keys'],
        near_duplicate_bucket_limit=p['audit_near_duplicate_bucket_limit']))
    for row in rows:
        normal=visible_markdown(row['text']);assert normal==canonical(row['fineweb_text'])
        assert row['match_label']=='exact_match' and row['mapping_direction']=='paired'
        hashed=digest(normal);compact=digest(normal.replace(' ',''));url=dedup_url(row.get('url'))
        assert hashed not in hashes and compact not in compacts
        if row.get('id'):assert row['id'] not in ids;ids.add(row['id'])
        if url:assert url not in urls;urls.add(url)
        hashes.add(hashed);compacts.add(compact)
        assert selector.guard.reason(row,normal) is None
        index,item=near.check(normal)
        assert index is None, f'Stronger near-duplicate audit found a pair at {row["source_locator"]}'
        near.add(item)
        features,original=selector.read(row['source_locator'])
        for key,value in original.items():assert equivalent(row[key],value),(row['source_locator'],key)
    # Verify every chosen link against the current slim public dataset, not
    # merely the ancestor used to recover source/language metadata.
    groups={}
    for row in rows:
        file,number=row['mapping_locator'].rsplit(':',1);groups.setdefault(file,{})[int(number)]=row
    fs=HfFileSystem();checked=0
    for file,wanted in groups.items():
        with fs.open(f'datasets/{p["mapped_repo"]}@{p["mapped_revision"]}/{file}','rb') as handle:
            parquet=pq.ParquetFile(handle);offset=0
            for group in range(parquet.num_row_groups):
                end=offset+parquet.metadata.row_group(group).num_rows
                positions=sorted(i for i in wanted if offset<=i<end)
                if positions:
                    table=parquet.read_row_group(group).take(pa.array([i-offset for i in positions],pa.int64()))
                    for number,current in zip(positions,table.to_pylist()):
                        row=wanted[number]
                        expected=dict(fineweb_id=row['fineweb_id'],fineweb_text=row['fineweb_text'],fineweb_urls=row['fineweb_urls'],
                            upstream_fineweb_id=row['upstream_fineweb_id'],upstream_fineweb_url=row['upstream_fineweb_url'],
                            crawl_res_id=row.get('id'),crawl_res_url=row.get('url'),crawl_res_text=row['crawl_res_text'],
                            match_label='exact_match',mapping_direction='paired')
                        assert equivalent(current,expected),(file,number)
                        checked+=1
                offset=end
        print(f'Current mapping verified: {checked:,}/{len(rows):,}',flush=True)
    assert checked==len(rows)
    result=dict(validated_rows=len(rows),exact_matches_verified=len(rows),current_mapping_values_verified=checked,
        unique_ids=len(ids),unique_urls=len(urls),unique_text_hashes=len(hashes),
        golden_and_reserved_test_checks_passed=True,near_duplicate_pairs=0,llm_calls=0)
    save(REPORT/'validation.json',result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['migrate-expansion','profile','select','publish','all'],nargs='?',default='all')
    parser.add_argument('--policy',type=Path,default=ROOT/'sampling/configs/crawlres_10k_exact.json')
    args=parser.parse_args();p=load_policy(args.policy)
    if args.stage=='migrate-expansion':migrate_expansion(p);return
    cache,manifest=prepare(p)
    if args.stage in ['profile','all']:profile(cache,manifest)
    if args.stage=='profile':return
    if args.stage in ['select','all']:
        db=catalog(cache,manifest);paragraph_profile(db,cache,manifest);classify_corpus(db,cache,manifest)
        save(REPORT/'population.json',read_json(cache/'population.json'))
        save(REPORT/'eligible_pools.json',dict(db.execute('SELECT pool,COUNT(*) FROM eligible GROUP BY pool')))
        selector=choose(db,cache,manifest);validation=audit(selector,db,cache,manifest)
        output=ROOT/p['output_dir'];output.mkdir(parents=True,exist_ok=True)
        rows=selector.selected
        for row in rows:
            row['text']=row['fineweb_text'] if p['primary_text']=='fineweb' else row['crawl_res_text']
        keys=list(rows[0])+sorted(set().union(*(row.keys() for row in rows))-set(rows[0]))
        rows=[{key:row.get(key) for key in keys} for row in rows]
        pq.write_table(pa.Table.from_pylist(rows),output/'sample.parquet',compression='zstd')
        restored=pq.read_table(output/'sample.parquet').to_pylist()
        assert equivalent(restored,rows)
        summary=dict(created_at=datetime.now(timezone.utc).isoformat(),sample_size=len(rows),
            pool_counts=dict(Counter(row['sampling_pool'] for row in rows)),
            eligible_pool_counts=dict(Counter(row['eligible_heuristic_pool'] for row in rows)),
            domain_counts=dict(Counter(row['domain'] for row in rows).most_common()),
            domain_cap_group_counts=dict(selector.site_counts),wikipedia_total=selector.site_counts['wikipedia.org'],
            source_counts=dict(Counter(row.get('source') for row in rows)),
            length_counts=dict(Counter(row['length_bin'] for row in rows)),
            rule_counts=dict(Counter(row['sampling_rule'] for row in rows)),
            high_candidate_tiers=dict(Counter(row.get('high_candidate_tier') for row in rows if row['sampling_pool']=='high_candidates')),
            wikipedia_short=selector.wiki_short,fallbacks=dict(selector.fallbacks),
            selection_rejections=dict(selector.rejections),population=read_json(cache/'population.json'),
            sample_sha256=file_hash(output/'sample.parquet'),primary_text=p['primary_text'],validation=validation)
        save(REPORT/'summary.json',summary);save(REPORT/'sampling_policy.json',p)
        for handle in selector.handles.values():handle.close()
        db.close()
    if args.stage in ['publish','all']:publish(cache,manifest)


def sample_card(manifest,s):
    p=manifest['policy'];n=s['sample_size'];pop=s['population'];guard=read_json(REPORT/'guard_summary.json')
    pairs=read_json(REPORT/'profile_summary.json')['exact_pair_rows']
    table='\n'.join(f'| `{pool}` | {count:,} | {100*count/n:.0f}% |' for pool,count in s['pool_counts'].items())
    actual='\n'.join(f'| `{pool}` | {count:,} |' for pool,count in s['eligible_pool_counts'].items())
    domains='\n'.join(f'| `{site}` | {count:,} |' for site,count in sorted(s['domain_cap_group_counts'].items(),key=lambda item:(-item[1],item[0])))
    primary=('FineWeb plain text, identical to `fineweb_text`' if p['primary_text']=='fineweb' else 'original crawl-res Markdown, identical to `crawl_res_text`')
    return f'''---
viewer: true
language:
- tt
task_categories:
- text-classification
tags:
- educational-value
- annotation
- unannotated
- heuristic-sampling
- exact-match
configs:
- config_name: default
  default: true
  data_files:
  - split: train
    path: sample.parquet
---

# Exact-matched crawl-res / FineWeb annotation subset

**{n:,} unannotated documents**, all with **`match_label = exact_match`**, selected from the golden-excluded train portion of [yasalma/mapped-crawlres-fineweb](https://huggingface.co/datasets/{p['mapped_repo']}/tree/{p['mapped_revision']}). The `text` column contains **{primary}**. `crawl_res_text` retains the **full original Markdown** and `fineweb_text` the **full FineWeb plain text**. Neither text is truncated.

The selection seed is **{p['seed']}**. **No LLMs, embeddings, model predictions, or human educational labels are used to choose candidates.** Pool names express heuristic selection intent, not assigned educational classes. This update resamples the eligible exact-match population; it is not simply a filtered copy of the previous sample.

## Exact-match eligibility and provenance

The source mapping has **{pairs:,} exact-match pair rows** before this sampler's additional exclusions and deduplication. Only `exact_match` and `paired` rows can enter the candidate cache. Every pair is rechecked for equality of normalized visible word/number sequences: Markdown rendering, HTML unescaping, Unicode NFKC, case folding, and whitespace/word normalization. Exact matching here does not mean raw Markdown and plain-text bytes are identical.

The sampler inherits the mapping train split's global golden quarantine. To preserve the original source/language strata and metadata, it recovers original crawl-res metadata from [the full-schema ancestor](https://huggingface.co/datasets/{p['mapped_repo']}/tree/{p['metadata_revision']}). The retained mapping columns were previously verified unchanged between that ancestor and the slim schema. Before publication **all {n:,} selected links and full text values are checked again against the current mapped snapshot**, including its exact-match label.

After additional protected-record checks and exact/compact/URL/ID deduplication, the eligible population contains **{pop['eligible_unique']:,} unique documents**. The full exact-match population is profiled; features are not extrapolated from a preview. The raw sources remain the pinned crawl-res and Tatar-Cyrillic FineWeb-2 snapshots recorded by the mapping.

## Value-pool allocation

| Requested `sampling_pool` | Documents | Share |
|---|---:|---:|
{table}

`high_candidates` combines educational-source/vocabulary signals with sufficient unique prose and acceptable link/repetition levels. It can include Basic content. `none_candidates` uses commercial, short administrative, navigation and repetitive-content signals. `uncertain` covers conflicting, suspicious, language-related or insufficient signals. `random_control` is drawn first without educational-score constraints from the deduplicated exact-match population. Global domain/Wikipedia limits apply to controls too; the control is not an unconstrained simple random sample.

Actual heuristic eligibility is recorded separately from the requested pool:

| `eligible_heuristic_pool` | Documents |
|---|---:|
{actual}

Configured fallback usage: `{json.dumps(s['fallbacks'],ensure_ascii=False)}`. An empty dictionary means no fallbacks were needed. Fallbacks, if present, use the same configured alternatives as the original policy and retain their actual eligibility/rationale. They never relax exact matching, golden exclusions, or domain caps.

## URL logic and document heuristics

- Educational-domain signals: {', '.join('`'+value+'`' for value in p['high_domains'])}.
- Reference signals: Wikipedia article namespaces and {', '.join('`'+value+'`' for value in p['basic_domains'])}. Wikipedia is not automatically Good/Excellent; known talk, user, template, portal, category and project namespaces do not qualify as high by source alone.
- Exploratory signals: {', '.join('`'+value+'`' for value in p['exploratory_domains'])}, plus subdomains of `narod.ru` and `ucoz.ru`; these require educational vocabulary/prose support.
- News and announcement URL paths add low-value candidate signals. News-like paths on {', '.join('`'+value+'`' for value in p['none_candidate_domains'])} receive an additional signal. Belem and university domains are not blanket high-value allowlists.
- Contact, login, registration, cart/catalog, privacy, category/tag and comment paths add administrative/navigation signals. Commercial vocabulary, short administrative content, repeated lines and very little unique body text provide supporting evidence.
- **`tt.*` outside Wikipedia is routed to uncertainty, not automatically to None.** Suspicious literal vocabulary, existing non-Tatar language metadata, and conflicting strong high/None signals also route to uncertainty. No new language classifier runs.

The original lexical lists and quality/negative gates are retained from `sampling/configs/crawlres_10k.json`. The approved high-candidate expansion preserves every original high positive and additionally requires at least **{p['expanded_min_educational_hits']} distinct educational terms**, including a definition/instruction marker. Existing single-word terms of at least four characters may have alphabetic suffixes; multiword phrases require exact word boundaries. Markers: `нәрсә ул`, `дип атала`, `билгеләмә`, `күнегү`, `бирем`, `исәплә`, `исбатла`, `теорема`, `формула`, `определение`, `упражнение`, `доказательство`. Expanded candidates must still pass the original sufficient-length/prose, cleanliness, language and conflicting-None gates. Original high candidates remain eligible without the additional marker requirement.

The high pool contains **{s['high_candidate_tiers'].get('original',0):,} original-rule** and **{s['high_candidate_tiers'].get('expanded',0):,} expanded-rule** candidates. `high_candidate_tier` records `original` or `expanded` for any heuristically high record, including controls; it is null for other records. No uncertain candidates are substituted into the high quota.

An aggregate rule review used existing human golden labels descriptively before this policy was chosen. This small, previously inspected diagnostic is not held-out validation: among 151 exact golden texts, the original rule flagged 25 (21 Basic-or-higher), while this expansion flagged 31 (21 Basic-or-higher). The expansion increases coverage and may reduce precision; high candidates are not guaranteed Good/Excellent. Golden records remain excluded from this sample. No individual training candidate's human or model label is consulted.

All heuristic features are computed on the original Markdown's visible text, which is canonically equal to its paired FineWeb text. A URL alone is not an educational label.

Targeted pools balance rule, original source collection, and length strata. They follow seed-based random priorities within strata, not highest-score ordering. Length boundaries are recalculated on the eligible exact-match population: **short ≤{pop['length_quantiles'][0]:,}**, **medium ≤{pop['length_quantiles'][1]:,}**, and **long above {pop['length_quantiles'][1]:,}** normalized characters.

## Caps and duplicates

Each domain cap group is limited to **{math.floor(n*p['domain_cap_fraction']):,} documents ({100*p['domain_cap_fraction']:.0f}%)**. Wikipedia language hosts share one group; KPFU subdomains share another. Wikipedia is capped at **{p['wikipedia_cap']:,}** documents, with no more than **{100*p['wikipedia_short_fraction']:.0f}%** short texts. Actual Wikipedia selection: **{s['wikipedia_total']:,}**, including **{s['wikipedia_short']:,}** short texts.

URL deduplication folds www/HTTP/HTTPS aliases, selected tracking/query/path variants, Wikipedia mobile/title forms, and Belem node/print/printpdf numeric identities. Source IDs, normalized text hashes, compact hashes and URLs are deduplicated before selection. Duplicate multiplicity does not increase random-control priority.

Selected near-duplicates use literal {p['shingle_words']}-word-shingle Jaccard overlap at **{p['near_duplicate_jaccard']}**, with a bounded bottom-hash retrieval index. Selection uses {p['selection_near_duplicate_index_keys']} keys and the independent audit {p['audit_near_duplicate_index_keys']} keys; the similarity threshold is unchanged. Retrieval is approximate. Random controls also undergo leakage and selected-sample near-duplicate screening, so they are not a simple random sample over fully resolved global near-duplicate clusters.

## Golden and reserved-test exclusion

The mapped train already excludes globally connected golden-related records and known candidate variants. This sampler additionally protects **{guard['golden_rows']:,} published golden texts**, their available Markdown, source IDs and URL aliases, and **{guard['reserved_native_test_rows']:,} upstream FineWeb test records** under the existing reserved-test policy. It checks canonical/compact hashes, literal partial copies and rare character passages. Exclusions propagate across matching IDs, URLs and canonical/compact hashes within the exact-match population. A denser literal guard is applied at selection and audit.

**{pop['protected']:,} candidate mapping rows** were additionally quarantined. Literal screening is conservative and approximate; it cannot prove the absence of every paraphrased or transformed copy. No semantic similarity is used.

## Columns and audit

- `text`: {primary}.
- `fineweb_text`, `crawl_res_text`: full paired plain text and original Markdown.
- `id`, `url`, original source metadata: original crawl-res fields; original Markdown is retained as `crawl_res_text` when `text` is plain text.
- `fineweb_id`, `fineweb_urls`, `upstream_fineweb_id`, `upstream_fineweb_url`: exact counterpart identifiers and links.
- `match_label`, `mapping_direction`: always `exact_match` and `paired`.
- `mapping_dataset`, `mapping_revision`, `mapping_locator`, `source_locator`: pinned mapped source and physical mapped row; `crawl_res_locator` points to the original crawl-res row.
- `sampling_pool`, `eligible_heuristic_pool`, `sampling_rule`, `sampling_reasons`, heuristic scores and matched terms: transparent selection evidence.
- `high_candidate_tier`, `educational_terms_prefix`: original versus expanded high-rule eligibility and suffix-aware lexical evidence.
- Domain/cap group, normalized length/bin, boilerplate, repetition/link and Tatar-character fractions, normalized text hash and seed: reproducibility/audit fields. Scores are heuristic points, not calibrated probabilities.

All {n:,} records passed exact-pair verification, current-mapping value comparison, deduplication, wider near-duplicate auditing, quota/cap checks and the final literal exclusion guard. Only `sample.parquet` and this description are published. Generated local data and caches are removed after verified publication; code, policy and aggregate reports remain in the project workspace.

## Domain cap groups

| Group | Selected |
|---|---:|
{domains}
'''


def publish(cache,manifest):
    p=manifest['policy'];summary=read_json(REPORT/'summary.json');source=ROOT/p['output_dir']/'sample.parquet'
    assert file_hash(source)==summary['sample_sha256']
    assert summary['validation']['validated_rows']==sum(p['pools'].values())
    card=sample_card(manifest,summary);card_path=REPORT/'dataset_card.md';card_path.write_text(card)
    api=HfApi()
    commit=retry_hub(lambda:api.create_commit(p['target_repo'],repo_type='dataset',revision='main',
        parent_commit=manifest['target_parent_revision'],operations=[
            CommitOperationAdd(path_in_repo='sample.parquet',path_or_fileobj=source),
            CommitOperationAdd(path_in_repo='README.md',path_or_fileobj=card_path)],
        commit_message='Resample exact FineWeb matches with established 10k URL/value quotas'),cache/'upload_wait.json')
    info=retry_hub(lambda:api.dataset_info(p['target_repo'],revision=commit.oid,files_metadata=True))
    remote={item.rfilename:item for item in info.siblings}
    assert remote['sample.parquet'].lfs.sha256==summary['sample_sha256']
    assert remote['sample.parquet'].size==source.stat().st_size
    assert set(remote)<={'.gitattributes','README.md','sample.parquet'}
    result=dict(repo_id=p['target_repo'],url=f'https://huggingface.co/datasets/{p["target_repo"]}',
        revision=commit.oid,rows=summary['sample_size'],match_label='exact_match',pool_counts=summary['pool_counts'],
        actual_heuristic_pools=summary['eligible_pool_counts'],fallbacks=summary['fallbacks'],
        sample_sha256=summary['sample_sha256'],verified_current_mapping_rows=summary['validation']['current_mapping_values_verified'],
        primary_text=p['primary_text'],published_at=datetime.now(timezone.utc).isoformat())
    save(REPORT/'publication.json',result)
    removed=[]
    for folder in [ROOT/p['output_dir'],cache]:
        assert folder.is_relative_to(ROOT) and not folder.is_symlink()
        shutil.rmtree(folder);removed.append(str(folder.relative_to(ROOT)))
    save(REPORT/'cleanup.json',dict(removed=removed))
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':main()
