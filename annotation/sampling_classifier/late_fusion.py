"""Nested-CV late fusion of character TF-IDF and separate heuristic scores."""
import argparse
from collections import Counter
import csv
import math
from pathlib import Path
import warnings

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from experiment import BASE,ROOT,LABELS,UnionFind,read,save,sha,load_rows,local_features,folds_for,aligned_probabilities,metrics,bootstrap_delta,old_rank
from crawlres_features import FeatureExtractor,classify


def blend(text,heuristics,alpha):
    assert 0<=alpha<=1 and text.shape==heuristics.shape
    score=(1-alpha)*text+alpha*heuristics
    assert np.isfinite(score).all() and (score>=0).all()
    return score/score.sum(axis=1,keepdims=True)


def heuristic_inputs(rows,active=None):
    p=read(ROOT/'sampling/configs/crawlres_10k.json');p.update(read(ROOT/'sampling/configs/crawlres_10k_exact.json'))
    active=list(range(len(rows))) if active is None else list(active)
    extractor=FeatureExtractor(p);content,metadata,_=local_features([rows[i] for i in active])
    features=[{} for _ in rows];scores=np.full((len(rows),len(LABELS)),1/len(LABELS))
    quantiles=read(ROOT/'sampling/reports/crawlres_10k_exact/population.json')['length_quantiles']
    for j,i in enumerate(active):
        r=rows[i]
        f=extractor.extract(dict(text=r['text'],url=r['url']),r['normal'])
        c=classify(f,0,quantiles,p)
        values=dict(content[j],**metadata[j],high_rule_points=float(c['high_score']),none_rule_points=float(c['none_score']))
        for pool in ['high_candidates','none_candidates','uncertain']:values['rule_'+pool]=float(c['pool']==pool)
        values['rule_original']=float(c.get('high_candidate_tier')=='original')
        values['rule_expanded']=float(c.get('high_candidate_tier')=='expanded')
        features[i]=values
        # Old rules supply high/none hypotheses, not a four-class probability
        # model. Unknown/suspect stays uniform; tt.* is never forced to None or
        # Problematic. The learned head can learn all four label associations.
        score=np.full(len(LABELS),1/len(LABELS))
        if c['pool']=='high_candidates':score=np.eye(len(LABELS))[2]
        elif c['pool']=='none_candidates':score=np.eye(len(LABELS))[0]
        scores[i]=score
    return features,scores


def sample_weights(rows,train,groups,baseline):
    sizes=Counter(groups[train])
    return np.array([(baseline['pilot_training_weight'] if rows[i]['source']=='pilot' else 1)/sizes[groups[i]] for i in train])


def fit_predict(rows,train,test,groups,baseline,config,features,text=True):
    weights=sample_weights(rows,train,groups,baseline);y=[rows[i]['label'] for i in train]
    if text:
        vector=TfidfVectorizer(analyzer='char_wb',ngram_range=tuple(baseline['ngram_range']),min_df=baseline['min_df'],
            max_features=baseline['max_features'],sublinear_tf=True,dtype=np.float32)
        x=vector.fit_transform([rows[i]['model_text'] for i in train]);xt=vector.transform([rows[i]['model_text'] for i in test])
        regularization=baseline['C']
    else:
        vector=DictVectorizer(sparse=False);x=vector.fit_transform([features[i] for i in train]);xt=vector.transform([features[i] for i in test])
        scaler=StandardScaler();x=scaler.fit_transform(x);xt=scaler.transform(xt)
        regularization=config['heuristic_head_C']
    model=LogisticRegression(C=regularization,max_iter=config['max_iter'],class_weight='balanced',solver='lbfgs',tol=1e-3)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always',ConvergenceWarning);model.fit(x,y,sample_weight=weights)
    if any(isinstance(w.message,ConvergenceWarning) for w in caught):raise RuntimeError('Model failed to converge')
    p=aligned_probabilities(model,xt);return p/p.sum(axis=1,keepdims=True)


def objective(rows,indices,p,kind,fraction):
    scores=[]
    for source in ['golden','pilot']:
        positions=np.array([j for j,i in enumerate(indices) if rows[i]['source']==source])
        if not len(positions):continue
        truth=[rows[indices[j]]['label'] for j in positions]
        if kind=='source_macro_f1':
            predicted=[LABELS[k] for k in p[positions].argmax(axis=1)]
            scores.append(f1_score(truth,predicted,labels=LABELS,average='macro',zero_division=0))
        else:
            k=max(1,math.ceil(fraction*len(positions)));order=positions[np.argsort(-p[positions,2],kind='stable')[:k]]
            scores.append(np.mean([rows[indices[j]]['label']=='Good–Excellent' for j in order]))
    return float(np.mean(scores))


def choose_alpha(rows,indices,text,heuristics,config,kind):
    curve=[dict(alpha=alpha,score=objective(rows,indices,blend(text,heuristics,alpha),kind,config['rank_fraction'])) for alpha in config['alpha_grid']]
    best=max(curve,key=lambda r:(round(r['score'],12),-r['alpha']))
    return best['alpha'],curve


def validate_split(rows,train,test,groups,reserved,scheme):
    assert not set(train)&set(test) and not set(groups[train])&set(groups[test])
    assert not {rows[i]['id'] for i in list(train)+list(test)}&reserved
    if scheme=='source_disjoint':
        assert not {rows[i]['site'] for i in train if rows[i]['site']!='(missing)'}&{rows[i]['site'] for i in test if rows[i]['site']!='(missing)'}


def run(config):
    baseline=read(BASE/'config.json');original=read(BASE/'reports/experiment_manifest.json')
    assert baseline==original['config'] and sha(ROOT/baseline['input'])==original['input_sha256'] and sha(BASE/'experiment.py')==original['code_sha256']
    assert all(sha(ROOT/name)==value for name,value in original['feature_code_sha256'].items())
    reports=BASE/'reports/late_fusion';cache=BASE/'data/late_fusion';cache.mkdir(parents=True,exist_ok=True)
    manifest=dict(config=config,baseline_manifest_sha256=sha(BASE/'reports/experiment_manifest.json'),
        holdout_sha256=sha(BASE/'reports/holdout_manifest.json'),folds_sha256=sha(BASE/'reports/fold_audit.json'),
        code_sha256=sha(Path(__file__)),population_sha256=sha(ROOT/'sampling/reports/crawlres_10k_exact/population.json'),
        policy_sha256={name:sha(ROOT/name) for name in ['sampling/configs/crawlres_10k.json','sampling/configs/crawlres_10k_exact.json']})
    if (reports/'manifest.json').exists():assert read(reports/'manifest.json')==manifest
    else:save(reports/'manifest.json',manifest)
    rows=load_rows(baseline);lookup={r['id']:i for i,r in enumerate(rows)};uf=UnionFind(len(rows))
    for edge in read(BASE/'reports/duplicate_groups.json')['edges']:uf.union(lookup[edge['a']],lookup[edge['b']])
    groups=np.array([uf.find(i) for i in range(len(rows))]);reserved=set(read(BASE/'reports/holdout_manifest.json')['reserved_ids'])
    audit=[r for r in read(BASE/'reports/fold_audit.json') if r['setup']=='combined']
    dev=np.array(sorted({lookup[id_] for r in audit for id_ in r['test_ids']}))
    features,rule=heuristic_inputs(rows,dev)
    variants=['tfidf_only','learned_heuristics_only']+[branch+'__'+kind for branch in config['branches'] for kind in config['objectives']]
    outputs=[];results=[];selection=[];inner_audit=[];fold_ranking=[]
    for scheme in ['duplicate_grouped','source_disjoint']:
        oof={variant:np.zeros((len(rows),len(LABELS))) for variant in variants}
        for outer in sorted((r for r in audit if r['scheme']==scheme),key=lambda r:r['fold']):
            fold=outer['fold'];train=np.array([lookup[id_] for id_ in outer['train_ids']]);test=np.array([lookup[id_] for id_ in outer['test_ids']])
            validate_split(rows,train,test,groups,reserved,scheme)
            with np.load(BASE/'data'/f'{scheme}_combined_fold{fold}.npz') as cached:
                assert np.array_equal(train,cached['training']) and np.array_equal(test,cached['test'])
                outer_text=cached['text_only'];outer_text=outer_text/outer_text.sum(axis=1,keepdims=True)
            inner_text=np.zeros((len(rows),len(LABELS)));inner_heur=np.zeros_like(inner_text)
            inner_config=dict(baseline,folds=config['inner_folds'],seed=baseline['seed']+100+fold)
            for number,(fit,valid) in enumerate(folds_for(rows,train,groups,inner_config,scheme)):
                assert set(fit)|set(valid)==set(train)
                assert not (set(fit)|set(valid))&set(test)
                validate_split(rows,fit,valid,groups,reserved,scheme)
                inner_audit.append(dict(scheme=scheme,outer_fold=fold,inner_fold=number,
                    fit_ids=[rows[i]['id'] for i in fit],validation_ids=[rows[i]['id'] for i in valid]))
                path=cache/f'{scheme}_outer{fold}_inner{number}.npz'
                if path.exists():
                    with np.load(path) as stored:
                        assert np.array_equal(fit,stored['fit']) and np.array_equal(valid,stored['valid'])
                        pt,ph=stored['text'],stored['heuristics']
                else:
                    pt=fit_predict(rows,fit,valid,groups,baseline,config,features,True)
                    ph=fit_predict(rows,fit,valid,groups,baseline,config,features,False)
                    temp=path.with_suffix('.tmp.npz');np.savez_compressed(temp,fit=fit,valid=valid,text=pt,heuristics=ph);temp.replace(path)
                inner_text[valid]=pt;inner_heur[valid]=ph
                print(f'{scheme} outer {fold+1}/5 inner {number+1}/{config["inner_folds"]} complete',flush=True)
            assert np.allclose(inner_text[train].sum(axis=1),1) and np.allclose(inner_heur[train].sum(axis=1),1)
            outer_path=cache/f'{scheme}_outer{fold}_heuristics.npz'
            if outer_path.exists():
                with np.load(outer_path) as stored:
                    assert np.array_equal(stored['train'],train) and np.array_equal(stored['test'],test)
                    outer_heur=stored['heuristics']
            else:
                outer_heur=fit_predict(rows,train,test,groups,baseline,config,features,False)
                np.savez_compressed(outer_path,train=train,test=test,heuristics=outer_heur)
            oof['tfidf_only'][test]=outer_text;oof['learned_heuristics_only'][test]=outer_heur
            for branch in config['branches']:
                h=rule if branch=='rule_scores' else inner_heur
                outer_h=rule[test] if branch=='rule_scores' else outer_heur
                for kind in config['objectives']:
                    alpha,curve=choose_alpha(rows,train,inner_text[train],h[train],config,kind)
                    variant=branch+'__'+kind;oof[variant][test]=blend(outer_text,outer_h,alpha)
                    selection.append(dict(scheme=scheme,outer_fold=fold,branch=branch,objective=kind,alpha=alpha,inner_curve=curve))
            for variant in variants:
                for source in ['golden','pilot']:
                    idx=np.array([i for i in test if rows[i]['source']==source])
                    if not len(idx):continue
                    k=max(1,math.ceil(config['rank_fraction']*len(idx)))
                    pick=idx[np.argsort(-oof[variant][idx,2],kind='stable')[:k]]
                    fold_ranking.append(dict(scheme=scheme,outer_fold=fold,variant=variant,source=source,n=len(idx),k=k,
                        good_excellent=sum(rows[i]['label']=='Good–Excellent' for i in pick)))
            save(reports/'blend_selection.json',selection);save(reports/'inner_fold_audit.json',inner_audit)
            save(reports/'foldwise_ranking.json',fold_ranking)
        for variant,p in oof.items():
            assert np.allclose(p[dev].sum(axis=1),1)
            for source in ['golden','pilot']:
                idx=np.array([i for i in dev if rows[i]['source']==source]);result=dict(scheme=scheme,variant=variant,source=source,metrics=metrics(rows,idx,p[idx],baseline))
                if source=='pilot':
                    reference=oof['tfidf_only'][idx,2];old=np.array([old_rank(rows[i],baseline['seed']) for i in idx])
                    result['p50_delta_vs_tfidf']=bootstrap_delta(rows,idx,p[idx,2],reference,groups,baseline)
                    result['p50_delta_vs_old_heuristic']=bootstrap_delta(rows,idx,p[idx,2],old,groups,baseline)
                    strata=Counter(rows[i]['pilot_stratum'] for i in idx);population=dict(high_original=962,high_expanded=3038,none=4000,uncertain=1000,random_control=1000)
                    w=np.array([population[rows[i]['pilot_stratum']]/strata[rows[i]['pilot_stratum']] for i in idx])
                    result['old_10k_design_weighted']=metrics(rows,idx,p[idx],baseline,w)
                results.append(result)
            for i in dev:outputs.append(dict(id=rows[i]['id'],scheme=scheme,variant=variant,source=rows[i]['source'],label=rows[i]['label'],**{f'p_{j}':float(p[i,j]) for j in range(len(LABELS))}))
        save(reports/'metrics.json',results)
    with (reports/'oof_predictions.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(outputs[0]));writer.writeheader();writer.writerows(outputs)
    assert not reserved&{r['id'] for r in outputs}
    save(reports/'validation.json',dict(reserved_golden=read(BASE/'reports/holdout_manifest.json')['golden_reserved'],
        holdout_predictions=0,inner_folds=len(inner_audit),outer_folds=len(audit),
        outer_test_used_for_alpha_selection=False,all_inner_ids_within_outer_training=True,new_llm_calls=0,
        current_10k_modified=False,variants=variants,metric_records=len(results)))
    render(results,selection,config,reports)


def render(results,selection,config,reports):
    lines=['# Late-fusion TF-IDF + heuristic scoring','',
        'Combined human/Qwen training; the original frozen outer folds and 311-record golden holdout are preserved. No holdout predictions, new annotations, candidate scoring or sample modifications.','',
        'Score = (1 − alpha) × TF-IDF LR scores + alpha × separate heuristic scores. Alpha is chosen ONLY from three-fold grouped inner-CV predictions inside each outer training fold. Inner folds also exclude domains in the domain-disjoint scheme. Two predeclared objectives are tested separately: equal-source macro F1 and equal-source GE precision in the top decile. Ties choose the smallest heuristic weight, including zero.','',
        'Branch 1 uses the existing high/none rule hypotheses as one-hot GE/None scores; uncertain, including tt.* and suspect cases, abstains via uniform scores. Branch 2 learns a separate logistic head on document-local heuristic features, URL-rule flags and raw high/none rule points, without explicit domain identities. No source tags, Qwen reasons, sampling strata or saved pilot eligibility assignments are predictors. Both branches recompute features consistently on FineWeb plain text with corpus boilerplate set to zero; they are local proxies, not exact reproductions of the original corpus-aware Markdown sampler. The model remains four-class, with Problematic separate.','',
        'All vocabulary, IDF, scaling and learned heuristic heads are fitted only on the relevant training fold. Original outer TF-IDF predictions are reused; inner TF-IDF models are fitted afresh. Human labels receive weight 1, Qwen labels 0.5, with duplicate inverse-size weighting and class balancing. Class-balanced probabilities and deterministic rule scores are not calibrated population prevalences.','',
        '| CV | Variant | Human macro F1 | Qwen macro F1 | Qwen GE P@25 | P@50 | P@100 | P@50 gain vs TF-IDF (95% conditional bootstrap) |',
        '|---|---|---:|---:|---:|---:|---:|---|']
    for scheme in ['duplicate_grouped','source_disjoint']:
        variants=[r['variant'] for r in results if r['scheme']==scheme and r['source']=='golden']
        for variant in variants:
            g=next(r for r in results if (r['scheme'],r['variant'],r['source'])==(scheme,variant,'golden'))
            p=next(r for r in results if (r['scheme'],r['variant'],r['source'])==(scheme,variant,'pilot'))
            k=p['metrics']['precision_at_k'];d=p['p50_delta_vs_tfidf'];lo,hi=d['conditional_group_bootstrap_95']
            lines.append(f'| {scheme} | {variant} | {g["metrics"]["macro_f1"]:.3f} | {p["metrics"]["macro_f1"]:.3f} | {k["25"]:.1%} | {k["50"]:.1%} | {k["100"]:.1%} | {d["point"]:+.1%} ({lo:+.1%}, {hi:+.1%}) |')
    lines+=['','## Weights selected without outer-test labels','',
        '| CV | Branch | Objective | Alpha by outer fold |','|---|---|---|---|']
    for scheme in ['duplicate_grouped','source_disjoint']:
        for branch in config['branches']:
            for kind in config['objectives']:
                weights=[r['alpha'] for r in selection if (r['scheme'],r['branch'],r['objective'])==(scheme,branch,kind)]
                lines.append(f'| {scheme} | {branch} | {kind} | {weights} |')
    lines+=['','## Foldwise top-decile ranking','',
        'Each outer model can select a different alpha, so pooled OOF scores need not share a calibration. This complementary diagnostic selects the top decile separately within each held-out fold/source and pools the resulting counts. It avoids comparing score magnitudes across outer models.','',
        '| CV | Variant | Human GE / selected | Qwen GE / selected |','|---|---|---:|---:|']
    ranking=read(reports/'foldwise_ranking.json')
    for scheme in ['duplicate_grouped','source_disjoint']:
        for variant in [r['variant'] for r in results if r['scheme']==scheme and r['source']=='golden']:
            cells=[]
            for source in ['golden','pilot']:
                selected=[r for r in ranking if (r['scheme'],r['variant'],r['source'])==(scheme,variant,source)]
                n=sum(r['k'] for r in selected);good=sum(r['good_excellent'] for r in selected)
                cells.append(f'{good}/{n} = {good/n:.1%}')
            lines.append(f'| {scheme} | {variant} | '+' | '.join(cells)+' |')
    lines+=['','## Per-class precision and recall','',
        '| CV | Variant | Source | Class | Support | Precision | Recall | F1 |','|---|---|---|---|---:|---:|---:|---:|']
    for r in results:
        for label,m in r['metrics']['per_class'].items():lines.append(f'| {r["scheme"]} | {r["variant"]} | {r["source"]} | {label} | {m["support"]:.0f} | {m["precision"]:.3f} | {m["recall"]:.3f} | {m["f1-score"]:.3f} |')
    lines+=['','## Limits','',
        'Nested selection protects the blend weight against outer-test leakage, but the development dataset has already informed earlier experiments; this is not an independent confirmation set. Conditional duplicate-group bootstrap intervals do not refit models or adjust for choosing among branches/objectives. Text and heuristic scores can remain correlated; URLs and styles can encode source biases. Do not select a global alpha by picking the best outer-CV row. No result validates class yields for 140k candidates or a balanced 9,500 allocation. All existing golden/native-test exclusions, deduplication and final-10k source caps remain mandatory.']
    (reports/'report.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',type=Path,default=BASE/'late_fusion_config.json')
    args=parser.parse_args()
    with threadpool_limits(limits=1):run(read(args.config))
