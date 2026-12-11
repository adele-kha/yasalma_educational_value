"""Export existing golden and pilot labels without any new annotation calls."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

from run import BASE, ROOT, read, save, sha

REPO='yasalma/mapped-crawlres-fineweb'
REVISION='202b08e58f0615f1c1db1acbd372ce2c56188f9a'
ANCESTOR='20bddcdcd0b1e5286d2ccf0645ecc8c9d9da1c60'


def predictions(path):
    result={}
    for line in path.read_text().splitlines():
        row=json.loads(line);result[row['id']]=row
    assert all(r['status']=='ok' for r in result.values())
    return result


def remote(fs,revision,columns=None):
    with fs.open(f'datasets/{REPO}@{revision}/data/test/golden.parquet','rb') as handle:
        return pq.read_table(handle,columns=columns).to_pylist()


def main():
    config=read(BASE/'config.json');fs=HfFileSystem()
    current=remote(fs,REVISION)
    old=remote(fs,ANCESTOR,['reference_id']+list(current[0]))
    assert len(current)==len(old)==1557
    assert all({k:r[k] for k in now}==now for now,r in zip(current,old))
    mapped={r['reference_id']:r for r in old};assert len(mapped)==1557
    humans=pq.read_table(ROOT/'annotation/data/tat_Cyrl-train.parquet').to_pylist()
    golden_run=ROOT/'annotation/evaluation/runs/qwen38-27b-human-inspired'
    golden_manifest=read(golden_run/'manifest.json');golden_predictions=predictions(golden_run/'predictions.jsonl')
    assert sha(ROOT/'annotation/data/tat_Cyrl-train.parquet')==golden_manifest['source_sha256']
    fields=['subset','id','golden_id','fineweb_id','upstream_fineweb_id','crawl_res_id','text','crawl_res_text',
        'url','fineweb_urls','upstream_fineweb_url','crawl_res_url','match_label',
        'human_labels','human_raw_labels','human_label','human_three_class','human_four_class',
        'qwen_label','qwen_three_class','qwen_four_class','qwen_reason','qwen_model','prompt_sha256',
        'heuristic_label','sampling_pool','eligible_heuristic_pool','high_candidate_tier','pilot_stratum','pilot_round',
        'sampling_rule','sampling_reasons','educational_terms','educational_terms_prefix',
        'domain','length_bin','source_dataset','source_revision']
    result=[]
    for human in humans:
        id_=human['id'];r=mapped[id_];pred=golden_predictions[id_]
        assert r['fineweb_text']==human['text'] and pred['label']==r['qwen_educational_value']
        assert r['human_educational_value_raw_labels']==human['educational_value_labels']
        result.append(dict(subset='golden',id=id_,golden_id=id_,fineweb_id=r['fineweb_id'],
            upstream_fineweb_id=r['upstream_fineweb_id'],crawl_res_id=r['crawl_res_id'],text=r['fineweb_text'],
            crawl_res_text=r['crawl_res_text'],url=r['upstream_fineweb_url'] or next(iter(r['fineweb_urls']),None),
            fineweb_urls=r['fineweb_urls'],upstream_fineweb_url=r['upstream_fineweb_url'],crawl_res_url=r['crawl_res_url'],
            match_label=r['match_label'],human_labels=r['human_educational_value_labels'],
            human_raw_labels=r['human_educational_value_raw_labels'],human_label=r['human_educational_value'],
            human_three_class=r['human_educational_value_three_classes'],human_four_class=r['human_educational_value_four_classes'],
            qwen_label=pred['label'],qwen_three_class=r['qwen_educational_value_three_classes'],
            qwen_four_class=r['qwen_educational_value_four_classes'],qwen_reason=pred['reason'],qwen_model=pred['model'],
            prompt_sha256=golden_manifest['prompt_sha256'],source_dataset=REPO,source_revision=REVISION))
    for number in range(1,6):
        folder=BASE/'runs'/f'round_{number:02d}';manifest=read(folder/'manifest.json')
        assert manifest['config']==config and manifest['prompt_sha256']==golden_manifest['prompt_sha256']
        rows=pq.read_table(BASE/'data'/f'round_{number:02d}_annotated.parquet').to_pylist()
        preds=predictions(folder/'predictions.jsonl')
        assert len(rows)==100 and {r['id'] for r in rows}==set(manifest['selected_ids'])
        for r in rows:
            assert r['text']==r['fineweb_text'] and r['match_label']=='exact_match' and r['qwen_label']==preds[r['id']]['label']
            out={key:r.get(key) for key in fields if key in r}
            out.update(subset='pilot',golden_id=None,crawl_res_id=r['id'],crawl_res_url=r.get('url'),
                url=r.get('upstream_fineweb_url') or next(iter(r['fineweb_urls']),r.get('url')),
                human_labels=[],human_raw_labels=[],human_label=None,human_three_class=None,human_four_class=None,
                qwen_model=preds[r['id']]['model'],prompt_sha256=manifest['prompt_sha256'],pilot_round=number,
                heuristic_label={'high_candidates':'high','none_candidates':'none','uncertain':'uncertain','random_control':'random_control'}[r['sampling_pool']],
                source_dataset=config['repo'],source_revision=config['revision'])
            result.append(out)
    assert len(result)==len({r['id'] for r in result})==2057
    golden_hashes={hashlib.sha256(r['text'].encode()).hexdigest() for r in result[:1557]}
    pilot_hashes={hashlib.sha256(r['text'].encode()).hexdigest() for r in result[1557:]}
    assert len(pilot_hashes)==500 and not golden_hashes&pilot_hashes
    assert all(r['qwen_label'] and r['qwen_model']==config['model'] for r in result)
    serialized=[{key:json.dumps(r[key],ensure_ascii=False) if isinstance(r.get(key),(list,dict)) else
        '' if r.get(key) is None else str(r[key]) for key in fields} for r in result]
    target=ROOT/'golden_plus_500_qwen.csv'
    with target.open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(serialized)
    csv.field_size_limit(10_000_000)
    with target.open(encoding='utf-8-sig',newline='') as handle:assert list(csv.DictReader(handle))==serialized
    policy=read(ROOT/'sampling/configs/crawlres_10k.json');extra=read(ROOT/'sampling/configs/crawlres_10k_exact.json')
    extra.pop('base_policy');policy.update(extra)
    description='''CURRENT HEURISTICS: exact-match 10k sample and its 500-document Qwen pilot

STATUS
These are the rules actually used for the current sample and all five pilot
rounds. The stricter high-value rules discussed after the pilot were proposals;
they have NOT replaced these rules. Pools are sampling hypotheses, not labels.
No LLM, embedding, human educational label or model prediction selected the 10k
or the 500. Qwen was called only AFTER selection, with FineWeb text and the
unchanged human-inspired prompt; heuristic metadata and URLs were hidden.

CSV GUIDE
golden_plus_500_qwen.csv contains 1,557 original golden records and 500 pilot
records. subset identifies golden versus pilot. text is full FineWeb plain text;
crawl_res_text is the full original Markdown when a counterpart exists. Existing
human and Qwen judgments apply to text, not necessarily the non-exact Markdown.
Golden match types are retained; pilot matches are all exact_match. Existing
Qwen3.8-27B human-inspired annotations are reused; no new inference was run for
this export. qwen_reason preserves each saved justification.
Human labels are absent for pilot rows. human_labels preserves all normalized
human votes; human_raw_labels retains their original spelling. human_label is
blank if golden votes disagree (3 records); these disagreements are not removed.
Golden records retain their original reference ID in id and golden_id; pilot id
is the crawl-res ID. Four repeated full texts already exist among the original
golden records; all original records are preserved. The 500 pilot texts are
unique and have no exact full-text overlap with golden. Empty heuristic fields
for golden mean no pilot heuristic assignment, not an educational None label.
Lists are JSON inside CSV cells; CSV quoting preserves multiline full texts.

ELIGIBILITY, NORMALIZATION AND LEAKAGE
Use only paired exact_match rows from the golden-excluded mapping train data.
Exact means equality of canonical visible word/number sequences after Markdown
rendering, HTML unescaping, NFKC, case folding and whitespace normalization,
not byte-for-byte equality of the two representations. Reject blank content.
The sampler inherits global golden quarantine and additionally protects golden
and upstream native FineWeb-test IDs, URL aliases, exact/compact hashes, partial
copies and rare literal passages. Connected exclusions propagate through IDs,
URLs and hashes. This literal screening is approximate, without semantics.
Deduplicate IDs, canonical/compact text hashes and normalized URLs. URL aliases
cover www/HTTP/HTTPS, selected tracking variants, Wikipedia title/mobile forms
and Belem node/print identities. Selected near-duplicates use 5-word-shingle
Jaccard >=0.90 with bounded approximate retrieval (32 selection keys, 64 audit
keys). All selected texts and source values were checked against pinned mapping.

FEATURES
Use visible Markdown text. Educational, commercial, administrative, navigation
and suspicious term lists are included in the exact configuration below.
Original lexical matching requires whole canonical word/phrase boundaries;
distinct matched terms are counted once each.
Length bins from the 140,617 eligible exact-pair population: short <=579,
medium 580-1,299, long >1,299 normalized characters.
Boilerplate estimates repeated normalized Markdown lines of 40-800 characters
within a host: frequency >=max(5, ceil(0.02 * eligible documents on that host)).
unique_body_chars = length - round(boilerplate_fraction * length), floored at 0.
Repeated-line fraction = 1 - distinct nonempty normalized lines / line count.
Link density estimates Markdown link-label characters / visible-text length.

ORIGINAL HIGH RULES
High score adds:
  +4 educational host: giylem.tatar, infourok.ru, educontest.net, nsportal.ru,
     multiurok.ru.
  +2 reference host: tatarica.org.
  +2 Wikipedia article outside the configured non-article namespaces.
  +2 at least two distinct educational terms.
  +2 substantial clean prose (all conditions below).
  +1 exploratory host plus at least two educational terms: visit-tatarstan.com,
     tatarile.tatar, kpfu.ru, or a host ending .narod.ru / .ucoz.ru.
Host allowlists use the extracted hostname, not an automatic wildcard for every
subdomain. Domain-cap grouping is separate (e.g. KPFU subdomains share a cap).
Strong high requires score >=4 AND a source gate AND ALL quality gates:
  Source gate: educational/reference host, Wikipedia article, >=4 distinct
  educational terms, OR exploratory host with >=2 educational terms.
  Unique body >=579 characters; >=2 substantial lines/paragraphs of >=120
  canonical characters OR >=5 sentence-ending punctuation groups.
  Boilerplate <55%, link density <=20%, repeated-line fraction <=25%.
  Not a non-article Wikipedia namespace. No suspect or strong None conflict.
Wikipedia, a university URL, length or keyword mention alone is insufficient.

DEFINITION/INSTRUCTION EXPANSION (CURRENT, NOT THE LATER PROPOSAL)
Preserve every original high positive with high_candidate_tier=original.
For remaining records, recompute lexical signals allowing alphabetic suffixes
after an existing single-word educational term of >=4 characters. Multiword
phrases still require exact word boundaries; this is not semantic matching or a
morphological analyzer. Require >=2 distinct educational terms and >=1 marker:
  нәрсә ул; дип атала; билгеләмә; күнегү; бирем; исәплә; исбатла;
  теорема; формула; определение; упражнение; доказательство.
Use the same score/quality/negative gates, lowering the general source-vocabulary
threshold from four to two. Qualifying added positives have tier=expanded and
rule=definition_instruction_expansion. Existing high positives do not need an
extra marker. Recomputed strong-high/None conflicts remain uncertain even when
the marker gate later fails. Non-high records have no high_candidate_tier.
Suffix matching can admit ambiguous forms; it has not been tightened after the
pilot. Current markers detect wording, not proof of instructional intent.

NONE SCORE
  +3 >=2 distinct commercial terms.
  +3 >=2 administrative terms AND normalized length <=1,800.
  +1 news/event URL path segment; another +1 on belem.ru,
     darelfonyn.kpfu.ru or tatar-inform.tatar.
  +2 administrative/navigation URL path segment.
  +3 boilerplate >=55% OR repeated-line fraction >25% (once for either).
  +3 unique body <=400 AND (link density >20%, >=3 navigation terms,
     OR fraction of lines shorter than 40 characters >60%).
Strong None means score >=3. Domain or news path alone need not meet that score.
News/admin path segments and all vocabularies appear in the configuration below.

UNCERTAINTY AND DECISION ORDER
Suspect = non-Wikipedia tt.* hostname OR any suspicious term OR existing
language metadata outside null/tat/tt/tat_Cyrl. No new language model runs.
First route suspect records and simultaneous strong-high/strong-None conflicts
to uncertain. Otherwise strong high -> high_candidates, strong None ->
none_candidates; remaining records -> uncertain. tt.* does NOT mean None.

10K ALLOCATION AND CAPS
Seed 42; 4,000 high, 4,000 none, 1,000 uncertain, 1,000 random controls.
High contains 962 original and 3,038 expanded candidates. No pool fallback was
used or permitted in the exact-only policy. The control is drawn first by
stable random priorities without educational-score constraints. Targeted pools
balance rule, source collection and length strata with seeded priorities.
All pools share a 1,000-document (10%) domain-group cap; Wikipedia hosts share
one group and KPFU hosts another. Wikipedia <=1,000 overall and <=15% short.
Golden checks, caps and selected-sample near-duplicate screening also apply to
controls; these controls are not an unconstrained simple random corpus sample.

500-DOCUMENT PILOT
Five rounds, seeds 42-46, without replacement across rounds. Each round selects
20 original high, 20 expanded high, 40 none, 10 uncertain and 10 random controls
uniformly within those strata. No extra pilot domain or length quotas are used.
Totals: 100 original high, 100 expanded high, 200 none, 50 uncertain, 50 controls.
Qwen model: Qwen/Qwen3.8-27B; temperature 0; max response tokens 4,096.
The original six labels and both existing class merges are retained.
Strict heuristic agreement: high -> Good/Excellent; none -> None.
Broader agreement: high -> Basic/Good/Excellent; none -> None/Minimal.
Uncertain/control records have no expected educational class. These are Qwen
agreement measures, not human-verified accuracy. Combined high-pool estimates
weight original and expanded by 962/4,000 and 3,038/4,000, not equal pilot sizes.

EXACT MERGED CONFIGURATION (including lexical lists and technical parameters)
'''
    textfile=ROOT/'current_heuristics.txt';textfile.write_text(description+json.dumps(policy,ensure_ascii=False,indent=2)+'\n')
    validation=dict(csv=str(target.relative_to(ROOT)),heuristics=str(textfile.relative_to(ROOT)),
        rows=len(result),subsets=dict(Counter(r['subset'] for r in result)),
        qwen_labelled=len(result),golden_human_disagreements=sum(r.get('human_label') is None for r in result[:1557]),
        unique_pilot_full_texts=500,golden_pilot_full_text_overlap=0,csv_round_trip_preserves_all_full_texts=True,
        csv_sha256=sha(target),heuristics_sha256=sha(textfile),new_llm_calls=0)
    save(BASE/'reports/root_export_validation.json',validation);print(json.dumps(validation,indent=2))


if __name__=='__main__':main()
