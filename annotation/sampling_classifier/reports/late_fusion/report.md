# Late-fusion TF-IDF + heuristic scoring

Combined human/Qwen training; the original frozen outer folds and 311-record golden holdout are preserved. No holdout predictions, new annotations, candidate scoring or sample modifications.

Score = (1 − alpha) × TF-IDF LR scores + alpha × separate heuristic scores. Alpha is chosen ONLY from three-fold grouped inner-CV predictions inside each outer training fold. Inner folds also exclude domains in the domain-disjoint scheme. Two predeclared objectives are tested separately: equal-source macro F1 and equal-source GE precision in the top decile. Ties choose the smallest heuristic weight, including zero.

Branch 1 uses the existing high/none rule hypotheses as one-hot GE/None scores; uncertain, including tt.* and suspect cases, abstains via uniform scores. Branch 2 learns a separate logistic head on document-local heuristic features, URL-rule flags and raw high/none rule points, without explicit domain identities. No source tags, Qwen reasons, sampling strata or saved pilot eligibility assignments are predictors. Both branches recompute features consistently on FineWeb plain text with corpus boilerplate set to zero; they are local proxies, not exact reproductions of the original corpus-aware Markdown sampler. The model remains four-class, with Problematic separate.

All vocabulary, IDF, scaling and learned heuristic heads are fitted only on the relevant training fold. Original outer TF-IDF predictions are reused; inner TF-IDF models are fitted afresh. Human labels receive weight 1, Qwen labels 0.5, with duplicate inverse-size weighting and class balancing. Class-balanced probabilities and deterministic rule scores are not calibrated population prevalences.

| CV | Variant | Human macro F1 | Qwen macro F1 | Qwen GE P@25 | P@50 | P@100 | P@50 gain vs TF-IDF (95% conditional bootstrap) |
|---|---|---:|---:|---:|---:|---:|---|
| duplicate_grouped | tfidf_only | 0.550 | 0.654 | 76.0% | 66.0% | 46.0% | +0.0% (+0.0%, +0.0%) |
| duplicate_grouped | learned_heuristics_only | 0.437 | 0.466 | 56.0% | 54.0% | 40.0% | -12.0% (-24.0%, +0.0%) |
| duplicate_grouped | rule_scores__source_macro_f1 | 0.548 | 0.652 | 72.0% | 68.0% | 46.0% | +2.0% (+0.0%, +4.0%) |
| duplicate_grouped | rule_scores__source_ge_top_decile | 0.524 | 0.561 | 76.0% | 62.0% | 44.0% | -4.0% (-14.0%, +4.0%) |
| duplicate_grouped | learned_heuristics__source_macro_f1 | 0.553 | 0.656 | 76.0% | 62.0% | 46.0% | -4.0% (-10.0%, +2.0%) |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | 0.565 | 0.663 | 76.0% | 64.0% | 46.0% | -2.0% (-6.0%, +0.0%) |
| source_disjoint | tfidf_only | 0.512 | 0.630 | 72.0% | 66.0% | 46.0% | +0.0% (+0.0%, +0.0%) |
| source_disjoint | learned_heuristics_only | 0.289 | 0.403 | 64.0% | 56.0% | 39.0% | -10.0% (-22.0%, +2.0%) |
| source_disjoint | rule_scores__source_macro_f1 | 0.512 | 0.617 | 72.0% | 66.0% | 46.0% | +0.0% (-2.0%, +6.0%) |
| source_disjoint | rule_scores__source_ge_top_decile | 0.510 | 0.603 | 76.0% | 68.0% | 48.0% | +2.0% (-4.0%, +10.0%) |
| source_disjoint | learned_heuristics__source_macro_f1 | 0.517 | 0.615 | 76.0% | 66.0% | 46.0% | +0.0% (-4.0%, +6.0%) |
| source_disjoint | learned_heuristics__source_ge_top_decile | 0.505 | 0.631 | 72.0% | 64.0% | 46.0% | -2.0% (-4.1%, +2.0%) |

## Weights selected without outer-test labels

| CV | Branch | Objective | Alpha by outer fold |
|---|---|---|---|
| duplicate_grouped | rule_scores | source_macro_f1 | [0.0, 0.0, 0.0, 0.0, 0.05] |
| duplicate_grouped | rule_scores | source_ge_top_decile | [0.1, 0.1, 0.35, 0.0, 0.1] |
| duplicate_grouped | learned_heuristics | source_macro_f1 | [0.0, 0.2, 0.2, 0.1, 0.1] |
| duplicate_grouped | learned_heuristics | source_ge_top_decile | [0.0, 0.05, 0.1, 0.1, 0.0] |
| source_disjoint | rule_scores | source_macro_f1 | [0.0, 0.0, 0.05, 0.0, 0.0] |
| source_disjoint | rule_scores | source_ge_top_decile | [0.1, 0.2, 0.1, 0.0, 0.1] |
| source_disjoint | learned_heuristics | source_macro_f1 | [0.05, 0.05, 0.1, 0.05, 0.1] |
| source_disjoint | learned_heuristics | source_ge_top_decile | [0.2, 0.0, 0.0, 0.0, 0.2] |

## Foldwise top-decile ranking

Each outer model can select a different alpha, so pooled OOF scores need not share a calibration. This complementary diagnostic selects the top decile separately within each held-out fold/source and pools the resulting counts. It avoids comparing score magnitudes across outer models.

| CV | Variant | Human GE / selected | Qwen GE / selected |
|---|---|---:|---:|
| duplicate_grouped | tfidf_only | 28/126 = 22.2% | 33/52 = 63.5% |
| duplicate_grouped | learned_heuristics_only | 25/126 = 19.8% | 29/52 = 55.8% |
| duplicate_grouped | rule_scores__source_macro_f1 | 28/126 = 22.2% | 33/52 = 63.5% |
| duplicate_grouped | rule_scores__source_ge_top_decile | 28/126 = 22.2% | 34/52 = 65.4% |
| duplicate_grouped | learned_heuristics__source_macro_f1 | 28/126 = 22.2% | 34/52 = 65.4% |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | 28/126 = 22.2% | 33/52 = 63.5% |
| source_disjoint | tfidf_only | 22/127 = 17.3% | 30/53 = 56.6% |
| source_disjoint | learned_heuristics_only | 21/127 = 16.5% | 25/53 = 47.2% |
| source_disjoint | rule_scores__source_macro_f1 | 22/127 = 17.3% | 31/53 = 58.5% |
| source_disjoint | rule_scores__source_ge_top_decile | 22/127 = 17.3% | 30/53 = 56.6% |
| source_disjoint | learned_heuristics__source_macro_f1 | 22/127 = 17.3% | 31/53 = 58.5% |
| source_disjoint | learned_heuristics__source_ge_top_decile | 22/127 = 17.3% | 30/53 = 56.6% |

## Per-class precision and recall

| CV | Variant | Source | Class | Support | Precision | Recall | F1 |
|---|---|---|---|---:|---:|---:|---:|
| duplicate_grouped | tfidf_only | golden | None | 455 | 0.659 | 0.765 | 0.708 |
| duplicate_grouped | tfidf_only | golden | Minimal–Basic | 692 | 0.791 | 0.689 | 0.737 |
| duplicate_grouped | tfidf_only | golden | Good–Excellent | 64 | 0.237 | 0.359 | 0.286 |
| duplicate_grouped | tfidf_only | golden | Problematic Content | 32 | 0.733 | 0.344 | 0.468 |
| duplicate_grouped | tfidf_only | pilot | None | 164 | 0.588 | 0.939 | 0.723 |
| duplicate_grouped | tfidf_only | pilot | Minimal–Basic | 266 | 0.842 | 0.462 | 0.597 |
| duplicate_grouped | tfidf_only | pilot | Good–Excellent | 54 | 0.500 | 0.759 | 0.603 |
| duplicate_grouped | tfidf_only | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| duplicate_grouped | learned_heuristics_only | golden | None | 455 | 0.634 | 0.714 | 0.671 |
| duplicate_grouped | learned_heuristics_only | golden | Minimal–Basic | 692 | 0.887 | 0.487 | 0.629 |
| duplicate_grouped | learned_heuristics_only | golden | Good–Excellent | 64 | 0.146 | 0.500 | 0.226 |
| duplicate_grouped | learned_heuristics_only | golden | Problematic Content | 32 | 0.137 | 0.562 | 0.221 |
| duplicate_grouped | learned_heuristics_only | pilot | None | 164 | 0.602 | 0.884 | 0.716 |
| duplicate_grouped | learned_heuristics_only | pilot | Minimal–Basic | 266 | 0.795 | 0.263 | 0.395 |
| duplicate_grouped | learned_heuristics_only | pilot | Good–Excellent | 54 | 0.349 | 0.815 | 0.489 |
| duplicate_grouped | learned_heuristics_only | pilot | Problematic Content | 16 | 0.178 | 0.500 | 0.262 |
| duplicate_grouped | rule_scores__source_macro_f1 | golden | None | 455 | 0.658 | 0.765 | 0.707 |
| duplicate_grouped | rule_scores__source_macro_f1 | golden | Minimal–Basic | 692 | 0.790 | 0.685 | 0.734 |
| duplicate_grouped | rule_scores__source_macro_f1 | golden | Good–Excellent | 64 | 0.232 | 0.359 | 0.282 |
| duplicate_grouped | rule_scores__source_macro_f1 | golden | Problematic Content | 32 | 0.733 | 0.344 | 0.468 |
| duplicate_grouped | rule_scores__source_macro_f1 | pilot | None | 164 | 0.588 | 0.939 | 0.723 |
| duplicate_grouped | rule_scores__source_macro_f1 | pilot | Minimal–Basic | 266 | 0.841 | 0.459 | 0.594 |
| duplicate_grouped | rule_scores__source_macro_f1 | pilot | Good–Excellent | 54 | 0.494 | 0.759 | 0.599 |
| duplicate_grouped | rule_scores__source_macro_f1 | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| duplicate_grouped | rule_scores__source_ge_top_decile | golden | None | 455 | 0.659 | 0.760 | 0.706 |
| duplicate_grouped | rule_scores__source_ge_top_decile | golden | Minimal–Basic | 692 | 0.783 | 0.636 | 0.702 |
| duplicate_grouped | rule_scores__source_ge_top_decile | golden | Good–Excellent | 64 | 0.183 | 0.406 | 0.252 |
| duplicate_grouped | rule_scores__source_ge_top_decile | golden | Problematic Content | 32 | 0.714 | 0.312 | 0.435 |
| duplicate_grouped | rule_scores__source_ge_top_decile | pilot | None | 164 | 0.573 | 0.957 | 0.717 |
| duplicate_grouped | rule_scores__source_ge_top_decile | pilot | Minimal–Basic | 266 | 0.862 | 0.305 | 0.450 |
| duplicate_grouped | rule_scores__source_ge_top_decile | pilot | Good–Excellent | 54 | 0.355 | 0.815 | 0.494 |
| duplicate_grouped | rule_scores__source_ge_top_decile | pilot | Problematic Content | 16 | 0.875 | 0.438 | 0.583 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | golden | None | 455 | 0.660 | 0.774 | 0.713 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | golden | Minimal–Basic | 692 | 0.803 | 0.673 | 0.733 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | golden | Good–Excellent | 64 | 0.220 | 0.375 | 0.277 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | golden | Problematic Content | 32 | 0.619 | 0.406 | 0.491 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | pilot | None | 164 | 0.589 | 0.951 | 0.727 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | pilot | Minimal–Basic | 266 | 0.853 | 0.436 | 0.577 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | pilot | Good–Excellent | 54 | 0.466 | 0.759 | 0.577 |
| duplicate_grouped | learned_heuristics__source_macro_f1 | pilot | Problematic Content | 16 | 0.909 | 0.625 | 0.741 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | golden | None | 455 | 0.661 | 0.771 | 0.712 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | golden | Minimal–Basic | 692 | 0.797 | 0.685 | 0.737 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | golden | Good–Excellent | 64 | 0.230 | 0.359 | 0.280 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | golden | Problematic Content | 32 | 0.765 | 0.406 | 0.531 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | pilot | None | 164 | 0.584 | 0.951 | 0.724 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | pilot | Minimal–Basic | 266 | 0.856 | 0.447 | 0.588 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | pilot | Good–Excellent | 54 | 0.494 | 0.759 | 0.599 |
| duplicate_grouped | learned_heuristics__source_ge_top_decile | pilot | Problematic Content | 16 | 0.909 | 0.625 | 0.741 |
| source_disjoint | tfidf_only | golden | None | 455 | 0.617 | 0.738 | 0.672 |
| source_disjoint | tfidf_only | golden | Minimal–Basic | 692 | 0.746 | 0.600 | 0.665 |
| source_disjoint | tfidf_only | golden | Good–Excellent | 64 | 0.190 | 0.375 | 0.253 |
| source_disjoint | tfidf_only | golden | Problematic Content | 32 | 0.688 | 0.344 | 0.458 |
| source_disjoint | tfidf_only | pilot | None | 164 | 0.554 | 0.909 | 0.688 |
| source_disjoint | tfidf_only | pilot | Minimal–Basic | 266 | 0.790 | 0.410 | 0.540 |
| source_disjoint | tfidf_only | pilot | Good–Excellent | 54 | 0.494 | 0.759 | 0.599 |
| source_disjoint | tfidf_only | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| source_disjoint | learned_heuristics_only | golden | None | 455 | 0.591 | 0.571 | 0.581 |
| source_disjoint | learned_heuristics_only | golden | Minimal–Basic | 692 | 0.798 | 0.149 | 0.251 |
| source_disjoint | learned_heuristics_only | golden | Good–Excellent | 64 | 0.105 | 0.719 | 0.183 |
| source_disjoint | learned_heuristics_only | golden | Problematic Content | 32 | 0.081 | 0.594 | 0.142 |
| source_disjoint | learned_heuristics_only | pilot | None | 164 | 0.577 | 0.841 | 0.685 |
| source_disjoint | learned_heuristics_only | pilot | Minimal–Basic | 266 | 0.697 | 0.173 | 0.277 |
| source_disjoint | learned_heuristics_only | pilot | Good–Excellent | 54 | 0.289 | 0.759 | 0.418 |
| source_disjoint | learned_heuristics_only | pilot | Problematic Content | 16 | 0.151 | 0.500 | 0.232 |
| source_disjoint | rule_scores__source_macro_f1 | golden | None | 455 | 0.617 | 0.738 | 0.672 |
| source_disjoint | rule_scores__source_macro_f1 | golden | Minimal–Basic | 692 | 0.746 | 0.600 | 0.665 |
| source_disjoint | rule_scores__source_macro_f1 | golden | Good–Excellent | 64 | 0.190 | 0.375 | 0.253 |
| source_disjoint | rule_scores__source_macro_f1 | golden | Problematic Content | 32 | 0.688 | 0.344 | 0.458 |
| source_disjoint | rule_scores__source_macro_f1 | pilot | None | 164 | 0.551 | 0.915 | 0.688 |
| source_disjoint | rule_scores__source_macro_f1 | pilot | Minimal–Basic | 266 | 0.787 | 0.376 | 0.509 |
| source_disjoint | rule_scores__source_macro_f1 | pilot | Good–Excellent | 54 | 0.462 | 0.778 | 0.579 |
| source_disjoint | rule_scores__source_macro_f1 | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| source_disjoint | rule_scores__source_ge_top_decile | golden | None | 455 | 0.615 | 0.736 | 0.670 |
| source_disjoint | rule_scores__source_ge_top_decile | golden | Minimal–Basic | 692 | 0.744 | 0.564 | 0.641 |
| source_disjoint | rule_scores__source_ge_top_decile | golden | Good–Excellent | 64 | 0.190 | 0.469 | 0.270 |
| source_disjoint | rule_scores__source_ge_top_decile | golden | Problematic Content | 32 | 0.688 | 0.344 | 0.458 |
| source_disjoint | rule_scores__source_ge_top_decile | pilot | None | 164 | 0.549 | 0.927 | 0.689 |
| source_disjoint | rule_scores__source_ge_top_decile | pilot | Minimal–Basic | 266 | 0.819 | 0.323 | 0.464 |
| source_disjoint | rule_scores__source_ge_top_decile | pilot | Good–Excellent | 54 | 0.426 | 0.852 | 0.568 |
| source_disjoint | rule_scores__source_ge_top_decile | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| source_disjoint | learned_heuristics__source_macro_f1 | golden | None | 455 | 0.611 | 0.741 | 0.669 |
| source_disjoint | learned_heuristics__source_macro_f1 | golden | Minimal–Basic | 692 | 0.751 | 0.585 | 0.658 |
| source_disjoint | learned_heuristics__source_macro_f1 | golden | Good–Excellent | 64 | 0.185 | 0.391 | 0.251 |
| source_disjoint | learned_heuristics__source_macro_f1 | golden | Problematic Content | 32 | 0.706 | 0.375 | 0.490 |
| source_disjoint | learned_heuristics__source_macro_f1 | pilot | None | 164 | 0.555 | 0.927 | 0.694 |
| source_disjoint | learned_heuristics__source_macro_f1 | pilot | Minimal–Basic | 266 | 0.803 | 0.368 | 0.505 |
| source_disjoint | learned_heuristics__source_macro_f1 | pilot | Good–Excellent | 54 | 0.447 | 0.778 | 0.568 |
| source_disjoint | learned_heuristics__source_macro_f1 | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| source_disjoint | learned_heuristics__source_ge_top_decile | golden | None | 455 | 0.613 | 0.747 | 0.673 |
| source_disjoint | learned_heuristics__source_ge_top_decile | golden | Minimal–Basic | 692 | 0.760 | 0.568 | 0.650 |
| source_disjoint | learned_heuristics__source_ge_top_decile | golden | Good–Excellent | 64 | 0.175 | 0.422 | 0.248 |
| source_disjoint | learned_heuristics__source_ge_top_decile | golden | Problematic Content | 32 | 0.647 | 0.344 | 0.449 |
| source_disjoint | learned_heuristics__source_ge_top_decile | pilot | None | 164 | 0.550 | 0.909 | 0.685 |
| source_disjoint | learned_heuristics__source_ge_top_decile | pilot | Minimal–Basic | 266 | 0.792 | 0.387 | 0.520 |
| source_disjoint | learned_heuristics__source_ge_top_decile | pilot | Good–Excellent | 54 | 0.466 | 0.759 | 0.577 |
| source_disjoint | learned_heuristics__source_ge_top_decile | pilot | Problematic Content | 16 | 0.909 | 0.625 | 0.741 |

## Limits

Nested selection protects the blend weight against outer-test leakage, but the development dataset has already informed earlier experiments; this is not an independent confirmation set. Conditional duplicate-group bootstrap intervals do not refit models or adjust for choosing among branches/objectives. Text and heuristic scores can remain correlated; URLs and styles can encode source biases. Do not select a global alpha by picking the best outer-CV row. No result validates class yields for 140k candidates or a balanced 9,500 allocation. All existing golden/native-test exclusions, deduplication and final-10k source caps remain mandatory.
