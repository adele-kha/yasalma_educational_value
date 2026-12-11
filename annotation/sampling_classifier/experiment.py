"""Source-separated, duplicate-grouped CV for a non-LLM sampling classifier."""
import argparse
from collections import Counter,defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import warnings

import numpy as np
from scipy import sparse
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,confusion_matrix,f1_score,log_loss
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1]
sys.path.insert(0,str(ROOT/'sampling'))
from crawlres_features import FeatureExtractor,host_and_site,dedup_url
from text_utils import canonical

LABELS=['None','Minimal–Basic','Good–Excellent','Problematic Content']
FEATURES=['text_only','text_content','text_heuristics','domain_only','text_with_domain']
SETUPS=['golden_only','pilot_only','combined']


def read(path):return json.loads(path.read_text())


def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');temp.replace(path)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


class UnionFind:
    def __init__(self,n):self.parent=list(range(n))
    def find(self,i):
        while self.parent[i]!=i:self.parent[i]=self.parent[self.parent[i]];i=self.parent[i]
        return i
    def union(self,a,b):
        a=self.find(a);b=self.find(b)
        if a!=b:self.parent[max(a,b)]=min(a,b)


def load_rows(config):
    csv.field_size_limit(10000000)
    with (ROOT/config['input']).open(encoding='utf-8-sig',newline='') as handle:rows=list(csv.DictReader(handle))
    assert len(rows)==2057 and len({r['id'] for r in rows})==len(rows)
    for r in rows:
        r['label']=r['human_four_class'] if r['subset']=='golden' else r['qwen_four_class']
        assert r['label'] in LABELS+['']
        r['source']=r['subset'];r['site']=host_and_site(r['url'])[1]
        r['normal']=canonical(r['text'])
        r['model_text']=re.sub(r'https?://\S+|www\.\S+',' ',r['text'],flags=re.I)
    return rows


def duplicate_groups(rows,config):
    uf=UnionFind(len(rows));keys={};edges=[]
    for i,r in enumerate(rows):
        values=[('text',r['normal']),('compact',r['normal'].replace(' ','')),('fineweb',r['fineweb_id'])]
        urls=[r['url'],r['crawl_res_url']]+json.loads(r['fineweb_urls'] or '[]')
        values.extend(('url',dedup_url(url)) for url in urls if url)
        for kind,value in values:
            if not value:continue
            key=(kind,value)
            if key in keys:
                j=keys[key];uf.union(i,j);edges.append(dict(a=rows[j]['id'],b=r['id'],reason=kind))
            else:keys[key]=i
    # This vocabulary is used exclusively for label-free duplicate discovery,
    # never passed to a classifier or used for feature selection.
    index=TfidfVectorizer(analyzer='char',ngram_range=(5,5),min_df=1,max_features=120000,dtype=np.float32)
    x=index.fit_transform([r['normal'] for r in rows]);similarities=(x@x.T).tocoo()
    shingles=[]
    for r in rows:
        words=r['normal'].split();shingles.append({' '.join(words[j:j+5]) for j in range(max(1,len(words)-4))})
    candidates=0
    for a,b,cosine in zip(similarities.row,similarities.col,similarities.data):
        if a>=b or cosine<config['group_cosine_screen'] or uf.find(a)==uf.find(b):continue
        if min(len(rows[a]['normal']),len(rows[b]['normal']))<config['group_min_chars']:continue
        candidates+=1;left,right=shingles[a],shingles[b]
        overlap=len(left&right);jaccard=overlap/max(1,len(left|right));containment=overlap/max(1,min(len(left),len(right)))
        if jaccard>=config['group_jaccard'] or containment>=config['group_containment']:
            uf.union(a,b);edges.append(dict(a=rows[a]['id'],b=rows[b]['id'],reason='literal_near_or_partial',
                jaccard=jaccard,containment=containment))
    groups=np.array([uf.find(i) for i in range(len(rows))])
    return groups,dict(groups=len(set(groups)),size_distribution=dict(Counter(Counter(groups).values())),
        screened_pairs=candidates,edges=edges,approximation='All-pairs character TF-IDF cosine screen >=0.6 then exact 5-word-shingle checks. Screen can miss transformed copies; URL/text/ID unions are also applied.')


def freeze_holdout(rows,groups,config):
    path=BASE/'reports/holdout_manifest.json'
    valid=np.array([i for i,r in enumerate(rows) if r['source']=='golden' and r['label']])
    y=np.array([rows[i]['label'] for i in valid]);n=round(1/config['holdout_fraction'])
    split=StratifiedGroupKFold(n_splits=n,shuffle=True,random_state=config['seed'])
    _,test=next(split.split(valid,y,groups[valid]));protected=set(groups[valid[test]])
    ids=sorted(r['id'] for i,r in enumerate(rows) if groups[i] in protected)
    manifest=dict(input_sha256=sha(ROOT/config['input']),seed=config['seed'],grouping_config={k:v for k,v in config.items() if k.startswith('group_')},
        reserved_ids=ids,golden_reserved=sum(r['source']=='golden' for i,r in enumerate(rows) if groups[i] in protected),
        pilot_reserved=sum(r['source']=='pilot' for i,r in enumerate(rows) if groups[i] in protected),
        historical_caveat='Newly reserved for this experiment only; the golden set previously informed prompt/heuristic/model development. Not a historically untouched benchmark.',
        rule='No reserved group enters CV, fitting, tuning, ablations, candidate-model fitting or yield estimation. No holdout predictions are generated.')
    if path.exists():assert read(path)==manifest,'Holdout inputs changed; do not overwrite the frozen holdout.'
    else:save(path,manifest)
    dev=np.array([i for i,r in enumerate(rows) if groups[i] not in protected and r['label']])
    assert not set(groups[dev])&protected
    return dev,manifest


def local_features(rows):
    policy=read(ROOT/'sampling/configs/crawlres_10k.json');policy.update(read(ROOT/'sampling/configs/crawlres_10k_exact.json'))
    extractor=FeatureExtractor(policy);content=[];metadata=[];domains=[]
    for r in rows:
        # Same representation for both sources: plain text and FineWeb URL.
        # No Qwen reasons, human votes, sampling strata or source tags enter X.
        f=extractor.extract(dict(text=r['text'],url=r['url']),r['normal'])
        numeric={k:float(f[k]) for k in ['link_density','repetition','short_line_fraction','tatar_character_fraction']}
        for key in ['length','substantial_paragraphs','sentences']:numeric['log_'+key]=math.log1p(f[key])
        for key in ['educational_terms','educational_terms_prefix','commercial_terms','administrative_terms','navigation_terms','suspicious_terms']:
            numeric['log_'+key]=math.log1p(len(f[key]))
        numeric['digit_fraction']=sum(c.isdigit() for c in r['text'])/max(1,len(r['text']))
        numeric['log_lines']=math.log1p(len(r['text'].splitlines()))
        content.append(numeric)
        metadata.append(dict(educational_domain=f['domain'] in policy['high_domains'],reference_domain=f['domain'] in policy['basic_domains'],
            exploratory_domain=f['domain'] in policy['exploratory_domains'] or f['domain'].endswith(('.narod.ru','.ucoz.ru')),
            wikipedia=f['wikipedia'],wiki_non_article=f['wiki_non_article'],news_path=f['news_path'],
            administrative_path=f['administrative_path'],tt_subdomain=f['tt_subdomain']))
        domains.append({'site':r['site']})
    return content,metadata,domains


def folds_for(rows,dev,groups,config,scheme):
    g=groups[dev].copy()
    if scheme=='source_disjoint':
        uf=UnionFind(len(dev));lookup={}
        for j,i in enumerate(dev):
            for key in [('duplicate',int(groups[i]))]+([('site',rows[i]['site'])] if rows[i]['site']!='(missing)' else []):
                if key in lookup:uf.union(j,lookup[key])
                else:lookup[key]=j
        g=np.array([uf.find(j) for j in range(len(dev))])
    y=np.array([rows[i]['label'] for i in dev]);split=StratifiedGroupKFold(n_splits=config['folds'],shuffle=True,random_state=config['seed']+1)
    result=[]
    for train,test in split.split(dev,y,g):
        train,test=dev[train],dev[test]
        assert not set(groups[train])&set(groups[test])
        if scheme=='source_disjoint':assert not {rows[i]['site'] for i in train if rows[i]['site']!='(missing)'}&{rows[i]['site'] for i in test if rows[i]['site']!='(missing)'}
        result.append((train,test))
    assert sorted(int(i) for _,test in result for i in test)==sorted(dev.tolist())
    return result


def make_matrices(rows,train,test,config,features):
    content,metadata,domains=features
    vector=TfidfVectorizer(analyzer='char_wb',ngram_range=tuple(config['ngram_range']),min_df=config['min_df'],
        max_features=config['max_features'],sublinear_tf=True,dtype=np.float32)
    x=vector.fit_transform([rows[i]['model_text'] for i in train]);xt=vector.transform([rows[i]['model_text'] for i in test])
    numeric=DictVectorizer(sparse=False);n=numeric.fit_transform([content[i] for i in train]);nt=numeric.transform([content[i] for i in test])
    scaler=StandardScaler();n=sparse.csr_matrix(scaler.fit_transform(n));nt=sparse.csr_matrix(scaler.transform(nt))
    meta=DictVectorizer();m=meta.fit_transform([metadata[i] for i in train]);mt=meta.transform([metadata[i] for i in test])
    domain=DictVectorizer();d=domain.fit_transform([domains[i] for i in train]);dt=domain.transform([domains[i] for i in test])
    stack=lambda *arrays:sparse.hstack(arrays,format='csr')
    return {'text_only':(x,xt),'text_content':(stack(x,n),stack(xt,nt)),
        'text_heuristics':(stack(x,n,m),stack(xt,nt,mt)), 'domain_only':(d,dt),
        'text_with_domain':(stack(x,n,m,d),stack(xt,nt,mt,dt))},vector


def aligned_probabilities(model,x):
    p=np.zeros((x.shape[0],len(LABELS)));raw=model.predict_proba(x)
    for j,label in enumerate(model.classes_):p[:,LABELS.index(label)]=raw[:,j]
    return p


def old_rank(r,seed):
    if r['eligible_heuristic_pool']=='high_candidates':
        level=2 if r['high_candidate_tier']=='original' else 1
    else:level=0
    tie=int.from_bytes(hashlib.blake2b(f'{seed}:{r["id"]}'.encode(),digest_size=7).digest(),'big')/2**56
    return level+tie*.001


def metrics(rows,indices,probabilities,config,weights=None):
    y=[rows[i]['label'] for i in indices];pred=[LABELS[j] for j in probabilities.argmax(axis=1)]
    report=classification_report(y,pred,labels=LABELS,output_dict=True,zero_division=0,sample_weight=weights)
    positive=np.array([label=='Good–Excellent' for label in y]);score=probabilities[:,2];order=np.argsort(-score,kind='stable')
    ranking={}
    for k in config['precision_k']:
        if k>len(indices):continue
        pick=order[:k];ranking[str(k)]=float(np.average(positive[pick],weights=None if weights is None else weights[pick]))
    return dict(n=len(indices),macro_f1=report['macro avg']['f1-score'],per_class={k:report[k] for k in LABELS},
        confusion_matrix=confusion_matrix(y,pred,labels=LABELS,sample_weight=weights).tolist(),precision_at_k=ranking,
        good_excellent_prevalence=float(np.average(positive,weights=weights)),
        log_loss=float(log_loss(y,probabilities[:,[LABELS.index(label) for label in sorted(LABELS)]],labels=sorted(LABELS),sample_weight=weights)))


def bootstrap_delta(rows,indices,model_score,base_score,groups,config):
    local=defaultdict(list)
    for j,i in enumerate(indices):local[int(groups[i])].append(j)
    units=list(local);rng=np.random.default_rng(config['seed']+9);deltas=[];k=50
    y=np.array([rows[i]['label']=='Good–Excellent' for i in indices])
    if len(y)<k:return None
    for _ in range(config['bootstrap_replicates']):
        pick=np.array([j for unit in rng.choice(units,size=len(units),replace=True) for j in local[unit]])
        if len(pick)<k:continue
        a=pick[np.argsort(-model_score[pick],kind='stable')[:k]];b=pick[np.argsort(-base_score[pick],kind='stable')[:k]]
        deltas.append(float(y[a].mean()-y[b].mean()))
    return dict(point=float(y[np.argsort(-model_score,kind='stable')[:k]].mean()-y[np.argsort(-base_score,kind='stable')[:k]].mean()),
        conditional_group_bootstrap_95=np.quantile(deltas,[.025,.975]).tolist(),replicates=len(deltas),
        caveat='Conditional on fixed OOF fits, not a retraining bootstrap or correction for selection among models.')


def run(config):
    reports=BASE/'reports';reports.mkdir(parents=True,exist_ok=True)
    manifest=dict(config=config,input_sha256=sha(ROOT/config['input']),code_sha256=sha(Path(__file__)),sklearn=sklearn.__version__,
        feature_code_sha256={name:sha(ROOT/name) for name in ['sampling/crawlres_features.py','sampling/exact_high_rules.py','mapping/text_utils.py']})
    if (reports/'experiment_manifest.json').exists():assert read(reports/'experiment_manifest.json')==manifest
    else:save(reports/'experiment_manifest.json',manifest)
    rows=load_rows(config)
    if (reports/'duplicate_groups.json').exists():
        group_report=read(reports/'duplicate_groups.json');uf=UnionFind(len(rows));lookup={r['id']:i for i,r in enumerate(rows)}
        for edge in group_report['edges']:uf.union(lookup[edge['a']],lookup[edge['b']])
        groups=np.array([uf.find(i) for i in range(len(rows))]);assert len(set(groups))==group_report['groups']
    else:
        groups,group_report=duplicate_groups(rows,config);save(reports/'duplicate_groups.json',group_report)
    print('Duplicate groups:',group_report['groups'],flush=True)
    dev,holdout=freeze_holdout(rows,groups,config)
    print('Reserved golden:',holdout['golden_reserved'],'pilot:',holdout['pilot_reserved'],'development:',len(dev),flush=True)
    save(reports/'data_audit.json',dict(total=len(rows),source_labels={source:dict(Counter(r['label'] or 'ambiguous' for r in rows if r['source']==source)) for source in ['golden','pilot']},
        development_source_labels={source:dict(Counter(rows[i]['label'] for i in dev if rows[i]['source']==source)) for source in ['golden','pilot']},
        holdout_golden=holdout['golden_reserved'],holdout_pilot=holdout['pilot_reserved'],
        ambiguous_excluded=[r['id'] for r in rows if not r['label']]))
    features=local_features(rows);outputs=[];all_metrics=[];fold_audit=[]
    for scheme in ['duplicate_grouped','source_disjoint']:
        folds=folds_for(rows,dev,groups,config,scheme)
        for setup in SETUPS:
            oof={mode:np.zeros((len(rows),len(LABELS))) for mode in FEATURES}
            for fold,(training,test) in enumerate(folds):
                train=np.array([i for i in training if setup=='combined' or rows[i]['source']==('golden' if setup=='golden_only' else 'pilot')])
                assert not set(groups[train])&set(groups[test])
                assert not {rows[i]['id'] for i in train}&set(holdout['reserved_ids'])
                y=[rows[i]['label'] for i in train]
                fold_audit.append(dict(scheme=scheme,setup=setup,fold=fold,train_ids=[rows[i]['id'] for i in train],test_ids=[rows[i]['id'] for i in test],
                    train_labels=dict(Counter(y)),test_labels=dict(Counter(rows[i]['label'] for i in test))))
                checkpoint=BASE/'data'/f'{scheme}_{setup}_fold{fold}.npz';checkpoint.parent.mkdir(parents=True,exist_ok=True)
                if checkpoint.exists():
                    with np.load(checkpoint) as cached:
                        assert np.array_equal(cached['training'],train) and np.array_equal(cached['test'],test)
                        for mode in FEATURES:oof[mode][test]=cached[mode]
                    print(f'Reused {scheme} {setup} fold {fold+1}',flush=True);continue
                matrices,_=make_matrices(rows,train,test,config,features)
                sizes=Counter(groups[train]);weights=np.array([(config['pilot_training_weight'] if rows[i]['source']=='pilot' and setup=='combined' else 1)/sizes[groups[i]] for i in train])
                for mode,(x,xt) in matrices.items():
                    model=LogisticRegression(C=config['C'],max_iter=config['max_iter'],class_weight='balanced',solver='lbfgs',tol=1e-3)
                    with warnings.catch_warnings(record=True) as seen:
                        warnings.simplefilter('always',ConvergenceWarning);model.fit(x,y,sample_weight=weights)
                    if any(isinstance(w.message,ConvergenceWarning) for w in seen):raise RuntimeError(f'Convergence failed: {scheme}/{setup}/{fold}/{mode}')
                    oof[mode][test]=aligned_probabilities(model,xt)
                temp=checkpoint.with_suffix('.tmp.npz')
                np.savez_compressed(temp,training=train,test=test,**{mode:oof[mode][test] for mode in FEATURES});temp.replace(checkpoint)
                print(f'{scheme} {setup} fold {fold+1}/{config["folds"]}: train {len(train)}, test {len(test)}',flush=True)
            for mode,p in oof.items():
                for source in ['golden','pilot']:
                    idx=np.array([i for i in dev if rows[i]['source']==source]);m=metrics(rows,idx,p[idx],config)
                    result=dict(scheme=scheme,setup=setup,features=mode,source=source,metrics=m)
                    if source=='pilot':
                        strata=Counter(rows[i]['pilot_stratum'] for i in idx)
                        population={'high_original':962,'high_expanded':3038,'none':4000,'uncertain':1000,'random_control':1000}
                        w=np.array([population[rows[i]['pilot_stratum']]/strata[rows[i]['pilot_stratum']] for i in idx])
                        result['pilot_10k_design_weighted']=metrics(rows,idx,p[idx],config,w)
                        base=np.array([old_rank(rows[i],config['seed']) for i in idx]);truth=np.array([rows[i]['label']=='Good–Excellent' for i in idx])
                        baseline={str(k):float(truth[np.argsort(-base,kind='stable')[:k]].mean()) for k in config['precision_k'] if k<=len(idx)}
                        result['existing_heuristic_precision_at_k']=baseline
                        result['p50_enrichment_over_old']=m['precision_at_k']['50']/baseline['50'] if baseline['50'] else None
                        result['p50_delta_bootstrap']=bootstrap_delta(rows,idx,p[idx,2],base,groups,config)
                    all_metrics.append(result)
                for i in dev:
                    outputs.append(dict(id=rows[i]['id'],source=rows[i]['source'],label=rows[i]['label'],group=int(groups[i]),site=rows[i]['site'],
                        scheme=scheme,setup=setup,features=mode,**{f'p_{j}':float(p[i,j]) for j in range(len(LABELS))}))
            save(reports/'metrics.json',all_metrics);save(reports/'fold_audit.json',fold_audit)
    with (reports/'oof_predictions.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(outputs[0]));writer.writeheader();writer.writerows(outputs)
    primary=[r for r in all_metrics if r['setup']==config['primary_setup'] and r['features']==config['primary_features']]
    checks={}
    for scheme in ['duplicate_grouped','source_disjoint']:
        pilot=next(r for r in primary if r['scheme']==scheme and r['source']=='pilot')
        golden=next(r for r in primary if r['scheme']==scheme and r['source']=='golden')
        delta=pilot['p50_delta_bootstrap']
        checks[scheme]=dict(pilot_p50_gain=delta['point'],bootstrap_lower=delta['conditional_group_bootstrap_95'][0],
            golden_macro_f1=golden['metrics']['macro_f1'])
    gate=all(v['pilot_p50_gain']>=config['scoring_gate']['pilot_p50_improvement'] and v['bootstrap_lower']>0 and
        v['golden_macro_f1']>=config['scoring_gate']['minimum_golden_macro_f1'] for v in checks.values())
    save(reports/'candidate_scoring_decision.json',dict(justified=gate,predeclared_checks=checks,
        interpretation='Exploratory development evidence only; pilot design weighting targets the OLD 10k distribution, not the full 140k. No calibrated candidate class-yield estimate follows from softmax probabilities.',
        full_candidate_scoring_performed=False,existing_10k_modified=False,new_llm_calls=0,holdout_evaluated=False))
    render_report(config,all_metrics,holdout,checks,gate)


def render_report(config,results,holdout,checks,gate):
    lines=['# Non-LLM sampling-classifier evaluation','',
        'TF-IDF character word-boundary 3–5-grams + document-local heuristic features + logistic regression. Human and Qwen label sources are kept separate throughout evaluation. The three target classes and Problematic Content form a four-class model.','',
        f'Reserved holdout: **{holdout["golden_reserved"]} golden documents**, plus {holdout["pilot_reserved"]} connected pilot documents. No predictions or performance estimates were generated on these records. '+holdout['historical_caveat'],'',
        'Hyperparameters, primary setup (combined / text_heuristics), and a conservative scoring gate were fixed before CV results. No tuning or model selection uses the holdout. A fold-local TF-IDF vocabulary, IDF, scaling, categorical encoding and regression are fitted only on training data. Near-duplicate grouping uses text without labels; its discovery vocabulary is discarded. Group inverse-size training weights reduce repeated-copy influence; combined fits give pilot labels weight 0.5 relative to human labels.','',
        '## Main comparison','',
        '| CV | Training | Evaluation labels | n | Macro F1 | GE P@25 | GE P@50 | GE P@100 |','|---|---|---|---:|---:|---:|---:|---:|']
    for r in results:
        if r['features']!='text_heuristics':continue
        m=r['metrics'];p=m['precision_at_k']
        lines.append(f'| {r["scheme"]} | {r["setup"]} | {r["source"]} | {m["n"]} | {m["macro_f1"]:.3f} | {p.get("25",0):.1%} | {p.get("50",0):.1%} | {p.get("100",0):.1%} |')
    lines+=['','GE means Good–Excellent. Macro F1 always averages all four classes, including Problematic Content; source-specific supports and precision/recall follow. All training setups use the same held-out development folds, including a source-disjoint stress test grouping whole connected domain families. Golden-only models are also evaluated on pilot folds; pilot-only models are also evaluated on golden folds. Golden Qwen labels never replace human training targets.','',
        '## Per-class precision and recall','',
        '| CV | Training | Evaluation | Class | Support | Precision | Recall | F1 |','|---|---|---|---|---:|---:|---:|---:|']
    for r in results:
        if r['features']!='text_heuristics':continue
        for label,m in r['metrics']['per_class'].items():lines.append(f'| {r["scheme"]} | {r["setup"]} | {r["source"]} | {label} | {m["support"]} | {m["precision"]:.3f} | {m["recall"]:.3f} | {m["f1-score"]:.3f} |')
    lines+=['','## Source-bias ablations','',
        'text_only: URL strings stripped from the text. text_content: adds document-local structural/lexical features. text_heuristics: additionally uses URL/source-rule flags, but no hostname identity. domain_only: one-hot domain group alone. text_with_domain: adds explicit hostname identity. Source labels, sampling pool, tier, reasons, IDs, and annotator labels are never predictors. Structural features are computed consistently on FineWeb plain text for both sources; corpus-level boilerplate is excluded to avoid transductive frequency leakage.','',
        '| CV | Training | Features | Golden macro F1 | Pilot macro F1 | Pilot GE P@50 |','|---|---|---|---:|---:|---:|']
    for scheme in ['duplicate_grouped','source_disjoint']:
        for setup in SETUPS:
            for mode in FEATURES:
                g=next(r for r in results if (r['scheme'],r['setup'],r['features'],r['source'])==(scheme,setup,mode,'golden'))
                p=next(r for r in results if (r['scheme'],r['setup'],r['features'],r['source'])==(scheme,setup,mode,'pilot'))
                lines.append(f'| {scheme} | {setup} | {mode} | {g["metrics"]["macro_f1"]:.3f} | {p["metrics"]["macro_f1"]:.3f} | {p["metrics"]["precision_at_k"]["50"]:.1%} |')
    lines+=['','## Enrichment against existing heuristics','',
        'For pilot labels only, baseline ranks saved actual original-high eligibility first, expanded-high second, other records last; seed-based ties are label-independent. No analogous saved heuristic assignment exists for golden rows, so no fabricated golden heuristic baseline is reported. Precision@K is a ranking diagnostic on these evaluation sets, not a predicted 140k yield.','',
        '| CV | Training | Model GE P@50 | Old heuristic GE P@50 | Ratio | Paired delta 95% bootstrap |','|---|---|---:|---:|---:|---|']
    for r in results:
        if r['source']!='pilot' or r['features']!='text_heuristics':continue
        d=r['p50_delta_bootstrap'];lo,hi=d['conditional_group_bootstrap_95']
        lines.append(f'| {r["scheme"]} | {r["setup"]} | {r["metrics"]["precision_at_k"]["50"]:.1%} | {r["existing_heuristic_precision_at_k"]["50"]:.1%} | {r["p50_enrichment_over_old"]:.2f} | {d["point"]:+.1%} ({lo:+.1%}, {hi:+.1%}) |')
    lines+=['','The bootstrap resamples duplicate groups conditional on fixed OOF predictions; it does not refit models or adjust for comparing many variants. The pilot oversampled original-high records, and Qwen labels inherit model error. metrics.json additionally reweights strata to the OLD 10k composition (962/3038/4000/1000/1000); this does not correct selection into the 140k population. Class-balanced model probabilities are not calibrated prevalences.','',
        '## Candidate-scoring decision','',f'Predeclared evidence gate passed: **{gate}**. Checks: `'+json.dumps(checks)+'`.','',
        'Gate requires combined/text_heuristics to improve pilot P@50 by >=10 percentage points, with positive conditional-bootstrap lower bound, in BOTH duplicate-grouped and domain-disjoint CV; golden macro F1 must be >=0.50 in both. This is an operational conservative screen, not a proof or a test on the reserved holdout.','',
        'No existing 10k data, labels, splits, heuristics, or HF repositories were modified. No LLM inference or new human annotation was requested. All original 1,557 golden records remain excluded from candidate sampling, including the new holdout. The 500 pilot records must remain fixed when selecting only 9,500 additional records.','',
        '## Limitations and expected yields','',
        'A balanced 10k means balancing the three educational classes among non-problematic documents, while reporting Problematic separately. Existing pilot Qwen counts are None=164, Minimal–Basic=266, Good–Excellent=54, Problematic=16. If no additional Problematic documents were selected, the other 9,500 would ideally contribute approximately None=3,164, Minimal–Basic=3,062, Good–Excellent=3,274 (final non-problematic totals 3,328 each). These are desired ACTUAL-label counts, not numbers of predicted-class candidates. If an additional m Problematic records enter, each target decreases by about m/3.','',
        'Evidence from the old pilot gives original-high GE=38%, expanded-high GE=7%, None-pool None=59.5%, and None/Minimal=92.5%. Their candidate mix is not the full 140k mix, and the 962/3038 figures describe selected 10k tiers, not all available original/expanded candidates. Do not extrapolate these rates as exact counts over 140k. A 9,500 allocation requires a feasible candidate inventory under existing caps, model ranking evidence, uncertainty-aware yield estimates and distribution-shift analysis; summing uncalibrated probabilities is insufficient.','',
        'Near-duplicate detection uses literal shingle overlap with a character-cosine retrieval screen and can miss changed copies. Common URL/cross-domain components are grouped conservatively. Within-domain styles may remain predictive in text; a source-disjoint test is stronger evidence of content generalization but is not perfect separation of content and source. The golden set is concentrated in particular source types and was used historically, while pilot labels are noisy and selection-biased. No CV result removes these limitations.']
    (BASE/'reports/report.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',type=Path,default=BASE/'config.json')
    args=parser.parse_args()
    with threadpool_limits(limits=1):run(read(args.config))
