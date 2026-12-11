"""Random Forest / XGBoost benchmark on the original frozen development folds."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path
import sys
import warnings

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from sklearn.utils.class_weight import compute_class_weight
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

from experiment import BASE,ROOT,LABELS,SETUPS,UnionFind,read,save,sha,load_rows,local_features,make_matrices,metrics,old_rank,bootstrap_delta


def configure_mac_runtime():
    """XGBoost 2.1 can reuse sklearn's bundled runtime without OS changes."""
    if sys.platform!='darwin' or os.environ.get('YASALMA_TREE_RUNTIME_READY')=='1':return
    import sklearn
    library=Path(sklearn.__file__).parent/'.dylibs'
    if (library/'libomp.dylib').exists():
        env=os.environ.copy();env['YASALMA_TREE_RUNTIME_READY']='1'
        prior=env.get('DYLD_FALLBACK_LIBRARY_PATH','')
        env['DYLD_FALLBACK_LIBRARY_PATH']=str(library)+(os.pathsep+prior if prior else '')
        os.execve(sys.executable,[sys.executable,str(Path(__file__)),*sys.argv[1:]],env)


def effective_weights(y,base):
    # Match the installed sklearn LogisticRegression balanced-weight semantics,
    # including pilot reliability and duplicate weights before balancing.
    classes=np.unique(y)
    factors=compute_class_weight('balanced',classes=classes,y=y,sample_weight=base)
    lookup=dict(zip(classes,factors))
    return base*np.array([lookup[label] for label in y])


def compact_matrices(x,xt,numeric,numeric_test,config):
    n=min(config['svd_components'],x.shape[0]-1,x.shape[1]-1)
    svd=TruncatedSVD(n_components=n,n_iter=config['svd_iterations'],random_state=config['seed'])
    z=normalize(svd.fit_transform(x)).astype(np.float32);zt=normalize(svd.transform(xt)).astype(np.float32)
    nh=numeric.toarray().astype(np.float32);nht=numeric_test.toarray().astype(np.float32)
    return {'tfidf':(x,xt),'svd':(z,zt),'svd_heuristics':(np.hstack([z,nh]),np.hstack([zt,nht])),
        'heuristics_only':(nh,nht)},dict(components=n,train_explained_variance=float(svd.explained_variance_ratio_.sum()))


def make_model(variant,config,baseline):
    if variant.startswith('rf_'):
        return RandomForestClassifier(**config['random_forest'],random_state=config['seed'],n_jobs=config['workers'])
    if variant.startswith('xgb_'):
        from xgboost import XGBClassifier
        return XGBClassifier(**config['xgboost'],objective='multi:softprob',num_class=len(LABELS),
            tree_method='hist',eval_metric='mlogloss',random_state=config['seed'],n_jobs=config['workers'])
    return LogisticRegression(C=baseline['C'],max_iter=1200,solver='lbfgs',tol=1e-3)


def aligned(model,x):
    probabilities=np.zeros((x.shape[0],len(LABELS)),dtype=np.float64)
    raw=model.predict_proba(x)
    for j,label in enumerate(model.classes_):probabilities[:,int(label)]=raw[:,j]
    probabilities/=probabilities.sum(axis=1,keepdims=True)
    assert np.all(np.isfinite(probabilities))
    return probabilities


def run(config):
    import sklearn,xgboost
    original=read(BASE/'reports/experiment_manifest.json');baseline=original['config']
    assert original['input_sha256']==sha(ROOT/baseline['input'])
    assert original['code_sha256']==sha(BASE/'experiment.py')
    assert all(sha(ROOT/name)==value for name,value in original['feature_code_sha256'].items())
    report=BASE/'reports/trees';cache=BASE/'data/trees';cache.mkdir(parents=True,exist_ok=True)
    manifest=dict(config=config,input_sha256=original['input_sha256'],baseline_manifest_sha256=sha(BASE/'reports/experiment_manifest.json'),
        frozen_folds_sha256=sha(BASE/'reports/fold_audit.json'),holdout_sha256=sha(BASE/'reports/holdout_manifest.json'),
        code_sha256=sha(Path(__file__)),sklearn=sklearn.__version__,xgboost=xgboost.__version__)
    if (report/'manifest.json').exists():assert read(report/'manifest.json')==manifest
    else:save(report/'manifest.json',manifest)
    rows=load_rows(baseline);lookup={r['id']:i for i,r in enumerate(rows)}
    uf=UnionFind(len(rows))
    for edge in read(BASE/'reports/duplicate_groups.json')['edges']:uf.union(lookup[edge['a']],lookup[edge['b']])
    groups=np.array([uf.find(i) for i in range(len(rows))])
    holdout=read(BASE/'reports/holdout_manifest.json');reserved=set(holdout['reserved_ids'])
    audit=read(BASE/'reports/fold_audit.json');dev=sorted({lookup[id_] for fold in audit for id_ in fold['test_ids']})
    assert not {rows[i]['id'] for i in dev}&reserved
    features=local_features(rows);all_metrics=[];outputs=[];svd_reports=[]
    variants=config['variants']+['lr_tfidf_baseline','lr_hybrid_baseline']
    for scheme in ['duplicate_grouped','source_disjoint']:
        for setup in SETUPS:
            oof={variant:np.zeros((len(rows),len(LABELS))) for variant in variants}
            folds=sorted((r for r in audit if r['scheme']==scheme and r['setup']==setup),key=lambda r:r['fold'])
            for fold in folds:
                train=np.array([lookup[id_] for id_ in fold['train_ids']]);test=np.array([lookup[id_] for id_ in fold['test_ids']])
                assert not set(groups[train])&set(groups[test]) and not reserved&set(fold['train_ids']+fold['test_ids'])
                if scheme=='source_disjoint':assert not {rows[i]['site'] for i in train if rows[i]['site']!='(missing)'}&{rows[i]['site'] for i in test if rows[i]['site']!='(missing)'}
                path=cache/f'{scheme}_{setup}_{fold["fold"]}.npz'
                if path.exists():
                    with np.load(path) as stored:
                        assert np.array_equal(train,stored['train']) and np.array_equal(test,stored['test'])
                        for variant in variants:oof[variant][test]=stored[variant]
                    svd_reports.append(read(path.with_suffix('.json')))
                    print(f'Reused {scheme}/{setup}/{fold["fold"]+1}',flush=True);continue
                matrices,vectorizer=make_matrices(rows,train,test,baseline,features)
                x,xt=matrices['text_only'];width=x.shape[1]
                numeric,numeric_test=(m[:,width:] for m in matrices['text_heuristics'])
                inputs,svd_info=compact_matrices(x,xt,numeric,numeric_test,config)
                y=np.array([LABELS.index(rows[i]['label']) for i in train]);assert len(set(y))==len(LABELS)
                sizes=Counter(groups[train]);base=np.array([(baseline['pilot_training_weight'] if rows[i]['source']=='pilot' and setup=='combined' else 1)/sizes[groups[i]] for i in train])
                weights=effective_weights(y,base)
                old=BASE/'data'/f'{scheme}_{setup}_fold{fold["fold"]}.npz'
                with np.load(old) as prior:
                    assert np.array_equal(train,prior['training']) and np.array_equal(test,prior['test'])
                    oof['lr_tfidf_baseline'][test]=prior['text_only']
                    oof['lr_hybrid_baseline'][test]=prior['text_heuristics']
                for variant in config['variants']:
                    representation='svd' if variant=='lr_svd_control' else variant.split('_',1)[1]
                    fit,predict=inputs[representation];model=make_model(variant,config,baseline)
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter('always',ConvergenceWarning);model.fit(fit,y,sample_weight=weights)
                    if any(isinstance(w.message,ConvergenceWarning) for w in caught):raise RuntimeError('Convergence warning: '+variant)
                    oof[variant][test]=aligned(model,predict)
                    print(f'{scheme}/{setup}/fold{fold["fold"]+1}: {variant} done',flush=True)
                temp=path.with_suffix('.tmp.npz')
                np.savez_compressed(temp,train=train,test=test,**{variant:oof[variant][test] for variant in variants});temp.replace(path)
                svd_reports.append(dict(scheme=scheme,setup=setup,fold=fold['fold'],**svd_info));save(path.with_suffix('.json'),svd_reports[-1])
            for variant,p in oof.items():
                p[dev]/=p[dev].sum(axis=1,keepdims=True)
                for source in ['golden','pilot']:
                    idx=np.array([i for i in dev if rows[i]['source']==source]);m=metrics(rows,idx,p[idx],baseline)
                    result=dict(scheme=scheme,setup=setup,model=variant,source=source,metrics=m)
                    if source=='pilot':
                        old=np.array([old_rank(rows[i],baseline['seed']) for i in idx]);lr=oof['lr_tfidf_baseline'][idx,2]
                        result['p50_delta_vs_old_heuristic']=bootstrap_delta(rows,idx,p[idx,2],old,groups,baseline)
                        result['p50_delta_vs_lr_tfidf']=bootstrap_delta(rows,idx,p[idx,2],lr,groups,baseline)
                        strata=Counter(rows[i]['pilot_stratum'] for i in idx)
                        population=dict(high_original=962,high_expanded=3038,none=4000,uncertain=1000,random_control=1000)
                        design=np.array([population[rows[i]['pilot_stratum']]/strata[rows[i]['pilot_stratum']] for i in idx])
                        result['old_10k_design_weighted']=metrics(rows,idx,p[idx],baseline,design)
                    all_metrics.append(result)
                for i in dev:outputs.append(dict(id=rows[i]['id'],source=rows[i]['source'],label=rows[i]['label'],
                    scheme=scheme,setup=setup,model=variant,**{f'p_{j}':float(p[i,j]) for j in range(len(LABELS))}))
            save(report/'metrics.json',all_metrics);save(report/'svd_diagnostics.json',svd_reports)
    with (report/'oof_predictions.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(outputs[0]));writer.writeheader();writer.writerows(outputs)
    save(report/'validation.json',dict(new_model_fits=len(audit)*len(config['variants']),
        reserved_golden=holdout['golden_reserved'],holdout_predictions=0,identical_frozen_folds=True,
        source_separated_evaluation=True,new_llm_calls=0,current_10k_modified=False,metrics_records=len(all_metrics)))
    render(all_metrics,config,holdout)


def render(results,config,holdout):
    lines=['# Random Forest and XGBoost comparison','',
        f'All three training setups use the same development folds as logistic regression. The {holdout["golden_reserved"]} reserved golden records remain unused. No LLM calls, full-corpus scoring or changes to the 10k sample.','',
        'Random Forest is evaluated directly on sparse character TF-IDF, and on fold-local 96-component truncated SVD. XGBoost is evaluated on the compact text representation with/without document-local and URL-rule features, plus heuristic features alone. No domain identities, source-label tags, annotation reasons, or sampling-stratum assignments are predictors. SVD fitting and normalization are confined to training data. LR on the same SVD text features controls for compression. Original LR sparse/hybrid predictions are reused without refitting.','',
        'Fixed configurations, no hyperparameter search and no early stopping against test folds. All learners use the same effective class-balance, duplicate and human/Qwen reliability weights. The SVD rank/variance and library versions are recorded. This is an exploratory extension after earlier CV results, not a fresh independent benchmark; conditional bootstrap intervals do not correct for selecting among models.','',
        '## Combined training','',
        '| CV | Model | Human macro F1 | Qwen macro F1 | Qwen GE P@25 | P@50 | P@100 | P@50 gain vs sparse LR (95% bootstrap) |',
        '|---|---|---:|---:|---:|---:|---:|---|']
    for scheme in ['duplicate_grouped','source_disjoint']:
        for variant in ['lr_tfidf_baseline','lr_hybrid_baseline']+config['variants']:
            human=next(r for r in results if (r['scheme'],r['setup'],r['model'],r['source'])==(scheme,'combined',variant,'golden'))
            pilot=next(r for r in results if (r['scheme'],r['setup'],r['model'],r['source'])==(scheme,'combined',variant,'pilot'))
            p=pilot['metrics']['precision_at_k'];d=pilot['p50_delta_vs_lr_tfidf'];lo,hi=d['conditional_group_bootstrap_95']
            lines.append(f'| {scheme} | {variant} | {human["metrics"]["macro_f1"]:.3f} | {pilot["metrics"]["macro_f1"]:.3f} | {p["25"]:.1%} | {p["50"]:.1%} | {p["100"]:.1%} | {d["point"]:+.1%} ({lo:+.1%}, {hi:+.1%}) |')
    lines+=['','## All training setups','',
        '| CV | Training | Model | Label source | n | Macro F1 | GE P@50 |','|---|---|---|---|---:|---:|---:|']
    for r in results:
        m=r['metrics'];lines.append(f'| {r["scheme"]} | {r["setup"]} | {r["model"]} | {r["source"]} | {m["n"]} | {m["macro_f1"]:.3f} | {m["precision_at_k"]["50"]:.1%} |')
    lines+=['','## Per-class precision/recall: combined training','',
        '| CV | Model | Source | Class | Support | Precision | Recall | F1 |','|---|---|---|---|---:|---:|---:|---:|']
    for r in results:
        if r['setup']!='combined':continue
        for label,m in r['metrics']['per_class'].items():
            lines.append(f'| {r["scheme"]} | {r["model"]} | {r["source"]} | {label} | {m["support"]:.0f} | {m["precision"]:.3f} | {m["recall"]:.3f} | {m["f1-score"]:.3f} |')
    lines+=['','## Interpretation limits','',
        'Compare Random Forest sparse versus SVD to identify compression effects, then compare learners sharing SVD. A weaker tree result does not establish that all possible XGBoost settings are worse. A stronger result on Qwen labels does not establish stronger human-label validity. Source-disjoint results are essential because document styles and URL-rule flags can encode source biases. No model result establishes balanced actual class yields over the unscored 140k candidate pool. Problematic remains separate; all existing exclusions and sampling constraints still apply.']
    (BASE/'reports/trees/report.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    configure_mac_runtime()
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',type=Path,default=BASE/'trees_config.json')
    args=parser.parse_args()
    with threadpool_limits(limits=1):run(read(args.config))
