# Non-LLM sampling-classifier evaluation

TF-IDF character word-boundary 3–5-grams + document-local heuristic features + logistic regression. Human and Qwen label sources are kept separate throughout evaluation. The three target classes and Problematic Content form a four-class model.

Reserved holdout: **311 golden documents**, plus 0 connected pilot documents. No predictions or performance estimates were generated on these records. Newly reserved for this experiment only; the golden set previously informed prompt/heuristic/model development. Not a historically untouched benchmark.

Hyperparameters, primary setup (combined / text_heuristics), and a conservative scoring gate were fixed before CV results. No tuning or model selection uses the holdout. A fold-local TF-IDF vocabulary, IDF, scaling, categorical encoding and regression are fitted only on training data. Near-duplicate grouping uses text without labels; its discovery vocabulary is discarded. Group inverse-size training weights reduce repeated-copy influence; combined fits give pilot labels weight 0.5 relative to human labels.

## Main comparison

| CV | Training | Evaluation labels | n | Macro F1 | GE P@25 | GE P@50 | GE P@100 |
|---|---|---|---:|---:|---:|---:|---:|
| duplicate_grouped | golden_only | golden | 1243 | 0.559 | 40.0% | 30.0% | 22.0% |
| duplicate_grouped | golden_only | pilot | 500 | 0.457 | 64.0% | 48.0% | 40.0% |
| duplicate_grouped | pilot_only | golden | 1243 | 0.374 | 28.0% | 22.0% | 19.0% |
| duplicate_grouped | pilot_only | pilot | 500 | 0.603 | 60.0% | 54.0% | 44.0% |
| duplicate_grouped | combined | golden | 1243 | 0.551 | 32.0% | 34.0% | 23.0% |
| duplicate_grouped | combined | pilot | 500 | 0.585 | 68.0% | 58.0% | 45.0% |
| source_disjoint | golden_only | golden | 1243 | 0.448 | 44.0% | 30.0% | 23.0% |
| source_disjoint | golden_only | pilot | 500 | 0.432 | 68.0% | 54.0% | 39.0% |
| source_disjoint | pilot_only | golden | 1243 | 0.305 | 24.0% | 20.0% | 14.0% |
| source_disjoint | pilot_only | pilot | 500 | 0.561 | 60.0% | 58.0% | 39.0% |
| source_disjoint | combined | golden | 1243 | 0.441 | 40.0% | 34.0% | 23.0% |
| source_disjoint | combined | pilot | 500 | 0.512 | 76.0% | 60.0% | 40.0% |

GE means Good–Excellent. Macro F1 always averages all four classes, including Problematic Content; source-specific supports and precision/recall follow. All training setups use the same held-out development folds, including a source-disjoint stress test grouping whole connected domain families. Golden-only models are also evaluated on pilot folds; pilot-only models are also evaluated on golden folds. Golden Qwen labels never replace human training targets.

## Per-class precision and recall

| CV | Training | Evaluation | Class | Support | Precision | Recall | F1 |
|---|---|---|---|---:|---:|---:|---:|
| duplicate_grouped | golden_only | golden | None | 455.0 | 0.655 | 0.859 | 0.743 |
| duplicate_grouped | golden_only | golden | Minimal–Basic | 692.0 | 0.857 | 0.650 | 0.740 |
| duplicate_grouped | golden_only | golden | Good–Excellent | 64.0 | 0.250 | 0.359 | 0.295 |
| duplicate_grouped | golden_only | golden | Problematic Content | 32.0 | 0.483 | 0.438 | 0.459 |
| duplicate_grouped | golden_only | pilot | None | 164.0 | 0.506 | 0.976 | 0.667 |
| duplicate_grouped | golden_only | pilot | Minimal–Basic | 266.0 | 0.793 | 0.259 | 0.391 |
| duplicate_grouped | golden_only | pilot | Good–Excellent | 54.0 | 0.405 | 0.630 | 0.493 |
| duplicate_grouped | golden_only | pilot | Problematic Content | 16.0 | 0.308 | 0.250 | 0.276 |
| duplicate_grouped | pilot_only | golden | None | 455.0 | 0.747 | 0.312 | 0.440 |
| duplicate_grouped | pilot_only | golden | Minimal–Basic | 692.0 | 0.631 | 0.714 | 0.670 |
| duplicate_grouped | pilot_only | golden | Good–Excellent | 64.0 | 0.188 | 0.422 | 0.260 |
| duplicate_grouped | pilot_only | golden | Problematic Content | 32.0 | 0.079 | 0.312 | 0.127 |
| duplicate_grouped | pilot_only | pilot | None | 164.0 | 0.716 | 0.799 | 0.755 |
| duplicate_grouped | pilot_only | pilot | Minimal–Basic | 266.0 | 0.769 | 0.650 | 0.705 |
| duplicate_grouped | pilot_only | pilot | Good–Excellent | 54.0 | 0.481 | 0.685 | 0.565 |
| duplicate_grouped | pilot_only | pilot | Problematic Content | 16.0 | 0.400 | 0.375 | 0.387 |
| duplicate_grouped | combined | golden | None | 455.0 | 0.673 | 0.804 | 0.733 |
| duplicate_grouped | combined | golden | Minimal–Basic | 692.0 | 0.828 | 0.668 | 0.739 |
| duplicate_grouped | combined | golden | Good–Excellent | 64.0 | 0.216 | 0.391 | 0.278 |
| duplicate_grouped | combined | golden | Problematic Content | 32.0 | 0.520 | 0.406 | 0.456 |
| duplicate_grouped | combined | pilot | None | 164.0 | 0.592 | 0.945 | 0.728 |
| duplicate_grouped | combined | pilot | Minimal–Basic | 266.0 | 0.859 | 0.414 | 0.558 |
| duplicate_grouped | combined | pilot | Good–Excellent | 54.0 | 0.443 | 0.796 | 0.570 |
| duplicate_grouped | combined | pilot | Problematic Content | 16.0 | 0.538 | 0.438 | 0.483 |
| source_disjoint | golden_only | golden | None | 455.0 | 0.533 | 0.807 | 0.642 |
| source_disjoint | golden_only | golden | Minimal–Basic | 692.0 | 0.779 | 0.423 | 0.549 |
| source_disjoint | golden_only | golden | Good–Excellent | 64.0 | 0.206 | 0.406 | 0.274 |
| source_disjoint | golden_only | golden | Problematic Content | 32.0 | 0.264 | 0.438 | 0.329 |
| source_disjoint | golden_only | pilot | None | 164.0 | 0.469 | 0.970 | 0.632 |
| source_disjoint | golden_only | pilot | Minimal–Basic | 266.0 | 0.692 | 0.135 | 0.226 |
| source_disjoint | golden_only | pilot | Good–Excellent | 54.0 | 0.388 | 0.704 | 0.500 |
| source_disjoint | golden_only | pilot | Problematic Content | 16.0 | 0.455 | 0.312 | 0.370 |
| source_disjoint | pilot_only | golden | None | 455.0 | 0.593 | 0.301 | 0.399 |
| source_disjoint | pilot_only | golden | Minimal–Basic | 692.0 | 0.537 | 0.500 | 0.518 |
| source_disjoint | pilot_only | golden | Good–Excellent | 64.0 | 0.129 | 0.484 | 0.203 |
| source_disjoint | pilot_only | golden | Problematic Content | 32.0 | 0.063 | 0.250 | 0.101 |
| source_disjoint | pilot_only | pilot | None | 164.0 | 0.677 | 0.780 | 0.725 |
| source_disjoint | pilot_only | pilot | Minimal–Basic | 266.0 | 0.731 | 0.571 | 0.641 |
| source_disjoint | pilot_only | pilot | Good–Excellent | 54.0 | 0.419 | 0.667 | 0.514 |
| source_disjoint | pilot_only | pilot | Problematic Content | 16.0 | 0.353 | 0.375 | 0.364 |
| source_disjoint | combined | golden | None | 455.0 | 0.541 | 0.776 | 0.637 |
| source_disjoint | combined | golden | Minimal–Basic | 692.0 | 0.726 | 0.379 | 0.498 |
| source_disjoint | combined | golden | Good–Excellent | 64.0 | 0.187 | 0.500 | 0.272 |
| source_disjoint | combined | golden | Problematic Content | 32.0 | 0.276 | 0.500 | 0.356 |
| source_disjoint | combined | pilot | None | 164.0 | 0.531 | 0.896 | 0.667 |
| source_disjoint | combined | pilot | Minimal–Basic | 266.0 | 0.764 | 0.316 | 0.447 |
| source_disjoint | combined | pilot | Good–Excellent | 54.0 | 0.400 | 0.741 | 0.519 |
| source_disjoint | combined | pilot | Problematic Content | 16.0 | 0.462 | 0.375 | 0.414 |

## Source-bias ablations

text_only: URL strings stripped from the text. text_content: adds document-local structural/lexical features. text_heuristics: additionally uses URL/source-rule flags, but no hostname identity. domain_only: one-hot domain group alone. text_with_domain: adds explicit hostname identity. Source labels, sampling pool, tier, reasons, IDs, and annotator labels are never predictors. Structural features are computed consistently on FineWeb plain text for both sources; corpus-level boilerplate is excluded to avoid transductive frequency leakage.

| CV | Training | Features | Golden macro F1 | Pilot macro F1 | Pilot GE P@50 |
|---|---|---|---:|---:|---:|
| duplicate_grouped | golden_only | text_only | 0.502 | 0.553 | 62.0% |
| duplicate_grouped | golden_only | text_content | 0.496 | 0.461 | 52.0% |
| duplicate_grouped | golden_only | text_heuristics | 0.559 | 0.457 | 48.0% |
| duplicate_grouped | golden_only | domain_only | 0.411 | 0.261 | 10.0% |
| duplicate_grouped | golden_only | text_with_domain | 0.557 | 0.448 | 46.0% |
| duplicate_grouped | pilot_only | text_only | 0.399 | 0.582 | 66.0% |
| duplicate_grouped | pilot_only | text_content | 0.312 | 0.604 | 52.0% |
| duplicate_grouped | pilot_only | text_heuristics | 0.374 | 0.603 | 54.0% |
| duplicate_grouped | pilot_only | domain_only | 0.320 | 0.379 | 38.0% |
| duplicate_grouped | pilot_only | text_with_domain | 0.378 | 0.610 | 56.0% |
| duplicate_grouped | combined | text_only | 0.550 | 0.654 | 66.0% |
| duplicate_grouped | combined | text_content | 0.533 | 0.597 | 54.0% |
| duplicate_grouped | combined | text_heuristics | 0.551 | 0.585 | 58.0% |
| duplicate_grouped | combined | domain_only | 0.412 | 0.331 | 24.0% |
| duplicate_grouped | combined | text_with_domain | 0.549 | 0.593 | 54.0% |
| source_disjoint | golden_only | text_only | 0.486 | 0.502 | 68.0% |
| source_disjoint | golden_only | text_content | 0.462 | 0.425 | 50.0% |
| source_disjoint | golden_only | text_heuristics | 0.448 | 0.432 | 54.0% |
| source_disjoint | golden_only | domain_only | 0.305 | 0.127 | 6.0% |
| source_disjoint | golden_only | text_with_domain | 0.440 | 0.402 | 52.0% |
| source_disjoint | pilot_only | text_only | 0.382 | 0.652 | 62.0% |
| source_disjoint | pilot_only | text_content | 0.313 | 0.608 | 52.0% |
| source_disjoint | pilot_only | text_heuristics | 0.305 | 0.561 | 58.0% |
| source_disjoint | pilot_only | domain_only | 0.304 | 0.127 | 6.0% |
| source_disjoint | pilot_only | text_with_domain | 0.298 | 0.587 | 54.0% |
| source_disjoint | combined | text_only | 0.512 | 0.630 | 66.0% |
| source_disjoint | combined | text_content | 0.469 | 0.558 | 56.0% |
| source_disjoint | combined | text_heuristics | 0.441 | 0.512 | 60.0% |
| source_disjoint | combined | domain_only | 0.304 | 0.127 | 6.0% |
| source_disjoint | combined | text_with_domain | 0.417 | 0.500 | 58.0% |

## Enrichment against existing heuristics

For pilot labels only, baseline ranks saved actual original-high eligibility first, expanded-high second, other records last; seed-based ties are label-independent. No analogous saved heuristic assignment exists for golden rows, so no fabricated golden heuristic baseline is reported. Precision@K is a ranking diagnostic on these evaluation sets, not a predicted 140k yield.

| CV | Training | Model GE P@50 | Old heuristic GE P@50 | Ratio | Paired delta 95% bootstrap |
|---|---|---:|---:|---:|---|
| duplicate_grouped | golden_only | 48.0% | 38.0% | 1.26 | +10.0% (-8.0%, +26.0%) |
| duplicate_grouped | pilot_only | 54.0% | 38.0% | 1.42 | +16.0% (+1.9%, +30.0%) |
| duplicate_grouped | combined | 58.0% | 38.0% | 1.53 | +20.0% (+6.0%, +34.0%) |
| source_disjoint | golden_only | 54.0% | 38.0% | 1.42 | +16.0% (-2.0%, +30.0%) |
| source_disjoint | pilot_only | 58.0% | 38.0% | 1.53 | +20.0% (+2.0%, +36.0%) |
| source_disjoint | combined | 60.0% | 38.0% | 1.58 | +22.0% (+6.0%, +36.0%) |

The bootstrap resamples duplicate groups conditional on fixed OOF predictions; it does not refit models or adjust for comparing many variants. The pilot oversampled original-high records, and Qwen labels inherit model error. metrics.json additionally reweights strata to the OLD 10k composition (962/3038/4000/1000/1000); this does not correct selection into the 140k population. Class-balanced model probabilities are not calibrated prevalences.

## Candidate-scoring decision

Predeclared evidence gate passed: **False**. Checks: `{"duplicate_grouped": {"pilot_p50_gain": 0.19999999999999996, "bootstrap_lower": 0.05999999999999994, "golden_macro_f1": 0.5514627153469259}, "source_disjoint": {"pilot_p50_gain": 0.21999999999999997, "bootstrap_lower": 0.05999999999999994, "golden_macro_f1": 0.4406764818925251}}`.

Gate requires combined/text_heuristics to improve pilot P@50 by >=10 percentage points, with positive conditional-bootstrap lower bound, in BOTH duplicate-grouped and domain-disjoint CV; golden macro F1 must be >=0.50 in both. This is an operational conservative screen, not a proof or a test on the reserved holdout.

No existing 10k data, labels, splits, heuristics, or HF repositories were modified. No LLM inference or new human annotation was requested. All original 1,557 golden records remain excluded from candidate sampling, including the new holdout. The 500 pilot records must remain fixed when selecting only 9,500 additional records.

## Limitations and expected yields

A balanced 10k means balancing the three educational classes among non-problematic documents, while reporting Problematic separately. Existing pilot Qwen counts are None=164, Minimal–Basic=266, Good–Excellent=54, Problematic=16. If no additional Problematic documents were selected, the other 9,500 would ideally contribute approximately None=3,164, Minimal–Basic=3,062, Good–Excellent=3,274 (final non-problematic totals 3,328 each). These are desired ACTUAL-label counts, not numbers of predicted-class candidates. If an additional m Problematic records enter, each target decreases by about m/3.

Evidence from the old pilot gives original-high GE=38%, expanded-high GE=7%, None-pool None=59.5%, and None/Minimal=92.5%. Their candidate mix is not the full 140k mix, and the 962/3038 figures describe selected 10k tiers, not all available original/expanded candidates. Do not extrapolate these rates as exact counts over 140k. A 9,500 allocation requires a feasible candidate inventory under existing caps, model ranking evidence, uncertainty-aware yield estimates and distribution-shift analysis; summing uncalibrated probabilities is insufficient.

Near-duplicate detection uses literal shingle overlap with a character-cosine retrieval screen and can miss changed copies. Common URL/cross-domain components are grouped conservatively. Within-domain styles may remain predictive in text; a source-disjoint test is stronger evidence of content generalization but is not perfect separation of content and source. The golden set is concentrated in particular source types and was used historically, while pilot labels are noisy and selection-biased. No CV result removes these limitations.
