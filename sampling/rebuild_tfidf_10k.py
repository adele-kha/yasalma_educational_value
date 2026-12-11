"""Rebuild the HF 10k from exact pairs using a development-only TF-IDF ranker."""
import argparse
from collections import Counter,defaultdict,deque
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import warnings

import joblib
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi,HfFileSystem,CommitOperationAdd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

import sample_exact_crawlres as exact

ROOT=exact.ROOT
REPORT=ROOT/'sampling/reports/crawlres_10k_tfidf'
sys.path.insert(0,str(ROOT/'annotation/sampling_classifier'))
import experiment as ml
from sample_crawlres import catalog,paragraph_profile,classify_corpus,Selection,NearDuplicates
from pipeline import unpacked
from text_utils import canonical,visible_markdown,digest

LABELS=ml.LABELS


def pilot_rows():
    rows=[]
    for number in range(1,6):
        path=ROOT/f'annotation/heuristic_pilot/data/round_{number:02d}_annotated.parquet'
        for r in pq.read_table(path).to_pylist():rows.append(dict(r,pilot_round=number))
    assert len(rows)==len({r['id'] for r in rows})==500
    return rows


def model_manifest(cache,p):
    files=[Path(__file__),ROOT/'sampling/configs/crawlres_10k_tfidf.json',
        ROOT/p['model_training_source'],ROOT/'annotation/sampling_classifier/reports/holdout_manifest.json',
        ROOT/'annotation/sampling_classifier/reports/duplicate_groups.json',
        ROOT/'annotation/sampling_classifier/reports/experiment_manifest.json',
        ROOT/'annotation/sampling_classifier/experiment.py']
    files += [ROOT/f'annotation/heuristic_pilot/data/round_{n:02d}_annotated.parquet' for n in range(1,6)]
    state=dict(files_sha256={str(path.relative_to(ROOT)):exact.file_hash(path) for path in files},policy=p,
        method='TF-IDF char_wb 3-5 + class-balanced LR; combined development labels only; no heuristic predictors or new Qwen calls.')
    path=cache/'model_sampling_manifest.json'
    if path.exists():assert exact.read_json(path)==state,'Model/sampling inputs changed.'
    else:exact.save(path,state)
    exact.save(REPORT/'model_sampling_manifest.json',state)
    return state


def train(cache,p):
    path=cache/'model.joblib'
    if path.exists():return joblib.load(path)
    baseline=ml.read(ml.BASE/'config.json');original=ml.read(ml.BASE/'reports/experiment_manifest.json')
    assert baseline==original['config'] and original['code_sha256']==exact.file_hash(ml.BASE/'experiment.py')
    assert original['input_sha256']==exact.file_hash(ROOT/p['model_training_source'])
    rows=ml.load_rows(baseline);lookup={r['id']:i for i,r in enumerate(rows)};uf=ml.UnionFind(len(rows))
    for edge in ml.read(ml.BASE/'reports/duplicate_groups.json')['edges']:uf.union(lookup[edge['a']],lookup[edge['b']])
    reserved=set(ml.read(ml.BASE/'reports/holdout_manifest.json')['reserved_ids'])
    indices=[i for i,r in enumerate(rows) if r['label'] and r['id'] not in reserved]
    protected_groups={uf.find(i) for i,r in enumerate(rows) if r['id'] in reserved}
    assert not {uf.find(i) for i in indices}&protected_groups
    sizes=Counter(uf.find(i) for i in indices)
    weights=np.array([(p['model_pilot_weight'] if rows[i]['source']=='pilot' else 1)/sizes[uf.find(i)] for i in indices])
    vector=TfidfVectorizer(analyzer='char_wb',ngram_range=tuple(p['model_ngram_range']),min_df=p['model_min_df'],
        max_features=p['model_max_features'],sublinear_tf=True,dtype=np.float32)
    x=vector.fit_transform([rows[i]['model_text'] for i in indices])
    model=LogisticRegression(C=p['model_C'],max_iter=p['model_max_iter'],class_weight='balanced',solver='lbfgs',tol=1e-3)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always',ConvergenceWarning);model.fit(x,[rows[i]['label'] for i in indices],sample_weight=weights)
    if any(isinstance(w.message,ConvergenceWarning) for w in caught):raise RuntimeError('Model did not converge')
    assert Counter(rows[i]['source'] for i in indices)==dict(golden=1243,pilot=500)
    state=dict(vector=vector,model=model)
    joblib.dump(state,path)
    exact.save(REPORT/'training.json',dict(training_rows=len(indices),source_counts=dict(Counter(rows[i]['source'] for i in indices)),
        class_counts=dict(Counter(rows[i]['label'] for i in indices)),reserved_golden=311,holdout_used=False,
        training_ids=[rows[i]['id'] for i in indices],features=len(vector.vocabulary_),classes=list(model.classes_),
        probabilities_calibrated=False,llm_calls=0))
    print('Trained TF-IDF + LR on',len(indices),'development records',flush=True)
    return state


def predict(model,texts):
    clean=[re.sub(r'https?://\S+|www\.\S+',' ',text,flags=re.I) for text in texts]
    values=ml.aligned_probabilities(model['model'],model['vector'].transform(clean))
    return values/values.sum(axis=1,keepdims=True)


def score(db,cache,manifest,p):
    model=train(cache,p);fixed={r['id'] for r in pilot_rows()}
    db.execute('''CREATE TABLE IF NOT EXISTS scores(loc TEXT PRIMARY KEY,p_none REAL,p_mid REAL,p_high REAL,p_problem REAL,
        predicted TEXT,entropy REAL,fixed INTEGER)''');db.commit()
    if db.execute("SELECT 1 FROM stages WHERE name='tfidf_scored'").fetchone():return
    for file in manifest['crawl']['files']:
        lower=file['path']+':';upper=file['path']+';'
        needed={loc for (loc,) in db.execute('SELECT loc FROM eligible WHERE loc>=? AND loc<? AND loc NOT IN (SELECT loc FROM scores)',(lower,upper)).fetchall()}
        source=sqlite3.connect(cache/'shards'/(Path(file['path']).stem+'.sqlite'));batch=[]
        def flush():
            if not batch:return
            probabilities=predict(model,[r['fineweb_text'] for loc,r in batch]);updates=[]
            for (loc,r),values in zip(batch,probabilities):
                entropy=float(-np.sum(values*np.log(np.clip(values,1e-12,1))))
                updates.append((loc,*map(float,values),LABELS[int(values.argmax())],entropy,int(r['id'] in fixed)))
            db.executemany('INSERT INTO scores VALUES (?,?,?,?,?,?,?,?)',updates);db.commit();batch.clear()
        for loc,payload in source.execute('SELECT loc,payload FROM docs WHERE payload IS NOT NULL ORDER BY rowno'):
            if loc in needed:
                batch.append((loc,unpacked(payload)))
                if len(batch)>=p['scoring_batch_size']:flush()
        flush();source.close()
        print('Scored',file['path'],flush=True)
    n=db.execute('SELECT COUNT(*) FROM eligible').fetchone()[0]
    assert db.execute('SELECT COUNT(*) FROM scores').fetchone()[0]==n
    assert db.execute('SELECT SUM(fixed) FROM scores').fetchone()[0]==500
    for column in ['p_none','p_mid','p_high','p_problem','entropy']:db.execute(f'CREATE INDEX IF NOT EXISTS score_{column} ON scores({column} DESC)')
    summary=dict(scored=n,fixed_pilot=500,fresh_candidates=n-500,predicted_classes=dict(db.execute('SELECT predicted,COUNT(*) FROM scores GROUP BY predicted')),
        source_counts=dict(db.execute('SELECT source,COUNT(*) FROM eligible GROUP BY source')),score_quantiles={})
    for column in ['p_none','p_mid','p_high','p_problem']:
        summary['score_quantiles'][column]={str(q):db.execute(f'SELECT {column} FROM scores ORDER BY {column} LIMIT 1 OFFSET ?',(int((n-1)*q),)).fetchone()[0] for q in [.1,.5,.9,.95,.99]}
    db.execute('INSERT INTO stages VALUES(?,?)',('tfidf_scored',json.dumps(summary)));db.commit();exact.save(REPORT/'score_inventory.json',summary)


def choose(db,cache,manifest,p):
    selector=Selection(db,cache,manifest)
    selector.near=NearDuplicates(dict(p,near_duplicate_index_keys=p['audit_near_duplicate_index_keys'],near_duplicate_bucket_limit=p['audit_near_duplicate_bucket_limit']))
    fixed=pilot_rows();fixed.sort(key=lambda r:r['id'])
    seen_fineweb=set()
    for r in fixed:
        loc=r['mapping_locator'];current=db.execute('SELECT id FROM eligible WHERE loc=?',(loc,)).fetchone()
        assert current and current[0]==r['id'],'Fixed pilot no longer eligible: '+r['id']
        assert r['fineweb_id'] not in seen_fineweb;seen_fineweb.add(r['fineweb_id'])
        assert selector.accept(loc,'fixed_pilot',enforce_caps=False),'Pilot failed guard/near checks: '+r['id']
        out=selector.selected[-1]
        for key in ['fineweb_text','crawl_res_text','fineweb_id','upstream_fineweb_id','url']:assert exact.equivalent(out.get(key),r.get(key)),key
        out.update(pilot_round=r['pilot_round'],pilot_stratum=r['pilot_stratum'],previous_sampling_pool=r['sampling_pool'],
            qwen_label=r['qwen_label'],qwen_reason=r['qwen_reason'],qwen_three_class=r['qwen_three_class'],qwen_four_class=r['qwen_four_class'],
            qwen_model='Qwen/Qwen3.8-27B',annotation_status='qwen_existing')
    source_population=dict(db.execute('SELECT source,COUNT(*) FROM eligible GROUP BY source'))
    length_population=dict(db.execute('SELECT length_bin,COUNT(*) FROM eligible GROUP BY length_bin'))
    source_counts=Counter(r.get('source') or '(missing)' for r in selector.selected)
    length_counts=Counter(r['length_bin'] for r in selector.selected)
    def accept(loc,pool):
        if loc in selector.keys:return False
        _,candidate=selector.read(loc)
        if candidate['fineweb_id'] in seen_fineweb:
            selector.rejections['repeated_fineweb_id']+=1;return False
        if not selector.accept(loc,pool):return False
        seen_fineweb.add(candidate['fineweb_id'])
        r=selector.selected[-1];source_counts[r.get('source') or '(missing)']+=1;length_counts[r['length_bin']]+=1
        r.update(annotation_status='unannotated',qwen_label=None,qwen_reason=None,qwen_three_class=None,qwen_four_class=None,qwen_model=None,
            pilot_round=None,pilot_stratum=None,previous_sampling_pool=None)
        return True
    def ranked(pool,column,budget,condition="s.predicted!='Problematic Content'"):
        added=0
        cursor=db.execute(f'''SELECT e.loc,e.source,e.length_bin FROM eligible e JOIN scores s ON e.loc=s.loc
            WHERE s.fixed=0 AND {condition} ORDER BY s.{column} DESC,e.priority,e.loc''')
        while added<budget:
            band=cursor.fetchmany(p['ranking_band_size'])
            if not band:break
            buckets=defaultdict(deque)
            for loc,source,length in band:buckets[source,length].append(loc)
            while buckets and added<budget:
                key=min(buckets,key=lambda k:(source_counts[k[0]]/math.sqrt(source_population[k[0]])+
                    length_counts[k[1]]/math.sqrt(length_population[k[1]]),k))
                loc=buckets[key].popleft()
                if not buckets[key]:del buckets[key]
                if accept(loc,pool):
                    added+=1
                    if added%500==0:print(pool,added,'/',budget,flush=True)
        if added!=budget:raise RuntimeError(f'Cannot fill {pool}: {added}/{budget}; no cap or matching relaxation permitted')
        return added
    # Repair any Wikipedia short-fraction imbalance introduced by keeping a
    # fixed subset intact. These required long articles count toward mid slots.
    repair=0
    if selector.site_counts['wikipedia.org'] and selector.wiki_short/selector.site_counts['wikipedia.org']>p['wikipedia_short_fraction']:
        for (loc,) in db.execute("SELECT e.loc FROM eligible e JOIN scores s ON e.loc=s.loc WHERE e.site='wikipedia.org' AND e.length_bin!='short' AND s.fixed=0 ORDER BY s.p_mid DESC,e.priority"):
            if accept(loc,'minimal_basic_ranked'):repair+=1
            if selector.wiki_short/selector.site_counts['wikipedia.org']<=p['wikipedia_short_fraction']:break
        assert selector.wiki_short/selector.site_counts['wikipedia.org']<=p['wikipedia_short_fraction']
    count=0
    for (loc,) in db.execute('SELECT e.loc FROM eligible e JOIN scores s ON e.loc=s.loc WHERE s.fixed=0 ORDER BY e.priority,e.loc'):
        if accept(loc,'random_control'):count+=1
        if count==p['pools']['random_control']:break
    assert count==p['pools']['random_control']
    ranked('problematic_diagnostic','p_problem',p['pools']['problematic_diagnostic'],"1=1")
    ranked('good_excellent_ranked','p_high',p['pools']['good_excellent_ranked'])
    ranked('none_ranked','p_none',p['pools']['none_ranked'])
    ranked('minimal_basic_ranked','p_mid',p['pools']['minimal_basic_ranked']-repair)
    ranked('uncertainty','entropy',p['pools']['uncertainty'])
    assert len(selector.selected)==10000 and dict(Counter(r['sampling_pool'] for r in selector.selected))==p['pools']
    assert max(selector.site_counts.values())<=10000*p['domain_cap_fraction']
    assert selector.site_counts['wikipedia.org']<=p['wikipedia_cap']
    assert not selector.site_counts['wikipedia.org'] or selector.wiki_short/selector.site_counts['wikipedia.org']<=p['wikipedia_short_fraction']
    for r in selector.selected:
        values=db.execute('SELECT p_none,p_mid,p_high,p_problem,predicted,entropy FROM scores WHERE loc=?',(r['mapping_locator'],)).fetchone()
        r.update(dict(zip(['model_score_none','model_score_minimal_basic','model_score_good_excellent','model_score_problematic','model_predicted_class','model_uncertainty_entropy'],values)))
        r['model_score_scope']='in_sample_pilot' if r['annotation_status']=='qwen_existing' else 'out_of_training'
        r['model_name']='tfidf_char_logistic_regression'
        r['sampling_seed']=p['seed']
    return selector


def verify_mapping_file(file,wanted,p):
    fs=HfFileSystem();checked=0
    with fs.open(f'datasets/{p["mapped_repo"]}@{p["mapped_revision"]}/{file}','rb') as handle:
        parquet=pq.ParquetFile(handle);offset=0
        for group in range(parquet.num_row_groups):
            end=offset+parquet.metadata.row_group(group).num_rows;positions=sorted(i for i in wanted if offset<=i<end)
            if positions:
                current=parquet.read_row_group(group).take(pa.array([i-offset for i in positions],pa.int64())).to_pylist()
                for number,row in zip(positions,current):
                    r=wanted[number]
                    expected=dict(fineweb_id=r['fineweb_id'],fineweb_text=r['fineweb_text'],fineweb_urls=r['fineweb_urls'],
                        upstream_fineweb_id=r['upstream_fineweb_id'],upstream_fineweb_url=r['upstream_fineweb_url'],crawl_res_id=r['id'],
                        crawl_res_url=r.get('url'),crawl_res_text=r['crawl_res_text'],match_label='exact_match',mapping_direction='paired')
                    assert exact.equivalent(row,expected),(file,number);checked+=1
            offset=end
    return checked


def audit(selector,cache,manifest,p):
    ids=set();fineweb_ids=set();hashes=set();urls=set();compacts=set();files={}
    near=NearDuplicates(dict(p,near_duplicate_index_keys=p['audit_near_duplicate_index_keys'],near_duplicate_bucket_limit=p['audit_near_duplicate_bucket_limit']))
    for r in selector.selected:
        normal=visible_markdown(r['text']);assert normal==canonical(r['fineweb_text']) and r['match_label']=='exact_match'
        h=digest(normal);compact=digest(normal.replace(' ',''));url=exact.dedup_url(r.get('url'))
        assert r['id'] not in ids and r['fineweb_id'] not in fineweb_ids and h not in hashes and compact not in compacts
        if url:assert url not in urls;urls.add(url)
        ids.add(r['id']);fineweb_ids.add(r['fineweb_id']);hashes.add(h);compacts.add(compact)
        assert selector.guard.reason(r,normal) is None
        duplicate,item=near.check(normal);assert duplicate is None;near.add(item)
        _,original=selector.read(r['mapping_locator'])
        assert all(exact.equivalent(r[key],value) for key,value in original.items())
        if r['annotation_status']=='unannotated':assert r['qwen_label'] is None and r['qwen_reason'] is None
        file,number=r['mapping_locator'].rsplit(':',1);files.setdefault(file,{})[int(number)]=r
    fixed={r['id'] for r in pilot_rows()};assert fixed<ids
    assert sum(r['annotation_status']=='qwen_existing' for r in selector.selected)==500
    checked=0
    with ThreadPoolExecutor(max_workers=p['mapping_audit_workers']) as executor:
        jobs=[executor.submit(verify_mapping_file,file,wanted,p) for file,wanted in files.items()]
        for future in as_completed(jobs):
            checked+=future.result();print('Current mapping verified:',checked,'/ 10000',flush=True)
    assert checked==10000
    result=dict(rows=10000,verified_current_mapping_rows=checked,exact_pairs=10000,unique_ids=len(ids),unique_fineweb_ids=len(fineweb_ids),unique_texts=len(hashes),
        fixed_pilot_preserved=500,fresh_unannotated=9500,near_duplicate_pairs_detected=0,golden_and_reserved_test_exclusions_passed=True,
        source_caps_passed=True,wikipedia_short_fraction_passed=True,new_llm_calls=0)
    exact.save(REPORT/'validation.json',result)
    return result


def export_sample(selector,cache,manifest,p,validation):
    rows=selector.selected
    for r in rows:r['text']=r['fineweb_text']
    rows.sort(key=lambda r:exact.stable_priority(p['seed'],r['id']+':tfidf-output'))
    keys=list(rows[0])+sorted(set().union(*(r.keys() for r in rows))-set(rows[0]))
    rows=[{key:r.get(key) for key in keys} for r in rows]
    output=ROOT/p['output_dir'];output.mkdir(parents=True,exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows),output/'sample.parquet',compression='zstd')
    assert exact.equivalent(pq.read_table(output/'sample.parquet').to_pylist(),rows)
    summary=dict(created_at=datetime.now(timezone.utc).isoformat(),sample_size=len(rows),pool_counts=dict(Counter(r['sampling_pool'] for r in rows)),
        annotation_status_counts=dict(Counter(r['annotation_status'] for r in rows)),predicted_classes=dict(Counter(r['model_predicted_class'] for r in rows)),
        domain_cap_groups=dict(selector.site_counts),source_counts=dict(Counter(r.get('source') for r in rows)),
        length_bins=dict(Counter(r['length_bin'] for r in rows)),wikipedia_total=selector.site_counts['wikipedia.org'],wikipedia_short=selector.wiki_short,
        predicted_classes_by_pool={pool:dict(Counter(r['model_predicted_class'] for r in rows if r['sampling_pool']==pool)) for pool in p['pools']},
        high_score_by_pool={pool:{str(q):float(np.quantile([r['model_score_good_excellent'] for r in rows if r['sampling_pool']==pool],q)) for q in [0,.5,1]} for pool in p['pools']},
        rejection_counts=dict(selector.rejections),population=exact.read_json(cache/'population.json'),sample_sha256=exact.file_hash(output/'sample.parquet'),validation=validation)
    exact.save(REPORT/'summary.json',summary);exact.save(REPORT/'sampling_policy.json',p)
    exact.save(REPORT/'selected_ids.json',[dict(id=r['id'],fineweb_id=r['fineweb_id'],mapping_locator=r['mapping_locator'],sampling_pool=r['sampling_pool'],
        annotation_status=r['annotation_status']) for r in rows])
    for connection in selector.handles.values():connection.close()
    return summary


def card(p,manifest,summary):
    training=exact.read_json(REPORT/'training.json');inventory=exact.read_json(REPORT/'score_inventory.json')
    guard=exact.read_json(REPORT/'guard_summary.json');population=summary['population']
    pools='\n'.join(f'| `{name}` | {n:,} |' for name,n in summary['pool_counts'].items())
    predicted='\n'.join(f'| {label} | {n:,} |' for label,n in summary['predicted_classes'].items())
    domains='\n'.join(f'| `{site}` | {n:,} |' for site,n in sorted(summary['domain_cap_groups'].items(),key=lambda x:(-x[1],x[0])))
    return f'''---
viewer: true
language:
- tt
task_categories:
- text-classification
tags:
- educational-value
- annotation
- tfidf
- exact-match
configs:
- config_name: default
  default: true
  data_files:
  - split: train
    path: sample.parquet
---

# Exact-matched crawl-res / FineWeb: model-guided 10k annotation subset

**10,000 Tatar documents**, all with verified `match_label = exact_match` between crawl-res Markdown and FineWeb plain text. This revision retains the **500 existing Qwen pilot texts** and replaces the other 9,500 with fresh selections guided by **character TF-IDF + logistic regression**, emphasizing higher educational value. **No new Qwen/LLM inference was run.**

`text` is the full **FineWeb plain text** for future annotation; `fineweb_text` is identical. `crawl_res_text` preserves the full original **Markdown**. Neither is truncated. `annotation_status` distinguishes **500 `qwen_existing`** rows from **9,500 `unannotated`** rows. `qwen_label`, `qwen_reason`, and merged Qwen fields contain only existing pilot annotations; they are null on the new 9,500. Model scores and predicted classes are separate sampling aids, **not Qwen annotations or human ground truth**.

## Population and exact counterparts

The source is the golden-excluded train portion of [{p['mapped_repo']}](https://huggingface.co/datasets/{p['mapped_repo']}/tree/{p['mapped_revision']}). All **142,520 exact pair rows** were profiled, leaving **{population['eligible_unique']:,} unique eligible records** after protected-record checks and ID/URL/canonical/compact deduplication. The model scored **{inventory['scored']:,} eligible records**, including the fixed 500; **{inventory['fresh_candidates']:,} fresh candidates** remained before selection-time checks.

Every selected pair was rechecked for equality of canonical visible word/number sequences (Markdown rendering, HTML unescaping, Unicode NFKC, case folding and normalization). Exact matching means normalized textual equality, not identical Markdown/plain-text bytes. All **10,000 full text pairs, IDs, URLs and match labels were checked again against the current pinned mapping** before upload. Original source metadata is recovered from the immutable full-schema ancestor `{p['metadata_revision']}`; retained values were verified unchanged by the mapping's schema projection.

## Classifier and leakage protection

The sampler uses **TF-IDF `char_wb` 3–5-grams**, maximum **{p['model_max_features']:,}** features, minimum document frequency **{p['model_min_df']}**, sublinear TF and L2 normalization; logistic regression uses **C={p['model_C']}**, class balancing and convergence checks. Raw URL strings are removed from text before vectorization. There are **no domain identities, heuristic scores, Qwen reasons or sampling-pool fields in the predictors**, and no heuristic late fusion.

Training uses **{training['source_counts']['golden']:,} non-holdout human-labeled golden texts** plus **{training['source_counts']['pilot']:,} Qwen-labeled pilot texts** with the established four-class merge: None / Minimal–Basic / Good–Excellent / Problematic Content. Pilot labels receive weight **{p['model_pilot_weight']}** relative to human labels, with inverse duplicate-group-size weighting. The **311 newly reserved golden holdout records and their connected groups are excluded from fitting**. The golden set has historically informed earlier research, so this is not a historically untouched benchmark.

Existing cross-validation gave the text-only combined model GE Precision@50 of **66% on the selected pilot under both duplicate-grouped and domain-disjoint tests**. This is development evidence on a small, biased Qwen-labeled sample, not a guarantee of 66% yield at thousands of new selections or on the full corpus. Class-balanced probabilities are **not calibrated class prevalences**. No actual-label balance is promised. Fixed pilot scores are in-sample, explicitly marked `model_score_scope = in_sample_pilot`; new rows are `out_of_training`.

## Sampling allocation and source diversity

| Sampling intent | Documents |
|---|---:|
{pools}

The 500 pilot IDs, exact text pairs and existing Qwen judgments are preserved. Fresh random controls are drawn first in seeded random order, subject to all exclusion/cap checks. A small Problematic diagnostic group is selected separately by its model score. Educational target groups rank by the corresponding model score and exclude records whose model argmax is Problematic. Uncertainty sampling ranks by four-class entropy. The ranked group name is a **selection intent**, not necessarily the model argmax, and never an assigned educational label.

Ranked candidates are processed in descending-score bands of **{p['ranking_band_size']}**, balancing original source collection and length bins within each band. This preserves value ranking approximately while increasing coverage of source/length strata. The seed is **{p['seed']}**. Length bins use the eligible corpus boundaries: short ≤{population['length_quantiles'][0]}, medium ≤{population['length_quantiles'][1]}, long above that. Duplicate or capped candidates are skipped; no exact-match, guard or cap constraint is relaxed to fill a quota.

All 10,000 rows, including the fixed pilot, share the original **10% domain-group cap (1,000)**. Wikipedia language hosts share one group and KPFU subdomains another. Wikipedia is capped at **{p['wikipedia_cap']}** rows with at most **{100*p['wikipedia_short_fraction']:.0f}% short**. Actual Wikipedia: **{summary['wikipedia_total']}**, short **{summary['wikipedia_short']}**. If retaining the fixed pilot creates a temporary Wikipedia short-ratio imbalance, additional non-short Wikipedia counterparts repair it and count against the Minimal–Basic selection quota.

## Golden/test exclusions and duplicates

The mapping's global golden quarantine is inherited. An additional literal guard protects all **{guard['golden_rows']:,} golden records**, their available Markdown, original IDs and URL aliases, plus **{guard['reserved_native_test_rows']:,} native FineWeb test records**. This excludes the entire golden set, not just the 311 training holdout texts. Exclusions propagate through connected IDs, URLs and canonical/compact hashes. Dense literal passage and partial-copy checks run again at selection and final audit; no semantic similarity is used.

Selected source IDs, FineWeb IDs, normalized URLs, canonical hashes and compact hashes are unique where present. Near-duplicate screening uses **5-word-shingle Jaccard ≥0.90**, including comparisons against all 500 fixed pilot texts. Both selection and final audit use a bounded 64-key / 2,048-entry retrieval index. Literal and near-duplicate retrieval are approximate; transformed copies can escape these checks. Random controls undergo these checks too and are not an unconstrained simple random sample.

## Model predictions in the final sample

These are **model argmax predictions**, not annotated class counts:

| Predicted class | Rows |
|---|---:|
{predicted}

## Columns

- `text`, `fineweb_text`, `crawl_res_text`: full plain text and original Markdown.
- Original crawl-res `id`, `url`, source metadata; `fineweb_id`, `fineweb_urls`, `upstream_fineweb_id`, `upstream_fineweb_url`: source identifiers and counterpart links.
- `match_label`, `mapping_direction`, `mapping_dataset`, `mapping_revision`, `mapping_locator`, `crawl_res_locator`, `source_locator`: exact linkage and immutable provenance.
- `annotation_status`, `qwen_label`, `qwen_reason`, `qwen_three_class`, `qwen_four_class`, `qwen_model`: existing annotations only, never populated by the lightweight model.
- `pilot_round`, `pilot_stratum`, `previous_sampling_pool`: fixed pilot provenance; null for fresh rows.
- `sampling_pool`: current selection intent. `eligible_heuristic_pool`, `high_candidate_tier`, old heuristic features/scores/reasons remain historical explanatory metadata and are not classifier inputs or new labels.
- `model_score_none`, `model_score_minimal_basic`, `model_score_good_excellent`, `model_score_problematic`, `model_predicted_class`, `model_uncertainty_entropy`, `model_name`, `model_score_scope`: transparent model guidance.
- Domain/cap group, normalized length/bin, hash, sampling seed, original lexical/structural features and passed exclusion checks: audit fields.

Only `sample.parquet` and this description are updated. Code, configuration, source checksums, training provenance, score inventory and validation reports are maintained in the project repository. Generated sample exports, model files and full candidate caches are removed locally after remote checksum and loader verification; existing golden/pilot research inputs are preserved.

## Final domain cap groups

| Group | Rows |
|---|---:|
{domains}
'''


def publish(cache,manifest,p):
    summary=exact.read_json(REPORT/'summary.json');source=ROOT/p['output_dir']/'sample.parquet'
    assert exact.file_hash(source)==summary['sample_sha256']
    description=card(p,manifest,summary);card_path=REPORT/'dataset_card.md';card_path.write_text(description)
    api=HfApi();receipt=cache/'upload_receipt.json'
    if receipt.exists():revision=exact.read_json(receipt)['revision']
    else:
        try:
            commit=exact.retry_hub(lambda:api.create_commit(p['target_repo'],repo_type='dataset',revision='main',parent_commit=manifest['target_parent_revision'],
                operations=[CommitOperationAdd(path_in_repo='sample.parquet',path_or_fileobj=source),CommitOperationAdd(path_in_repo='README.md',path_or_fileobj=card_path)],
                commit_message='Rebuild exact-matched 10k with TF-IDF ranking and preserve 500 Qwen pilots'),cache/'upload_wait.json')
            revision=commit.oid
        except Exception:
            info=api.dataset_info(p['target_repo'],files_metadata=True)
            files={r.rfilename:r for r in info.siblings}
            if not files['sample.parquet'].lfs or files['sample.parquet'].lfs.sha256!=summary['sample_sha256']:raise
            fs=HfFileSystem()
            with fs.open(f'datasets/{p["target_repo"]}@{info.sha}/README.md','rb') as handle:assert handle.read().decode()==description
            revision=info.sha
        exact.save(receipt,dict(revision=revision))
    info=exact.retry_hub(lambda:api.dataset_info(p['target_repo'],revision=revision,files_metadata=True));files={r.rfilename:r for r in info.siblings}
    assert files['sample.parquet'].lfs.sha256==summary['sample_sha256'] and files['sample.parquet'].size==source.stat().st_size
    assert set(files)<={'.gitattributes','sample.parquet','README.md'}
    fs=HfFileSystem()
    with fs.open(f'datasets/{p["target_repo"]}@{revision}/sample.parquet','rb') as handle:
        parquet=pq.ParquetFile(handle);assert parquet.metadata.num_rows==10000
        check=parquet.read(columns=['id','annotation_status','qwen_label','match_label']).to_pylist()
        assert len({r['id'] for r in check})==10000 and all(r['match_label']=='exact_match' for r in check)
        assert Counter(r['annotation_status'] for r in check)==dict(qwen_existing=500,unannotated=9500)
        assert sum(r['qwen_label'] is not None for r in check)==500
    # Test the actual published HF config as well as direct Parquet access.
    import tempfile
    from datasets import load_dataset
    with tempfile.TemporaryDirectory(prefix='hf-tfidf-loader-') as temporary:
        data=load_dataset(p['target_repo'],revision=revision,split='train',streaming=True,cache_dir=temporary)
        row=next(iter(data));assert row['text']==row['fineweb_text'] and row['crawl_res_text'] and row['match_label']=='exact_match'
    result=dict(repo_id=p['target_repo'],url=f'https://huggingface.co/datasets/{p["target_repo"]}',revision=revision,
        rows=10000,fixed_qwen_pilot=500,fresh_unannotated=9500,new_llm_calls=0,pool_counts=summary['pool_counts'],
        sample_sha256=summary['sample_sha256'],streaming_loader_verified=True,published_at=datetime.now(timezone.utc).isoformat())
    exact.save(REPORT/'publication.json',result)
    removed=[]
    for folder in [ROOT/p['output_dir'],cache]:
        assert folder.is_relative_to(ROOT) and not folder.is_symlink();shutil.rmtree(folder);removed.append(str(folder.relative_to(ROOT)))
    exact.save(REPORT/'cleanup.json',dict(removed=removed,existing_golden_and_pilot_inputs_preserved=True))
    print(json.dumps(result,indent=2),flush=True)


def policy():
    p=exact.load_policy(ROOT/'sampling/configs/crawlres_10k_exact.json')
    p.update(exact.read_json(ROOT/'sampling/configs/crawlres_10k_tfidf.json'))
    assert sum(p['pools'].values())==10000
    return p


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['profile','score','select','publish','all'],default='all',nargs='?')
    args=parser.parse_args();p=policy();exact.REPORT=REPORT
    cache,manifest=exact.prepare(p)
    if args.stage in ['profile','all']:exact.profile(cache,manifest)
    if args.stage=='profile':return
    model_manifest(cache,p)
    if args.stage in ['score','select','all']:
        db=catalog(cache,manifest);paragraph_profile(db,cache,manifest);classify_corpus(db,cache,manifest)
        exact.save(REPORT/'population.json',exact.read_json(cache/'population.json'))
        score(db,cache,manifest,p)
        if args.stage=='score':db.close();return
        selector=choose(db,cache,manifest,p);validation=audit(selector,cache,manifest,p)
        export_sample(selector,cache,manifest,p,validation);db.close()
    if args.stage in ['publish','all']:publish(cache,manifest,p)


if __name__=='__main__':
    with threadpool_limits(limits=1):main()
