"""Source-bias and conditional-yield diagnostics from development OOF scores."""
import csv
from collections import Counter,defaultdict
import json
import math

import numpy as np
from sklearn.metrics import f1_score,confusion_matrix

from experiment import BASE,ROOT,LABELS,read,save,load_rows,sha


def main():
    config=read(BASE/'config.json');reports=BASE/'reports';metrics=read(reports/'metrics.json')
    decision=read(reports/'candidate_scoring_decision.json');holdout=read(reports/'holdout_manifest.json');reserved=set(holdout['reserved_ids'])
    rows=load_rows(config);by_id={r['id']:r for r in rows}
    with (reports/'oof_predictions.csv').open(newline='') as handle:oof=list(csv.DictReader(handle))
    assert not reserved&{r['id'] for r in oof}
    lookup={(r['scheme'],r['setup'],r['features'],r['source']):r for r in metrics}
    result=dict(holdout_evaluated=False,source_diagnostics=[],conditional_yields={})
    lines=['# Source bias, expected yields, and sampling recommendation','',
        'All diagnostics below use development data only. Human-source and Qwen-source scores are not pooled as if they were equally reliable gold labels. No reserved holdout record receives a prediction.','',
        '| Setup | Human macro F1: grouped → unseen domains | Qwen macro F1: grouped → unseen domains | Qwen GE P@50: grouped → unseen domains |',
        '|---|---|---|---|']
    for setup in ['golden_only','pilot_only','combined']:
        a=lookup['duplicate_grouped',setup,'text_heuristics','golden'];b=lookup['source_disjoint',setup,'text_heuristics','golden']
        p=lookup['duplicate_grouped',setup,'text_heuristics','pilot'];q=lookup['source_disjoint',setup,'text_heuristics','pilot']
        result['source_diagnostics'].append(dict(setup=setup,human_grouped=a['metrics']['macro_f1'],human_unseen_domain=b['metrics']['macro_f1'],
            qwen_grouped=p['metrics']['macro_f1'],qwen_unseen_domain=q['metrics']['macro_f1'],
            qwen_p50_grouped=p['metrics']['precision_at_k']['50'],qwen_p50_unseen_domain=q['metrics']['precision_at_k']['50']))
        lines.append(f'| {setup} | {a["metrics"]["macro_f1"]:.3f} → {b["metrics"]["macro_f1"]:.3f} | {p["metrics"]["macro_f1"]:.3f} → {q["metrics"]["macro_f1"]:.3f} | {p["metrics"]["precision_at_k"]["50"]:.1%} → {q["metrics"]["precision_at_k"]["50"]:.1%} |')
    lines+=['','## Domain concentration','']
    development={r['id'] for r in oof}
    comparable=[r for r in rows if r['source']=='golden' and r['id'] in development and r['qwen_four_class']]
    result['existing_qwen_vs_human_on_development_only']=dict(n=len(comparable),
        agreement=sum(r['label']==r['qwen_four_class'] for r in comparable)/len(comparable),
        macro_f1=f1_score([r['label'] for r in comparable],[r['qwen_four_class'] for r in comparable],labels=LABELS,average='macro',zero_division=0),
        confusion_matrix=confusion_matrix([r['label'] for r in comparable],[r['qwen_four_class'] for r in comparable],labels=LABELS).tolist())
    agreement=result['existing_qwen_vs_human_on_development_only']
    lines.append(f'Existing Qwen versus human labels on the {len(comparable)} non-holdout golden records agree {agreement["agreement"]:.1%} of the time (macro F1 {agreement["macro_f1"]:.3f}). This is a label-source diagnostic, not a model-performance ceiling; no new Qwen calls or holdout inspection were used.')
    for source in ['golden','pilot']:
        subset=[r for r in rows if r['id'] in development and r['source']==source]
        counts=Counter(r['site'] for r in subset)
        top=[]
        for site,n in counts.most_common(8):top.append(dict(site=site,n=n,classes=dict(Counter(r['label'] for r in subset if r['site']==site))))
        result[source+'_sites']=top
        lines.append(f'- {source}: {len(counts)} source groups; largest groups: '+', '.join(f'{r["site"]} ({r["n"]})' for r in top)+'.')
    lines+=['','## What the ablations show','']
    result['text_only_ablation']=[]
    for scheme in ['duplicate_grouped','source_disjoint']:
        text=lookup[scheme,'combined','text_only','pilot'];domain=lookup[scheme,'combined','domain_only','pilot']
        gold=lookup[scheme,'combined','text_only','golden'];delta=text['p50_delta_bootstrap']
        result['text_only_ablation'].append(dict(scheme=scheme,golden_macro_f1=gold['metrics']['macro_f1'],
            pilot_macro_f1=text['metrics']['macro_f1'],pilot_p50=text['metrics']['precision_at_k']['50'],
            domain_only_p50=domain['metrics']['precision_at_k']['50'],delta_bootstrap=delta))
        lines.append(f'- {scheme}: combined text-only has human macro F1 {gold["metrics"]["macro_f1"]:.3f}, pilot macro F1 {text["metrics"]["macro_f1"]:.3f}, and GE P@50 {text["metrics"]["precision_at_k"]["50"]:.1%}; domain-only GE P@50 is {domain["metrics"]["precision_at_k"]["50"]:.1%}. Text-only P@50 gain over the old ranking is {delta["point"]:+.1%}, conditional-bootstrap interval {delta["conditional_group_bootstrap_95"][0]:+.1%} to {delta["conditional_group_bootstrap_95"][1]:+.1%}.')
    lines+=['','Text contains predictive information beyond explicit domain identity: text-only substantially outperforms domain-only, including on unseen sites. Adding document-local/URL heuristic features or hostname identity does not improve the strongest text-only result here. This suggests those additions introduce source/structure associations rather than useful complementary educational signals in this small training set. It does not prove the text model understands educational content: publisher styles, named entities and boilerplate can remain in text.','',
        'Text-only was a prelisted ablation, not the predeclared primary model. Its promising result is exploratory after comparing variants; it does not make the hybrid primary gate pass, and the bootstrap does not correct for selection among variants. Recommend a content-only ranker as the next candidate model, rather than adding more domain rules, while treating full-corpus class-yield estimates as unvalidated.','',
        '| Text-only CV | Label source | Class | Support | Precision | Recall | F1 |','|---|---|---|---:|---:|---:|---:|']
    for scheme in ['duplicate_grouped','source_disjoint']:
        for source in ['golden','pilot']:
            for label,m in lookup[scheme,'combined','text_only',source]['metrics']['per_class'].items():
                lines.append(f'| {scheme} | {source} | {label} | {m["support"]} | {m["precision"]:.3f} | {m["recall"]:.3f} | {m["f1-score"]:.3f} |')
    lines+=['',
        '## Conditional expected class yields','',
        'The following are empirical OOF label compositions of model-predicted buckets on the PILOT, reweighted to the OLD 10k sampling-stratum proportions. They are scenario estimates per 100 selected records, not calibrated estimates for the full 140k. Missing or very small buckets are unstable. Problematic is kept as its own label, never folded into None.','',
        '| CV | Predicted bucket | Pilot support | Expected per 100: None | Minimal–Basic | Good–Excellent | Problematic |','|---|---|---:|---:|---:|---:|---:|']
    population=dict(high_original=962,high_expanded=3038,none=4000,uncertain=1000,random_control=1000)
    pilot=[r for r in rows if r['source']=='pilot'];old_estimate={}
    for label in LABELS:
        estimate=variance=0
        for stratum,N in population.items():
            subset=[r for r in pilot if r['pilot_stratum']==stratum];n=len(subset)
            p=sum(r['label']==label for r in subset)/n;w=N/10000
            estimate+=w*p;variance+=w*w*(1-n/N)*p*(1-p)/(n-1)
        se=math.sqrt(variance)
        old_estimate[label]=dict(fraction=estimate,expected_old_10k_count=10000*estimate,
            approximate_stratified_95=[max(0,estimate-1.96*se),min(1,estimate+1.96*se)])
    result['old_10k_design_based_class_estimates']=old_estimate
    for scheme in ['duplicate_grouped','source_disjoint']:
        subset=[r for r in oof if (r['scheme'],r['setup'],r['features'],r['source'])==(scheme,config['primary_setup'],config['primary_features'],'pilot')]
        strata=Counter(by_id[r['id']]['pilot_stratum'] for r in subset)
        population=dict(high_original=962,high_expanded=3038,none=4000,uncertain=1000,random_control=1000)
        groups=defaultdict(list)
        for r in subset:
            probs=np.array([float(r[f'p_{j}']) for j in range(4)])
            assert np.isclose(probs.sum(),1,atol=1e-6)
            groups[LABELS[int(probs.argmax())]].append(r)
        buckets={}
        for predicted in LABELS:
            bucket=groups[predicted];weights=Counter()
            for r in bucket:
                stratum=by_id[r['id']]['pilot_stratum'];weights[r['label']]+=population[stratum]/strata[stratum]
            total=sum(weights.values());composition={label:weights[label]/total if total else None for label in LABELS}
            buckets[predicted]=dict(support=len(bucket),old_10k_weighted_composition=composition)
            lines.append(f'| {scheme} | {predicted} | {len(bucket)} | '+' | '.join(f'{100*composition[label]:.1f}' if total else 'N/A' for label in LABELS)+' |')
        # A feasibility illustration only. Not an allocation recommendation.
        if all(buckets[label]['support']>=20 for label in LABELS[:3]):
            q=np.array([[buckets[pred]['old_10k_weighted_composition'][label] for pred in LABELS[:3]] for label in LABELS])
            a=np.stack([q[0]-q[1],q[0]-q[2],np.ones(3)]);b=np.array([266-164,54-164,9500])
            allocation=np.linalg.lstsq(a,b,rcond=None)[0]
            feasible=bool(np.all(allocation>=0) and np.max(np.abs(a@allocation-b))<1e-6)
            buckets['balance_scenario']=dict(feasible_under_this_proxy_only=feasible,
                implied_additional_predicted_bucket_counts=allocation.tolist(),
                caveat='Mathematical illustration using old-10k-weighted noisy pilot composition, without 140k candidate inventory, caps or external calibration. Not approved sampling quotas.')
        result['conditional_yields'][scheme]=buckets
    lines+=['','Under either primary-model conditional-bucket matrix, the illustrative equal-class equations require a negative bucket allocation. Thus, even transporting this old-10k proxy unchanged would not justify balancing by simply choosing counts from the three argmax buckets. This is not a proof of impossibility for richer score-threshold sampling or a different model; those require their own validation and candidate inventory.']
    lines+=['','The 500 fixed pilot labels contain 164 None, 266 Minimal–Basic, 54 Good–Excellent, and 16 Problematic. With no additional Problematic records, balancing the final 9,984 non-problematic records requires approximately 3,164 additional None, 3,062 Minimal–Basic, and 3,274 Good–Excellent. Each additional Problematic reduces each final educational-class target by roughly one third. This desired label composition does not imply equal predicted-bucket sampling quotas.','',
        'A conditional-bucket confusion matrix cannot be transported from the selected 500 to 140k without a shift assumption. IPW here adjusts only the known selection into the old 10k; selection into that 10k had domain caps, heuristics and near-duplicate exclusions. It does not identify 140k class prevalences or precision. Ranking Precision@K likewise does not establish the yield of thousands of lower-ranked candidates.','',
        '## Recommendation','',f'Candidate-scoring gate passed: **{decision["justified"]}**.']
    lines+=['','Design-based estimates for the EXISTING 10k from the stratified 500 (Qwen error excluded from the intervals):']
    for label,estimate in old_estimate.items():
        lo,hi=estimate['approximate_stratified_95']
        lines.append(f'- {label}: {estimate["fraction"]:.1%} (approximate 95% {lo:.1%}–{hi:.1%}), about {estimate["expected_old_10k_count"]:.0f} of 10,000. Not an estimate for a newly selected 9,500 or for all 140k.')
    if not decision['justified']:
        lines+=['','Do not replace the current sampler or select the remaining 9,500 on these classifier scores. No full-candidate scoring was performed. The experiment does not justify a claim that model-assisted allocation will produce balanced actual classes. Keep the fixed 500 and the published 10k unchanged. Use the source-separated metrics, domain stress test and conditional-yield tables to identify whether content generalization, sparse Good–Excellent supervision, label-source disagreement, or sampling shift is the limiting issue.',
            '', 'The next defensible sampling design would retain the original-high route separately, use any classifier as an experimental ranking signal rather than a trusted class label, retain a broad random audit/control component, and allocate iteratively by estimated label yields rather than equal predicted-class counts. Its exact 9,500 quotas remain unvalidated. No further annotations are requested or run in this task.']
    else:
        lines+=['','The gate supports exploratory scoring, subject to a full eligible-candidate inventory and the sampling constraints below. It does not validate actual 9,500 class yields. Candidate scoring must use development-only fitting and leave the holdout untouched.']
    lines+=['','Any later 9,500 selection must:','',
        '- Begin with the eligible exact-match, paired FineWeb/crawl-res population (historically 140,617 unique rows) and exclude all 500 fixed pilot IDs/URLs/texts; about 140,117 remain before new checks.',
        '- Exclude ALL golden records and the reserved native FineWeb test, not just the newly frozen 311; retain connected-ID/URL/hash quarantine and the denser literal guard.',
        '- Deduplicate exact/compact text, original IDs and normalized URLs; apply selected-sample 5-word Jaccard >=0.9 screening against the fixed 500 as well as new selections.',
        '- Apply final-10k source caps to the fixed 500 plus proposed additions: 1,000 per domain-cap group; all Wikipedia hosts share one group, KPFU subdomains another; Wikipedia <=1,000 and <=15% short.',
        '- Preserve source collection and length diversity and record every score, selection stratum, rule and seed; handle high predicted Problematic separately and report its actual yield.',
        '- Validate feasibility and class-yield uncertainty before committing sampling quotas or publishing a replacement. No such replacement was made here.']
    save(reports/'yield_and_bias_analysis.json',result)
    (reports/'yield_and_bias_analysis.md').write_text('\n'.join(lines)+'\n')
    # Verify no protected example appears in any recorded training/evaluation fold.
    folds=read(reports/'fold_audit.json')
    assert all(not reserved&set(f['train_ids']+f['test_ids']) for f in folds)
    save(reports/'validation.json',dict(reserved_golden=holdout['golden_reserved'],holdout_predictions=0,
        reserved_ids_disjoint_from_all_folds=True,metrics_records=len(metrics),oof_rows=len(oof),
        training_setups=['golden_only','pilot_only','combined'],new_llm_calls=0,new_human_annotations=0,
        current_10k_modified=False,input_sha256=sha(ROOT/config['input'])))
    print('\n'.join(lines))


if __name__=='__main__':main()
