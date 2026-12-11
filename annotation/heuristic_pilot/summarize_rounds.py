"""Validate fresh pilot rounds and summarize their existing predictions."""
import argparse
import csv
import json

import pyarrow.parquet as pq

from run import BASE, LABELS, GROUPS, FOUR_GROUPS, read, save, proportions, sha


def summarize(rounds):
    assert rounds and len(set(rounds))==len(rounds)
    manifests=[];summaries=[];rows=[];comparisons=[];seen=set();seen_hashes=set();seen_fineweb=set()
    for number in sorted(rounds):
        folder=BASE/'runs'/f'round_{number:02d}'
        manifest=read(folder/'manifest.json');summary=read(folder/'summary.json')
        assert summary['complete'] and summary['successful']==summary['selected']
        if manifests:
            for key in ['config','prompt_sha256','runner_sha256','annotator_sha256','population_counts']:
                assert manifest[key]==manifests[0][key],f'Rounds differ in {key}'
        assert sha(BASE/'data'/f'round_{number:02d}.parquet')==manifest['sample_sha256']
        sample=pq.read_table(BASE/'data'/f'round_{number:02d}_annotated.parquet').to_pylist()
        ids={r['id'] for r in sample};hashes={r['normalized_text_sha256'] for r in sample}
        fineweb={r['fineweb_id'] for r in sample}
        assert len(sample)==len(ids)==len(hashes)==len(fineweb)==summary['selected']
        assert ids==set(manifest['selected_ids'])
        assert not ids&seen and not hashes&seen_hashes and not fineweb&seen_fineweb
        assert seen<=set(manifest['excluded_prior_round_ids']), 'Earlier rounds were not reserved'
        predictions={}
        for line in (folder/'predictions.jsonl').read_text().splitlines():
            p=json.loads(line);predictions[p['id']]=p
        assert set(predictions)==ids
        for row in sample:
            p=predictions[row['id']]
            assert p['status']=='ok' and p['finish_reason']=='stop' and p['label']==row['qwen_label']
            assert row['qwen_label'] in LABELS and row['text']==row['fineweb_text'] and row['match_label']=='exact_match'
        validation=dict(rows=len(sample),selected_ids_match=True,unique_ids=len(ids),
            overlap_with_earlier_round_ids=len(ids&seen),overlap_with_earlier_round_texts=len(hashes&seen_hashes),
            overlap_with_earlier_round_fineweb_ids=len(fineweb&seen_fineweb),
            successful_responses=len(predictions),full_fineweb_text_preserved=True,exact_matches_only=True,
            original_sample_sha_verified=True,
            reason_word_limit_warnings=sum(bool(p.get('validation_warnings')) for p in predictions.values()),hf_modified=False)
        save(folder/'validation.json',validation)
        with (folder/'comparisons.csv').open(encoding='utf-8-sig',newline='') as handle:
            entries=list(csv.DictReader(handle))
        assert len(entries)==len(ids) and {r['id'] for r in entries}==ids
        assert all(r['qwen_label']==predictions[r['id']]['label'] for r in entries)
        comparisons.extend(dict(round=number,**r) for r in entries)
        seen.update(ids);seen_hashes.update(hashes);seen_fineweb.update(fineweb)
        manifests.append(manifest);summaries.append((number,summary));rows.extend(sample)
    config=manifests[0]['config'];population=manifests[0]['population_counts']
    stats={name:proportions([r['qwen_label'] for r in rows if r['pilot_stratum']==name]) for name in config['allocation']}
    high=['high_original','high_expanded']
    weighted={target:sum(population[name]*stats[name]['rates'][target]['fraction'] for name in high)/sum(population[name] for name in high)
        for target in ['good_excellent','basic_or_higher']}
    output=BASE/'reports'/('rounds_'+'_'.join(f'{n:02d}' for n in sorted(rounds)))
    save(output/'summary.json',dict(rounds=sorted(rounds),rows=len(rows),unique_ids=len(seen),
        unique_texts=len(seen_hashes),groups=stats,weighted_high_rates=weighted,
        model=config['model'],human_ground_truth=False))
    with (output/'comparisons.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(comparisons[0]));writer.writeheader();writer.writerows(comparisons)
    lines=['# Heuristic pilot: combined rounds '+', '.join(map(str,sorted(rounds))),'',
        f'**{len(rows)} unique texts**, with no repeated crawl IDs, FineWeb IDs or normalized text hashes. All annotations succeeded. Source revision, Qwen model, prompt, settings and heuristics match across rounds. Each later round explicitly excluded all IDs from earlier included rounds.','',
        '| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,s in stats.items():lines.append('| '+name+' | '+str(s['n'])+' | '+' | '.join(str(s['labels'][label]) for label in LABELS)+' |')
    lines+=['','| Stratum | Good/Excellent | Basic+ | None | None/Minimal |','|---|---|---|---|---|']
    for name,s in stats.items():
        cells=[]
        for target in ['good_excellent','basic_or_higher','none','none_minimal']:
            r=s['rates'][target];low,high_ci=r['wilson_95']
            cells.append(f'{r["count"]}/{s["n"]} = {r["fraction"]:.1%} ({low:.1%}–{high_ci:.1%})')
        lines.append('| '+name+' | '+' | '.join(cells)+' |')
    lines+=['','Parentheses show marginal 95% Wilson intervals, without finite-population correction.','',
        '| Round | Original high: Good/Excellent | Expanded high: Good/Excellent | None candidates: None |','|---|---:|---:|---:|']
    for number,summary in summaries:
        cells=[]
        for name,target in [('high_original','good_excellent'),('high_expanded','good_excellent'),('none','none')]:
            s=summary['groups'][name];r=s['rates'][target];cells.append(f'{r["count"]}/{s["n"]} ({r["fraction"]:.1%})')
        lines.append(f'| {number} | '+' | '.join(cells)+' |')
    lines+=['','Overall high-pool point estimates weight original and expanded rates by population counts 962 and 3,038, not their equal pilot sample sizes.']
    lines.extend(f'- {target}: **{value:.1%}**.' for target,value in weighted.items())
    for title,groups in [('Three-class merge',GROUPS),('Four-class merge',FOUR_GROUPS)]:
        lines+=['','## '+title,'','| Stratum | '+' | '.join(groups)+' |','|---|'+'---:|'*len(groups)]
        for name,s in stats.items():lines.append('| '+name+' | '+' | '.join(str(sum(s['labels'][label] for label in labels)) for labels in groups.values())+' |')
    lines+=['','These results measure agreement with Qwen, not human-verified precision or accuracy. Small samples and domain clustering limit interpretation; the binomial intervals do not adjust for domain-level dependence. No post-hoc pass threshold or heuristic change was introduced. Fresh rounds improve sampling coverage but do not remove systematic model or heuristic bias. No additional inference or HF publication was performed by this summary script.']
    (output/'report.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rounds',nargs='+',type=int,required=True)
    args=parser.parse_args();summarize(args.rounds)
