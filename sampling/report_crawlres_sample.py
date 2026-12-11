"""Readable selected-sample composition and execution provenance, no new labels."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys

import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir',type=Path,default=ROOT/'crawlres_sample_10k')
    args=parser.parse_args();out=args.dataset_dir
    rows=pq.read_table(out/'sample.parquet').to_pylist()
    summary=json.loads((out/'summary.json').read_text())
    policy=json.loads((out/'sampling_policy.json').read_text())
    cache=ROOT/policy['cache_dir'];records=[]
    lines=['# Sample composition','',
        'These are heuristic sampling pools, not assigned educational labels. Counts refer to the final unique sample.','',
        '| Requested pool | Records | Domains | Short / medium / long | Median normalized length | Suspect/language flags |',
        '|---|---:|---:|---|---:|---:|']
    for pool in policy['pools']:
        group=[r for r in rows if r['sampling_pool']==pool]
        lengths=Counter(r['length_bin'] for r in group)
        suspect=sum('possible_problematic_or_language_issue' in r['sampling_reasons'] for r in group)
        lines += [f'| {pool} | {len(group):,} | {len({r["domain"] for r in group})} | {lengths["short"]} / {lengths["medium"]} / {lengths["long"]} | {statistics.median(r["normalized_length"] for r in group):,.0f} | {suspect} |']
        for dimension,field in [('domain','domain'),('source','source'),('length','length_bin'),('rule','sampling_rule'),('actual_eligibility','eligible_heuristic_pool')]:
            for value,count in Counter(r[field] for r in group).most_common():
                records.append(dict(pool=pool,dimension=dimension,value=value,count=count,share=count/len(group)))
    lines += ['',f'Wikipedia: **{summary["wikipedia_total"]:,}**, with **{summary["wikipedia_short"]:,}** short records. Fallbacks: `{json.dumps(summary["fallbacks"],ensure_ascii=False)}`.','']
    for pool in policy['pools']:
        lines += [f'## {pool}: leading domains','', '| Domain | Documents |','|---|---:|']
        domains=Counter(r['domain'] for r in rows if r['sampling_pool']==pool)
        lines += [f'| {domain} | {count} |' for domain,count in domains.most_common(15)]
        lines += ['', 'Selection rules: '+json.dumps(dict(Counter(r['sampling_rule'] for r in rows if r['sampling_pool']==pool)),ensure_ascii=False)+'.','']
    lines += ['## Interpretation','',
        'Random control is selected first without educational-score constraints, but undergoes golden exclusion and selected-sample near-duplicate rejection. It is not a globally clustered near-duplicate simple random sample.', '',
        'Suspect signals include non-Wikipedia tt.* domains, suspicious literal vocabulary, or known non-Tatar language metadata. These signals do not themselves assign Problematic Content or None.', '',
        'The diagnostic review file is a subset of this sample. Full original text is retained in every export. `validation.json` records the completed automatic audit.']
    (out/'composition.md').write_text('\n'.join(lines)+'\n')
    with (out/'composition.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    provenance=dict(python=sys.version,platform=platform.platform(),
        uv_lock_sha256=hashlib.sha256((ROOT/'uv.lock').read_bytes()).hexdigest(),
        protected_guard_sha256=hashlib.sha256((cache/'protected.json.zlib').read_bytes()).hexdigest(),
        implementation_history=json.loads((cache/'code_migrations.json').read_text()) if (cache/'code_migrations.json').exists() else [],
        catalog_compaction=json.loads((cache/'catalog_compaction.json').read_text()) if (cache/'catalog_compaction.json').exists() else None)
    (out/'execution_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    print('\n'.join(lines[:12]))


if __name__=='__main__':main()
