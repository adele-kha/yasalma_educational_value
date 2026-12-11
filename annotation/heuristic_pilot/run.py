"""Frozen, stratified, blinded Qwen pilot of the exact-only 10k heuristics."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
sys.path.insert(0,str(BASE.parent/'evaluation'))
from evaluate import annotate, request, LABELS, sum_usage
from merge_classes import GROUPS, FOUR_GROUPS


def read(path):return json.loads(path.read_text())


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');temp.replace(path)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def group(row):
    pool=row['sampling_pool']
    if pool=='high_candidates':
        assert row['high_candidate_tier'] in ['original','expanded']
        return 'high_'+row['high_candidate_tier']
    return {'none_candidates':'none','uncertain':'uncertain','random_control':'random_control'}[pool]


def draw(rows,allocation,seed,excluded=()):
    rng=random.Random(seed);excluded=set(excluded);chosen=[]
    assert len({r['id'] for r in rows})==len(rows)
    for name,budget in allocation.items():
        candidates=sorted((r for r in rows if group(r)==name and r['id'] not in excluded),key=lambda r:r['id'])
        if len(candidates)<budget:raise ValueError(f'Insufficient unselected {name}: {len(candidates)} < {budget}')
        chosen.extend(rng.sample(candidates,budget))
    rng.shuffle(chosen)
    assert len({r['id'] for r in chosen})==sum(allocation.values())
    return chosen


def wilson(k,n):
    if not n:return None
    z=1.959963984540054;den=1+z*z/n;centre=(k/n+z*z/(2*n))/den
    half=z*math.sqrt(k/n*(1-k/n)/n+z*z/(4*n*n))/den
    return [max(0,centre-half),min(1,centre+half)]


def proportions(labels):
    counts=Counter(labels);n=len(labels)
    targets={'good_excellent':['Good','Excellent'],'basic_or_higher':['Basic','Good','Excellent'],
             'none':['None'],'none_minimal':['None','Minimal'],'problematic':['Problematic Content']}
    return dict(n=n,labels={label:counts[label] for label in LABELS},rates={
        key:dict(count=sum(counts[x] for x in values),fraction=sum(counts[x] for x in values)/n if n else None,
                 wilson_95=wilson(sum(counts[x] for x in values),n)) for key,values in targets.items()})


def prepare(config,round_no):
    output=BASE/'runs'/f'round_{round_no:02d}';data=BASE/'data'/f'round_{round_no:02d}.parquet'
    output.mkdir(parents=True,exist_ok=True);data.parent.mkdir(parents=True,exist_ok=True)
    frozen=dict(config=config,round=round_no,sampling_seed=config['seed']+round_no-1,
        prompt_sha256=sha(ROOT/config['prompt']),runner_sha256=sha(Path(__file__)),
        annotator_sha256=sha(BASE.parent/'evaluation/evaluate.py'))
    path=output/'manifest.json'
    if path.exists():
        prior=read(path)
        assert all(prior[key]==value for key,value in frozen.items()),'Frozen experiment changed; create a new experiment version.'
        assert data.exists() and sha(data)==prior['sample_sha256']
        return output,data,prior
    excluded=set()
    for previous in sorted((BASE/'runs').glob('round_*/manifest.json')):
        prior=read(previous)
        assert prior['config']['repo']==config['repo'] and prior['config']['revision']==config['revision']
        excluded.update(prior['selected_ids'])
    fs=HfFileSystem()
    with fs.open(f'datasets/{config["repo"]}@{config["revision"]}/sample.parquet','rb') as handle:
        parquet=pq.ParquetFile(handle)
        metadata=parquet.read(columns=['id','sampling_pool','high_candidate_tier']).to_pylist()
        assert len(metadata)==10000
        selected=draw(metadata,config['allocation'],frozen['sampling_seed'],excluded)
        selected_ids={r['id'] for r in selected};wanted={i for i,r in enumerate(metadata) if r['id'] in selected_ids}
        records={};offset=0
        for index in range(parquet.num_row_groups):
            end=offset+parquet.metadata.row_group(index).num_rows
            positions=sorted(i-offset for i in wanted if offset<=i<end)
            if positions:
                for row in parquet.read_row_group(index).take(pa.array(positions,pa.int64())).to_pylist():records[row['id']]=row
            offset=end
    rows=[dict(records[row['id']],pilot_stratum=group(row)) for row in selected]
    assert all(r['text']==r['fineweb_text'] and r['match_label']=='exact_match' for r in rows)
    pq.write_table(pa.Table.from_pylist(rows),data,compression='zstd')
    frozen.update(created_at=datetime.now(timezone.utc).isoformat(),population_counts=dict(Counter(group(r) for r in metadata)),
        selected_ids=[r['id'] for r in rows],excluded_prior_round_ids=sorted(excluded),sample_sha256=sha(data),
        blinded_inputs=['text'],no_human_ground_truth=True)
    save(path,frozen)
    (output/'prompt_snapshot.txt').write_text((ROOT/config['prompt']).read_text())
    print('Frozen allocation:',dict(Counter(r['pilot_stratum'] for r in rows)),flush=True)
    return output,data,frozen


def infer(config,output,rows,manifest):
    key=os.environ.get('NEBIUS_API_KEY')
    if not key:raise ValueError('Set NEBIUS_API_KEY via uv run --env-file .env')
    predictions={};checkpoint=output/'predictions.jsonl'
    if checkpoint.exists():
        for line in checkpoint.read_text().splitlines():
            p=json.loads(line);predictions[p['id']]=p
    assert set(predictions)<=set(manifest['selected_ids'])
    pending=[r for r in rows if predictions.get(r['id'],{}).get('status')!='ok']
    if not pending:return predictions
    catalog=request(config['base_url'],key,'/models')
    save(output/'model_catalog.json',catalog)
    if config['model'] not in {r['id'] for r in catalog['data']}:raise ValueError('Configured Qwen model unavailable; no replacement selected.')
    args=SimpleNamespace(**config);prompt=(output/'prompt_snapshot.txt').read_text()
    assert hashlib.sha256(prompt.encode()).hexdigest()==manifest['prompt_sha256']
    save(output/'execution.json',dict(started_at=datetime.now(timezone.utc).isoformat(),pending=len(pending),
        request_fields=['model','messages: user prompt with text only','temperature','max_tokens']))
    print(f'{config["model"]}: {len(pending)} requests pending',flush=True)
    with checkpoint.open('a') as log,ThreadPoolExecutor(max_workers=config['workers']) as executor:
        # Only these two fields cross into the annotator. No URLs, groups, tiers,
        # scores or matched terms are available to request construction.
        futures=[executor.submit(annotate,dict(id=r['id'],text=r['text']),args,prompt,key) for r in pending]
        for index,future in enumerate(as_completed(futures),1):
            pred=future.result();log.write(json.dumps(pred,ensure_ascii=False)+'\n');log.flush()
            predictions[pred['id']]=pred
            print(f'{index}/{len(pending)} {pred["status"]}',flush=True)
    return predictions


def report(config,output,rows,predictions,manifest):
    successful=[r for r in rows if predictions.get(r['id'],{}).get('status')=='ok']
    stats={name:proportions([predictions[r['id']]['label'] for r in successful if r['pilot_stratum']==name]) for name in config['allocation']}
    weighted={}
    high_names=['high_original','high_expanded'];population=manifest['population_counts']
    if all(stats[name]['n']==config['allocation'][name] for name in high_names):
        for target in ['good_excellent','basic_or_higher']:
            weighted[target]=sum(population[name]*stats[name]['rates'][target]['fraction'] for name in high_names)/sum(population[name] for name in high_names)
    summary=dict(complete=len(successful)==len(rows),selected=len(rows),successful=len(successful),
        groups=stats,weighted_high_rates=weighted,usage=dict(sum_usage(predictions)),
        failed_ids=[r['id'] for r in rows if r not in successful],human_review_performed=False)
    annotated=[];comparisons=[]
    for row in successful:
        pred=predictions[row['id']];label=pred['label'];name=row['pilot_stratum']
        primary=(label in ['Good','Excellent']) if name.startswith('high_') else label=='None' if name=='none' else None
        record=dict(id=row['id'],fineweb_id=row['fineweb_id'],pilot_stratum=name,url=row.get('url'),
            domain=row['domain'],length_bin=row['length_bin'],sampling_rule=row['sampling_rule'],
            qwen_label=label,qwen_reason=pred['reason'],primary_hypothesis_supported=primary,
            qwen_three_class=next(k for k,v in GROUPS.items() if label in v),
            qwen_four_class=next(k for k,v in FOUR_GROUPS.items() if label in v))
        comparisons.append(record);annotated.append(dict(row,**{k:v for k,v in record.items() if k not in row}))
    save(output/'summary.json',summary)
    if annotated:pq.write_table(pa.Table.from_pylist(annotated),BASE/'data'/(output.name+'_annotated.parquet'),compression='zstd')
    if comparisons:
        with (output/'comparisons.csv').open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(comparisons[0]));writer.writeheader();writer.writerows(comparisons)
        random_ids=set(random.Random(config['seed']+manifest['round']-1).sample(manifest['selected_ids'],min(10,len(rows))))
        review=[dict(r,review_selection='random' if r['id'] in random_ids else 'major_disagreement') for r in comparisons if r['id'] in random_ids or
            (r['pilot_stratum'].startswith('high_') and r['qwen_label'] in ['None','Problematic Content']) or
            (r['pilot_stratum']=='none' and r['qwen_label'] in ['Good','Excellent'])]
        save(output/'human_review_queue.json',review)
    lines=['# Heuristic pilot: round '+str(manifest['round']),'',
        f'Coverage: **{len(successful)}/{len(rows)}**. Model: `{config["model"]}`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.','',
        '| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |','|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,s in stats.items():lines.append('| '+name+' | '+str(s['n'])+' | '+' | '.join(str(s['labels'][label]) for label in LABELS)+' |')
    lines+=['','| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |','|---|---|---:|---|']
    def rate(s,key,interval=False):
        r=s['rates'][key]
        if r['fraction'] is None:return 'N/A'
        text=f'{r["count"]}/{s["n"]} = {r["fraction"]:.1%}'
        if interval:text+=f' ({r["wilson_95"][0]:.1%}–{r["wilson_95"][1]:.1%})'
        return text
    for name,s in stats.items():lines.append(f'| {name} | {rate(s,"good_excellent",True)} | {rate(s,"basic_or_higher")} | {rate(s,"none",True)} |')
    lines+=['','High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.']
    for target,value in weighted.items():lines.append(f'- Weighted high pool, {target}: **{value:.1%}**.')
    for title,groups in [('Three-class merge',GROUPS),('Four-class merge',FOUR_GROUPS)]:
        lines+=['','## '+title,'','| Stratum | '+' | '.join(groups)+' |','|---|'+'---:|'*len(groups)]
        for name,s in stats.items():lines.append('| '+name+' | '+' | '.join(str(sum(s['labels'][v] for v in values)) for values in groups.values())+' |')
    lines+=['','## Interpretation and limitations','',
        'Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.',
        '', 'Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.',
        '', 'The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.',
        '', 'Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.',
        '', 'Token usage (provider-reported; successful and failed attempts retained by the request helper): `'+json.dumps(summary['usage'])+'`.']
    # Descriptive metadata checks, avoiding tiny-domain performance claims.
    lines+=['','## Selected metadata','']
    for name in config['allocation']:
        subset=[r for r in rows if r['pilot_stratum']==name]
        lines.append(f'- {name}: lengths {dict(Counter(r["length_bin"] for r in subset))}; top domains {Counter(r["domain"] for r in subset).most_common(5)}.')
    (output/'report.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(dict(complete=summary['complete'],groups=stats,weighted_high_rates=weighted,usage=summary['usage']),indent=2),flush=True)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--round',type=int,default=1)
    parser.add_argument('--stage',choices=['sample','annotate','report','all'],default='all')
    parser.add_argument('--config',type=Path,default=BASE/'config.json')
    args=parser.parse_args();assert args.round>0
    config=read(args.config);assert config['temperature']==0
    output,data,manifest=prepare(config,args.round)
    if args.stage=='sample':return
    rows=pq.read_table(data).to_pylist()
    if args.stage=='report':
        predictions={p['id']:p for p in (json.loads(line) for line in (output/'predictions.jsonl').read_text().splitlines())}
    else:predictions=infer(config,output,rows,manifest)
    summary=report(config,output,rows,predictions,manifest)
    if not summary['complete']:raise SystemExit('Incomplete annotations; rerun the same round to resume failures.')


if __name__=='__main__':main()
