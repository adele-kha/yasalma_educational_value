"""Resumable, full-corpus heuristic sampling with literal golden-set exclusion.

No LLM calls, embeddings, or educational labels are used to select documents.
"""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import sqlite3
import sys

from crawlres_features import ROOT, LiteralGuard, FeatureExtractor, classify, stable_priority, dedup_url
from pipeline import packed, unpacked, read_json, write_json, remote_batches
from text_utils import canonical, digest, visible_markdown
from search_remaining import url_aliases
import pyarrow as pa
import pyarrow.parquet as pq

_GUARD=None
_EXTRACTOR=None


def database(path):
    db=sqlite3.connect(path,timeout=120)
    db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=NORMAL')
    db.execute('PRAGMA cache_size=-524288');db.execute('PRAGMA cache_spill=OFF')
    db.execute('PRAGMA temp_store=FILE')
    return db


def fingerprint(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(policy):
    cache=ROOT/policy['cache_dir'];cache.mkdir(parents=True,exist_ok=True)
    sources=[ROOT/'mapping/data/guard.json.zlib',ROOT/'mapping/data/exclusions.parquet',
        ROOT/'mapping/data/reference_metadata.parquet',ROOT/'mapping/data/reference_candidate_audit.parquet',
        ROOT/'golden_crawlres_fineweb/golden.parquet',ROOT/'golden_crawlres_fineweb/candidates.parquet',
        ROOT/'mapping/data/golden_wiki_identity.json']
    base=read_json(ROOT/'mapping/data/manifest.json')
    manifest=dict(policy=policy,crawl=base['repositories']['crawl'],
        input_sha256={str(p.relative_to(ROOT)):fingerprint(p) for p in sources},
        code_sha256={p.name:fingerprint(p) for p in [Path(__file__),Path(__file__).with_name('crawlres_features.py'),ROOT/'mapping/text_utils.py']})
    path=cache/'manifest.json'
    if path.exists() and read_json(path)!=manifest:
        raise ValueError('Inputs, code or policy changed; choose a new cache_dir to avoid mixing runs.')
    write_json(path,manifest)
    guard_file=cache/'protected.json.zlib'
    if not guard_file.exists():
        state=unpacked((ROOT/'mapping/data/guard.json.zlib').read_bytes())
        if not policy['reserve_existing_fineweb_test_guard']:
            raise ValueError('This run uses the existing combined golden/FineWeb-test guard; disable only with a separately prepared guard.')
        aliases=set();ids=set();variants=list(state['variants'])
        for url in state['urls']:aliases.update(url_aliases(url))
        for path in [ROOT/'mapping/data/exclusions.parquet',ROOT/'golden_crawlres_fineweb/candidates.parquet']:
            for row in pq.read_table(path).to_pylist():
                id_=row.get('crawl_res_id',row.get('id'))
                if id_:ids.add(id_)
                aliases.update(url_aliases(row.get('url')))
                if row.get('text_markdown'):
                    variants.append((row.get('reference_id','known_candidate'),visible_markdown(row['text_markdown'])))
        golden=pq.read_table(ROOT/'golden_crawlres_fineweb/golden.parquet').to_pylist()
        for row in golden:
            variants.append((row['reference_id'],canonical(row['fineweb_text'])))
            for url in row['fineweb_urls']:aliases.update(url_aliases(url))
            aliases.update(url_aliases(row.get('crawl_res_url')))
        wiki=read_json(ROOT/'mapping/data/golden_wiki_identity.json')['references']
        for row in wiki.values():
            if not row['missing']:
                aliases.update(url_aliases(row['current_url']));ids.add('ttwiki/'+str(row['page_id']))
        unique={text:ref for ref,text in variants if text}
        guard_file.write_bytes(packed(dict(ids=sorted(ids),aliases=sorted(aliases),
            variants=[(unique[text],text) for text in sorted(unique)],golden_ids=len(golden))))
    (cache/'shards').mkdir(exist_ok=True)
    return cache,manifest


def init_worker(cache,policy):
    global _GUARD,_EXTRACTOR
    _GUARD=LiteralGuard(unpacked((Path(cache)/'protected.json.zlib').read_bytes()),policy)
    _EXTRACTOR=FeatureExtractor(policy)


def profile_file(task):
    file,cache,manifest=task;policy=manifest['policy'];path=file['path']
    db=database(Path(cache)/'shards'/(Path(path).stem+'.sqlite'))
    db.executescript('''CREATE TABLE IF NOT EXISTS docs (
        rowno INTEGER PRIMARY KEY,loc TEXT UNIQUE,id TEXT,urlkey TEXT,domain TEXT,site TEXT,
        source TEXT,hash TEXT,compact_hash TEXT,length INTEGER,priority INTEGER,
        excluded TEXT,features BLOB,payload BLOB);
        CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY,next_row INTEGER,complete INTEGER,summary TEXT);''')
    old=db.execute('SELECT next_row,complete,summary FROM checkpoint WHERE id=1').fetchone()
    if old and old[1]:db.close();return json.loads(old[2])
    resume=old[0] if old else 0
    summary=json.loads(old[2]) if old else dict(file=path,rows=0,valid=0,exclusions={})
    exclusions=Counter(summary['exclusions'])
    for offset,batch in remote_batches(manifest['crawl']['repo'],manifest['crawl']['revision'],path,policy['batch_size']):
        if offset+len(batch)<=resume:continue
        for index,record in enumerate(batch.to_pylist()):
            rowno=offset+index
            if rowno<resume:continue
            summary['rows']+=1;raw=record.get('text')
            if not isinstance(raw,str) or not raw.strip():exclusions['invalid_text']+=1;continue
            normal=visible_markdown(raw)
            if len(normal)<policy['minimum_text_chars']:exclusions['invalid_text']+=1;continue
            loc=path+':'+str(rowno);features=_EXTRACTOR.extract(record,normal)
            reason=_GUARD.reason(record,normal)
            if reason:exclusions[reason]+=1
            summary['valid']+=1
            db.execute('INSERT OR REPLACE INTO docs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (rowno,loc,record.get('id'),dedup_url(record.get('url')),features['domain'],features['site'],features['source'],
                 digest(normal),digest(normal.replace(' ','')),len(normal),stable_priority(policy['seed'],loc),reason,
                 packed(features) if not reason else None,packed(record) if not reason else None))
        summary['exclusions']=dict(exclusions)
        db.execute('INSERT OR REPLACE INTO checkpoint VALUES(1,?,0,?)',(offset+len(batch),json.dumps(summary)));db.commit()
        if offset//25000!=(offset+len(batch))//25000:
            print(f'{Path(path).stem}: {offset+len(batch):,} profiled',flush=True)
        if shutil.disk_usage(ROOT).free<policy['minimum_free_disk_gb']*1e9:
            raise RuntimeError('Free disk below configured limit; checkpoints saved.')
    db.execute('UPDATE checkpoint SET complete=1 WHERE id=1');db.commit();db.close()
    print(f'Profiled {path}: {summary["rows"]:,}',flush=True)
    return summary


def profile(cache,manifest):
    p=manifest['policy']
    with ProcessPoolExecutor(max_workers=p['workers'],initializer=init_worker,initargs=(str(cache),p)) as executor:
        futures=[executor.submit(profile_file,(file,str(cache),manifest)) for file in manifest['crawl']['files']]
        for future in as_completed(futures):future.result()


def catalog(cache,manifest):
    path=cache/'catalog.sqlite';db=database(path)
    db.executescript('''CREATE TABLE IF NOT EXISTS stages (name TEXT PRIMARY KEY,summary TEXT);
        CREATE TABLE IF NOT EXISTS documents (loc TEXT PRIMARY KEY,id TEXT,urlkey TEXT,domain TEXT,site TEXT,
            source TEXT,hash TEXT,compact_hash TEXT,length INTEGER,priority INTEGER,excluded TEXT);
        CREATE TABLE IF NOT EXISTS ingested (file TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS blocked (kind TEXT,value TEXT,PRIMARY KEY(kind,value)) WITHOUT ROWID;''')
    if db.execute("SELECT 1 FROM stages WHERE name='catalog'").fetchone():return db
    scanned=0
    for file in manifest['crawl']['files']:
        stem=Path(file['path']).stem;profile_path=cache/'shards'/(stem+'.sqlite')
        source=sqlite3.connect(profile_path)
        checkpoint=source.execute('SELECT next_row,complete,summary FROM checkpoint WHERE id=1').fetchone()
        if not checkpoint or not checkpoint[1]:raise ValueError('Incomplete corpus profile: '+stem)
        scanned+=json.loads(checkpoint[2])['rows']
        if not db.execute('SELECT 1 FROM ingested WHERE file=?',(stem,)).fetchone():
            db.executemany('INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                source.execute('SELECT loc,id,urlkey,domain,site,source,hash,compact_hash,length,priority,excluded FROM docs'))
            db.execute('INSERT INTO ingested VALUES (?)',(stem,));db.commit()
        source.close()
    print('Building exclusion/deduplication indexes',flush=True)
    for column in ['id','urlkey','hash','compact_hash']:
        db.execute(f'CREATE INDEX IF NOT EXISTS doc_{column} ON documents ({column})')
    iterations=0
    while True:
        iterations+=1;changed=0
        for column in ['id','urlkey','hash','compact_hash']:
            db.execute(f"INSERT OR IGNORE INTO blocked SELECT ?,{column} FROM documents WHERE excluded IS NOT NULL AND {column} IS NOT NULL",(column,))
        for column in ['id','urlkey','hash','compact_hash']:
            cursor=db.execute(f"UPDATE documents SET excluded='connected_to_protected_record' WHERE excluded IS NULL AND {column} IN (SELECT value FROM blocked WHERE kind=?)",(column,))
            changed+=cursor.rowcount
        db.commit()
        print(f'Golden exclusion propagation {iterations}: {changed:,} additional records',flush=True)
        if not changed:break
    db.executescript('''CREATE TABLE IF NOT EXISTS eligible (
        loc TEXT PRIMARY KEY,id TEXT UNIQUE,urlkey TEXT UNIQUE,domain TEXT,site TEXT,source TEXT,
        hash TEXT UNIQUE,compact_hash TEXT UNIQUE,length INTEGER,priority INTEGER,
        pool TEXT,rule TEXT,length_bin TEXT,high_score INTEGER,none_score INTEGER,boilerplate REAL,unique_chars INTEGER);
        DELETE FROM eligible;''')
    db.execute('''INSERT OR IGNORE INTO eligible (loc,id,urlkey,domain,site,source,hash,compact_hash,length,priority)
        SELECT loc,id,urlkey,domain,site,source,hash,compact_hash,length,priority
        FROM documents WHERE excluded IS NULL ORDER BY priority,loc''')
    # Representatives were picked using record priorities. Give each retained
    # content group an independent priority: duplicate multiplicity must not
    # increase its chance of appearing in the random control.
    db.create_function('group_priority',1,lambda hash_:stable_priority(manifest['policy']['seed'],'deduplicated:'+hash_))
    db.execute('UPDATE eligible SET priority=group_priority(hash)')
    db.execute('CREATE INDEX IF NOT EXISTS eligible_length ON eligible(length)')
    db.execute('CREATE INDEX IF NOT EXISTS eligible_priority ON eligible(priority,loc)')
    n=db.execute('SELECT COUNT(*) FROM eligible').fetchone()[0]
    quantiles=[]
    for q in manifest['policy']['length_quantiles']:
        quantiles.append(db.execute('SELECT length FROM eligible ORDER BY length LIMIT 1 OFFSET ?',(int((n-1)*q),)).fetchone()[0])
    summary=dict(scanned=scanned,valid=db.execute('SELECT COUNT(*) FROM documents').fetchone()[0],
        protected=db.execute('SELECT COUNT(*) FROM documents WHERE excluded IS NOT NULL').fetchone()[0],
        eligible_unique=n,length_quantiles=quantiles,exclusion_iterations=iterations)
    db.execute('INSERT OR REPLACE INTO stages VALUES (?,?)',('catalog',json.dumps(summary)));db.commit()
    write_json(cache/'population.json',summary);print(json.dumps(summary),flush=True)
    return db


def eligible_features(db,cache,manifest):
    """Read features without pinning a global WAL snapshot during batch writes."""
    for file in manifest['crawl']['files']:
        path=cache/'shards'/(Path(file['path']).stem+'.sqlite')
        # Materialize at most one shard's locator set, then finish the global
        # SELECT before writing paragraph counts or classifications. A cursor
        # joining eligible across thousands of commits would pin the WAL and
        # allow it to grow to many gigabytes despite regular commits.
        lower=file['path']+':';upper=file['path']+';'
        selected={row[0] for row in db.execute('SELECT loc FROM eligible WHERE loc>=? AND loc<?',(lower,upper)).fetchall()}
        source=sqlite3.connect(path)
        for loc,blob in source.execute('SELECT loc,features FROM docs WHERE features IS NOT NULL ORDER BY rowno'):
            if loc in selected:yield loc,unpacked(blob)
        source.close();db.commit()


def paragraph_profile(db,cache,manifest):
    db.executescript('CREATE TABLE IF NOT EXISTS paragraphs(key TEXT PRIMARY KEY,n INTEGER) WITHOUT ROWID;')
    if db.execute("SELECT 1 FROM stages WHERE name='paragraphs'").fetchone():return
    db.execute('DELETE FROM paragraphs');db.commit();counts=Counter();seen=0
    for loc,f in eligible_features(db,cache,manifest):
        counts.update(key for key,size in f['paragraphs']);seen+=1
        if seen%5000==0:
            db.executemany('INSERT INTO paragraphs VALUES (?,?) ON CONFLICT(key) DO UPDATE SET n=n+excluded.n',counts.items());counts.clear();db.commit()
        if seen%100000==0:print(f'Paragraph frequencies: {seen:,} unique documents',flush=True)
    if counts:db.executemany('INSERT INTO paragraphs VALUES (?,?) ON CONFLICT(key) DO UPDATE SET n=n+excluded.n',counts.items())
    db.execute('INSERT OR REPLACE INTO stages VALUES (?,?)',('paragraphs',json.dumps(dict(documents=seen))))
    db.commit()


def classify_corpus(db,cache,manifest):
    if db.execute("SELECT 1 FROM stages WHERE name='classified'").fetchone():return
    p=manifest['policy'];quantiles=read_json(cache/'population.json')['length_quantiles']
    populations=dict(db.execute('SELECT domain,COUNT(*) FROM eligible GROUP BY domain'))
    # Counts below the minimum cannot qualify for any domain's boilerplate
    # threshold. Materialize only potentially qualifying patterns, then finish
    # the read cursor before updates. This is exactly equivalent to per-record
    # SQL membership checks, but avoids millions of negative disk lookups.
    frequent_counts=dict(db.execute('SELECT key,n FROM paragraphs WHERE n>=?',(p['boilerplate_min_documents'],)))
    print(f'Caching {len(frequent_counts):,} potentially frequent paragraph patterns',flush=True)
    seen=0;updates=[];summary=Counter()
    for loc,f in eligible_features(db,cache,manifest):
        threshold=max(p['boilerplate_min_documents'],math.ceil(populations[f['domain']]*p['boilerplate_domain_fraction']))
        boiler=min(1,sum(size for key,size in f['paragraphs'] if frequent_counts.get(key,0)>=threshold)/max(1,f['length']))
        c=classify(f,boiler,quantiles,p)
        updates.append((c['pool'],c['rule'],c['length_bin'],c['high_score'],c['none_score'],boiler,c['unique_body_chars'],loc))
        summary[c['pool']]+=1;seen+=1
        if seen%2500==0:
            db.executemany('UPDATE eligible SET pool=?,rule=?,length_bin=?,high_score=?,none_score=?,boilerplate=?,unique_chars=? WHERE loc=?',updates)
            updates.clear();db.commit()
        if seen%100000==0:print(f'Heuristic classification: {seen:,}',flush=True)
    if updates:db.executemany('UPDATE eligible SET pool=?,rule=?,length_bin=?,high_score=?,none_score=?,boilerplate=?,unique_chars=? WHERE loc=?',updates)
    db.execute('CREATE INDEX IF NOT EXISTS eligible_strata ON eligible(pool,rule,source,length_bin,priority,loc)')
    db.execute('INSERT OR REPLACE INTO stages VALUES (?,?)',('classified',json.dumps(summary)));db.commit()
    print('Eligible heuristic pools:',dict(summary),flush=True)


class NearDuplicates:
    def __init__(self,p):self.p=p;self.index=defaultdict(list);self.items=[]

    def shingles(self,normal):
        words=normal.split();width=self.p['shingle_words']
        return {hashlib.blake2b(' '.join(words[i:i+width]).encode(),digest_size=8).digest() for i in range(max(1,len(words)-width+1))}

    def check(self,normal):
        if len(normal)<self.p['near_duplicate_min_chars']:return None,None
        full=self.shingles(normal);sketch=sorted(full)[:self.p['near_duplicate_sketch_size']]
        candidates={i for key in sketch[:self.p['near_duplicate_index_keys']] for i in self.index[key]}
        for i in candidates:
            other,other_sketch=self.items[i]
            if min(len(normal),len(other))<self.p['near_duplicate_jaccard']*max(len(normal),len(other)):continue
            bottom=sorted(set(sketch)|set(other_sketch))[:self.p['near_duplicate_sketch_size']]
            estimate=sum(x in sketch and x in other_sketch for x in bottom)/max(1,len(bottom))
            if estimate<self.p['near_duplicate_jaccard']-.15:continue
            other_full=self.shingles(other)
            similarity=len(full & other_full)/max(1,len(full | other_full))
            if similarity>=self.p['near_duplicate_jaccard']:return i,similarity
        return None,(normal,sketch)

    def add(self,item):
        if not item:return
        index=len(self.items);self.items.append(item)
        for key in item[1][:self.p['near_duplicate_index_keys']]:
            if len(self.index[key])<self.p['near_duplicate_bucket_limit']:self.index[key].append(index)


class Selection:
    def __init__(self,db,cache,manifest):
        self.db=db;self.cache=cache;self.manifest=manifest;self.p=manifest['policy']
        self.guard=LiteralGuard(unpacked((cache/'protected.json.zlib').read_bytes()),self.p,final=True)
        self.near=NearDuplicates(self.p);self.selected=[];self.keys=set();self.site_counts=Counter();self.wiki_short=0
        self.rejections=Counter();self.fallbacks=Counter();self.handles={}
        self.quantiles=read_json(cache/'population.json')['length_quantiles']

    def read(self,loc):
        file,row=loc.rsplit(':',1);stem=Path(file).stem
        if stem not in self.handles:self.handles[stem]=sqlite3.connect(self.cache/'shards'/(stem+'.sqlite'))
        f,payload=self.handles[stem].execute('SELECT features,payload FROM docs WHERE rowno=?',(int(row),)).fetchone()
        return unpacked(f),unpacked(payload)

    def accept(self,loc,requested_pool,enforce_caps=True):
        if loc in self.keys:return False
        values=self.db.execute('SELECT site,length_bin,pool,rule,boilerplate FROM eligible WHERE loc=?',(loc,)).fetchone()
        site,length_bin,actual_pool,rule,boiler=values
        total=sum(self.p['pools'].values());cap=math.floor(total*self.p['domain_cap_fraction'])
        if enforce_caps and (self.site_counts[site]>=cap or (site=='wikipedia.org' and self.site_counts[site]>=self.p['wikipedia_cap'])):
            self.rejections['domain_or_wikipedia_cap']+=1;return False
        if enforce_caps and site=='wikipedia.org' and length_bin=='short' and self.wiki_short+1>self.p['wikipedia_short_fraction']*(self.site_counts[site]+1):
            self.rejections['wikipedia_short_preference']+=1;return False
        f,record=self.read(loc);normal=visible_markdown(record['text'])
        reason=self.guard.reason(record,normal)
        if reason:self.rejections['final_'+reason]+=1;return False
        duplicate,item=self.near.check(normal)
        if duplicate is not None:self.rejections['sample_near_duplicate']+=1;return False
        c=classify(f,boiler,self.quantiles,self.p)
        if actual_pool!=requested_pool and requested_pool!='random_control':self.fallbacks[requested_pool+' <- '+actual_pool]+=1
        out=dict(record)
        if self.p.get('high_rule_expansion'):
            out.update(high_candidate_tier=c.get('high_candidate_tier'),
                educational_terms_prefix=f['educational_terms_prefix'])
        out.update(sampling_pool=requested_pool,eligible_heuristic_pool=actual_pool,
            sampling_rule=rule,sampling_reasons=c['signals'],high_candidate_score=c['high_score'],
            none_candidate_score=c['none_score'],domain=f['domain'],domain_cap_group=site,
            normalized_length=len(normal),length_bin=length_bin,boilerplate_fraction=boiler,
            unique_body_chars=c['unique_body_chars'],link_density=f['link_density'],
            repeated_line_fraction=f['repetition'],educational_terms=f['educational_terms'],
            commercial_terms=f['commercial_terms'],administrative_terms=f['administrative_terms'],
            wikipedia_non_article=f['wiki_non_article'],tatar_character_fraction=f['tatar_character_fraction'],
            source_locator=loc,normalized_text_sha256=digest(normal),
            golden_exclusion_checks=dict(known_ids='passed',url_aliases='passed',exact_text='passed',literal_passages='passed',connected_record_quarantine='passed'),
            sampling_seed=self.p['seed'])
        self.selected.append(out);self.keys.add(loc);self.site_counts[site]+=1
        if site=='wikipedia.org' and length_bin=='short':self.wiki_short+=1
        self.near.add(item)
        return True

    def fill(self,requested,actual,budget):
        strata=[(rule,source,length_bin,n) for rule,source,length_bin,n in self.db.execute(
            'SELECT rule,source,length_bin,COUNT(*) FROM eligible WHERE pool=? GROUP BY rule,source,length_bin',(actual,))]
        queues={};last={};active={(r,s,l):n for r,s,l,n in strata};counts=Counter();rules=Counter();sources=Counter();lengths=Counter();added=0
        while active and added<budget:
            key=min(active,key=lambda k:(
                self.p['stratum_rule_weight']*(rules[k[0]]+1)+
                self.p['stratum_source_weight']*(sources[k[1]]+1)+
                self.p['stratum_length_weight']*(lengths[k[2]]+1)+
                (counts[k]+1)/math.sqrt(active[k]),k))
            if not queues.get(key):
                prior,lastloc=last.get(key,(-1,''))
                rows=self.db.execute('''SELECT loc,priority FROM eligible WHERE pool=? AND rule=? AND source=? AND length_bin=?
                    AND (priority>? OR (priority=? AND loc>?)) ORDER BY priority,loc LIMIT ?''',
                    (actual,*key,prior,prior,lastloc,self.p['candidate_buffer_per_stratum'])).fetchall()
                if not rows:del active[key];continue
                queues[key]=deque(rows);last[key]=(rows[-1][1],rows[-1][0])
            loc,priority=queues[key].popleft()
            if self.accept(loc,requested):
                added+=1;counts[key]+=1;rules[key[0]]+=1;sources[key[1]]+=1;lengths[key[2]]+=1
                if added%500==0:print(f'{requested}: {added:,}/{budget:,}',flush=True)
        return added


def select(db,cache,manifest):
    p=manifest['policy'];selector=Selection(db,cache,manifest)
    print('Drawing heuristic-independent random control first',flush=True)
    for (loc,) in db.execute('SELECT loc FROM eligible ORDER BY priority,loc'):
        selector.accept(loc,'random_control',enforce_caps=False)
        if len(selector.selected)>=p['pools']['random_control']:break
    for pool in ['high_candidates','none_candidates','uncertain']:
        budget=p['pools'][pool];count=selector.fill(pool,pool,budget)
        for fallback in p['pool_fallbacks'][pool]:
            if count>=budget:break
            count+=selector.fill(pool,fallback,budget-count)
        if count<budget:raise RuntimeError(f'Could fill only {count}/{budget} in {pool}; adjust configured preferences explicitly.')
    expected=sum(p['pools'].values())
    assert len(selector.selected)==expected
    assert dict(Counter(r['sampling_pool'] for r in selector.selected))==p['pools']
    assert max(selector.site_counts.values())<=math.floor(expected*p['domain_cap_fraction'])
    assert selector.site_counts['wikipedia.org']<=p['wikipedia_cap']
    if selector.site_counts['wikipedia.org']:
        assert selector.wiki_short/selector.site_counts['wikipedia.org']<=p['wikipedia_short_fraction']
    assert len({r['normalized_text_sha256'] for r in selector.selected})==expected
    output=ROOT/p['output_dir'];output.mkdir(parents=True,exist_ok=True)
    selector.selected.sort(key=lambda r:stable_priority(p['seed'],r['source_locator']+':output'))
    pq.write_table(pa.Table.from_pylist(selector.selected),output/'sample.parquet',compression='zstd')
    with (output/'sample.jsonl').open('w') as f:
        for row in selector.selected:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    write_json(output/'sample.json',selector.selected)
    write_json(output/'sampling_policy.json',p)
    population=read_json(cache/'population.json')
    summary=dict(created_at=datetime.now(timezone.utc).isoformat(),sample_size=expected,
        population=population,pool_counts=dict(Counter(r['sampling_pool'] for r in selector.selected)),
        actual_heuristic_pool_counts=dict(Counter(r['eligible_heuristic_pool'] for r in selector.selected)),
        domain_counts=dict(Counter(r['domain'] for r in selector.selected).most_common()),
        domain_cap_group_counts=dict(selector.site_counts),source_counts=dict(Counter(r.get('source') for r in selector.selected)),
        length_counts=dict(Counter(r['length_bin'] for r in selector.selected)),
        wikipedia_short=selector.wiki_short,wikipedia_total=selector.site_counts['wikipedia.org'],
        selection_rejections=dict(selector.rejections),fallbacks=dict(selector.fallbacks),
        semantic_similarity_used=False,llm_calls=0,
        limitations=[
            'Sampling pools are heuristic selection intents, not educational labels.',
            'The random control follows a uniform stable random ordering of exact/compact/URL/ID-deduplicated records, followed by selected-sample near-duplicate and final literal leakage rejection. It is not a simple random sample over globally resolved near-duplicate clusters.',
            'Literal leakage and near-duplicate screening are approximate; transformed copies without surviving anchors can be missed.',
            'Boilerplate is estimated from repeated normalized 40–800-character raw Markdown lines within domains; prose structure and lexical rules are heuristics.',
            'Known candidate variants are excluded conservatively even where the earlier mapping was weak. The existing FineWeb-test guard is additionally reserved.'])
    write_json(output/'summary.json',summary)
    write_json(output/'manifest.json',manifest)
    lines=['# Heuristic crawl-res annotation sample','',f'**{expected:,} documents** from all **{population["scanned"]:,} records** at the pinned crawl-res revision. Full original texts and metadata are retained. No LLMs, embeddings or saved model predictions were used for selection.','',
        '| Pool | Selected |','|---|---:|']
    lines += [f'| {pool} | {count} |' for pool,count in summary['pool_counts'].items()]
    lines += ['',f'Eligible exact/compact/URL/ID-deduplicated records: {population["eligible_unique"]:,}. Protected records: {population["protected"]:,}. Corpus length boundaries: {population["length_quantiles"]}.', '',
        f'Wikipedia: {summary["wikipedia_total"]:,}, including {summary["wikipedia_short"]:,} short texts. Largest domain cap group: {max(selector.site_counts.values()):,}.','',
        'Random control is drawn first without educational heuristics. Targeted pools balance rule, source and length strata, with stable random ordering within strata. Primary pool and actual heuristic eligibility are both recorded.','',
        '## Fallbacks and limitations','',json.dumps(summary['fallbacks'],ensure_ascii=False),'']
    lines += ['- '+item for item in summary['limitations']]
    lines += ['', 'Files: `sample.parquet`, `sample.jsonl`, `sample.json`, `sampling_policy.json`, `manifest.json`, `summary.json`. All text is untruncated. The diagnostic review pack is not additional sampled data.','']
    (output/'README.md').write_text('\n'.join(lines))
    review=[]
    for pool in p['pools']:
        subset=[r for r in selector.selected if r['sampling_pool']==pool]
        review.extend(sorted(subset,key=lambda r:stable_priority(p['seed'],r['source_locator']+':review'))[:10])
    write_json(output/'diagnostic_review.json',review)
    print(json.dumps({key:summary[key] for key in ['sample_size','pool_counts','wikipedia_total','wikipedia_short','fallbacks']},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['profile','catalog','paragraphs','classify','select','all'],default='all',nargs='?')
    parser.add_argument('--policy',type=Path,default=ROOT/'sampling/configs/crawlres_10k.json')
    args=parser.parse_args();p=read_json(args.policy)
    assert sum(p['pools'].values())>0 and all(isinstance(n,int) and n>=0 for n in p['pools'].values())
    cache,manifest=prepare(p)
    if args.stage in ['profile','all']:profile(cache,manifest)
    if args.stage=='profile':return
    db=catalog(cache,manifest)
    if args.stage=='catalog':return
    if args.stage in ['paragraphs','classify','select','all']:paragraph_profile(db,cache,manifest)
    if args.stage=='paragraphs':return
    if args.stage in ['classify','select','all']:classify_corpus(db,cache,manifest)
    if args.stage=='classify':return
    select(db,cache,manifest)


if __name__=='__main__':main()
