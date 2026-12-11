# Source bias, expected yields, and sampling recommendation

All diagnostics below use development data only. Human-source and Qwen-source scores are not pooled as if they were equally reliable gold labels. No reserved holdout record receives a prediction.

| Setup | Human macro F1: grouped → unseen domains | Qwen macro F1: grouped → unseen domains | Qwen GE P@50: grouped → unseen domains |
|---|---|---|---|
| golden_only | 0.559 → 0.448 | 0.457 → 0.432 | 48.0% → 54.0% |
| pilot_only | 0.374 → 0.305 | 0.603 → 0.561 | 54.0% → 58.0% |
| combined | 0.551 → 0.441 | 0.585 → 0.512 | 58.0% → 60.0% |

## Domain concentration

Existing Qwen versus human labels on the 1243 non-holdout golden records agree 64.8% of the time (macro F1 0.521). This is a label-source diagnostic, not a model-performance ceiling; no new Qwen calls or holdout inspection were used.
- golden: 159 source groups; largest groups: wikipedia.org (366), belem.ru (272), kpfu.ru (59), giylem.tatar (56), tatarica.org (35), azatliq.org (34), shahrikazan.ru (19), tatar-inform.tatar (16).
- pilot: 146 source groups; largest groups: azatliq.org (69), aznakaevo-rt.ru (38), tatar-inform.tatar (31), kiziltan.ru (20), intertat.tatar (20), tatar-congress.org (18), kpfu.ru (17), nashcheremshan.ru (17).

## What the ablations show

- duplicate_grouped: combined text-only has human macro F1 0.550, pilot macro F1 0.654, and GE P@50 66.0%; domain-only GE P@50 is 24.0%. Text-only P@50 gain over the old ranking is +28.0%, conditional-bootstrap interval +10.0% to +42.0%.
- source_disjoint: combined text-only has human macro F1 0.512, pilot macro F1 0.630, and GE P@50 66.0%; domain-only GE P@50 is 6.0%. Text-only P@50 gain over the old ranking is +28.0%, conditional-bootstrap interval +12.0% to +42.0%.

Text contains predictive information beyond explicit domain identity: text-only substantially outperforms domain-only, including on unseen sites. Adding document-local/URL heuristic features or hostname identity does not improve the strongest text-only result here. This suggests those additions introduce source/structure associations rather than useful complementary educational signals in this small training set. It does not prove the text model understands educational content: publisher styles, named entities and boilerplate can remain in text.

Text-only was a prelisted ablation, not the predeclared primary model. Its promising result is exploratory after comparing variants; it does not make the hybrid primary gate pass, and the bootstrap does not correct for selection among variants. Recommend a content-only ranker as the next candidate model, rather than adding more domain rules, while treating full-corpus class-yield estimates as unvalidated.

| Text-only CV | Label source | Class | Support | Precision | Recall | F1 |
|---|---|---|---:|---:|---:|---:|
| duplicate_grouped | golden | None | 455.0 | 0.659 | 0.765 | 0.708 |
| duplicate_grouped | golden | Minimal–Basic | 692.0 | 0.791 | 0.689 | 0.737 |
| duplicate_grouped | golden | Good–Excellent | 64.0 | 0.237 | 0.359 | 0.286 |
| duplicate_grouped | golden | Problematic Content | 32.0 | 0.733 | 0.344 | 0.468 |
| duplicate_grouped | pilot | None | 164.0 | 0.588 | 0.939 | 0.723 |
| duplicate_grouped | pilot | Minimal–Basic | 266.0 | 0.842 | 0.462 | 0.597 |
| duplicate_grouped | pilot | Good–Excellent | 54.0 | 0.500 | 0.759 | 0.603 |
| duplicate_grouped | pilot | Problematic Content | 16.0 | 0.900 | 0.562 | 0.692 |
| source_disjoint | golden | None | 455.0 | 0.617 | 0.738 | 0.672 |
| source_disjoint | golden | Minimal–Basic | 692.0 | 0.746 | 0.600 | 0.665 |
| source_disjoint | golden | Good–Excellent | 64.0 | 0.190 | 0.375 | 0.253 |
| source_disjoint | golden | Problematic Content | 32.0 | 0.688 | 0.344 | 0.458 |
| source_disjoint | pilot | None | 164.0 | 0.554 | 0.909 | 0.688 |
| source_disjoint | pilot | Minimal–Basic | 266.0 | 0.790 | 0.410 | 0.540 |
| source_disjoint | pilot | Good–Excellent | 54.0 | 0.494 | 0.759 | 0.599 |
| source_disjoint | pilot | Problematic Content | 16.0 | 0.900 | 0.562 | 0.692 |

## Conditional expected class yields

The following are empirical OOF label compositions of model-predicted buckets on the PILOT, reweighted to the OLD 10k sampling-stratum proportions. They are scenario estimates per 100 selected records, not calibrated estimates for the full 140k. Missing or very small buckets are unstable. Problematic is kept as its own label, never folded into None.

| CV | Predicted bucket | Pilot support | Expected per 100: None | Minimal–Basic | Good–Excellent | Problematic |
|---|---|---:|---:|---:|---:|---:|
| duplicate_grouped | None | 262 | 56.6 | 41.6 | 0.4 | 1.4 |
| duplicate_grouped | Minimal–Basic | 128 | 5.8 | 86.9 | 4.6 | 2.7 |
| duplicate_grouped | Good–Excellent | 97 | 1.3 | 56.8 | 39.2 | 2.7 |
| duplicate_grouped | Problematic Content | 13 | 7.1 | 21.4 | 10.5 | 61.0 |
| source_disjoint | None | 277 | 51.2 | 47.1 | 0.7 | 1.0 |
| source_disjoint | Minimal–Basic | 110 | 12.1 | 76.6 | 7.7 | 3.5 |
| source_disjoint | Good–Excellent | 100 | 1.3 | 59.4 | 32.8 | 6.5 |
| source_disjoint | Problematic Content | 13 | 24.0 | 16.0 | 11.9 | 48.1 |

Under either primary-model conditional-bucket matrix, the illustrative equal-class equations require a negative bucket allocation. Thus, even transporting this old-10k proxy unchanged would not justify balancing by simply choosing counts from the three argmax buckets. This is not a proof of impossibility for richer score-threshold sampling or a different model; those require their own validation and candidate inventory.

The 500 fixed pilot labels contain 164 None, 266 Minimal–Basic, 54 Good–Excellent, and 16 Problematic. With no additional Problematic records, balancing the final 9,984 non-problematic records requires approximately 3,164 additional None, 3,062 Minimal–Basic, and 3,274 Good–Excellent. Each additional Problematic reduces each final educational-class target by roughly one third. This desired label composition does not imply equal predicted-bucket sampling quotas.

A conditional-bucket confusion matrix cannot be transported from the selected 500 to 140k without a shift assumption. IPW here adjusts only the known selection into the old 10k; selection into that 10k had domain caps, heuristics and near-duplicate exclusions. It does not identify 140k class prevalences or precision. Ranking Precision@K likewise does not establish the yield of thousands of lower-ranked candidates.

## Recommendation

Candidate-scoring gate passed: **False**.

Design-based estimates for the EXISTING 10k from the stratified 500 (Qwen error excluded from the intervals):
- None: 33.7% (approximate 95% 30.1%–37.4%), about 3373 of 10,000. Not an estimate for a newly selected 9,500 or for all 140k.
- Minimal–Basic: 55.1% (approximate 95% 50.9%–59.2%), about 5507 of 10,000. Not an estimate for a newly selected 9,500 or for all 140k.
- Good–Excellent: 7.6% (approximate 95% 5.5%–9.6%), about 758 of 10,000. Not an estimate for a newly selected 9,500 or for all 140k.
- Problematic Content: 3.6% (approximate 95% 1.8%–5.4%), about 362 of 10,000. Not an estimate for a newly selected 9,500 or for all 140k.

Do not replace the current sampler or select the remaining 9,500 on these classifier scores. No full-candidate scoring was performed. The experiment does not justify a claim that model-assisted allocation will produce balanced actual classes. Keep the fixed 500 and the published 10k unchanged. Use the source-separated metrics, domain stress test and conditional-yield tables to identify whether content generalization, sparse Good–Excellent supervision, label-source disagreement, or sampling shift is the limiting issue.

The next defensible sampling design would retain the original-high route separately, use any classifier as an experimental ranking signal rather than a trusted class label, retain a broad random audit/control component, and allocate iteratively by estimated label yields rather than equal predicted-class counts. Its exact 9,500 quotas remain unvalidated. No further annotations are requested or run in this task.

Any later 9,500 selection must:

- Begin with the eligible exact-match, paired FineWeb/crawl-res population (historically 140,617 unique rows) and exclude all 500 fixed pilot IDs/URLs/texts; about 140,117 remain before new checks.
- Exclude ALL golden records and the reserved native FineWeb test, not just the newly frozen 311; retain connected-ID/URL/hash quarantine and the denser literal guard.
- Deduplicate exact/compact text, original IDs and normalized URLs; apply selected-sample 5-word Jaccard >=0.9 screening against the fixed 500 as well as new selections.
- Apply final-10k source caps to the fixed 500 plus proposed additions: 1,000 per domain-cap group; all Wikipedia hosts share one group, KPFU subdomains another; Wikipedia <=1,000 and <=15% short.
- Preserve source collection and length diversity and record every score, selection stratum, rule and seed; handle high predicted Problematic separately and report its actual yield.
- Validate feasibility and class-yield uncertainty before committing sampling quotas or publishing a replacement. No such replacement was made here.
