# Random Forest and XGBoost comparison

All three training setups use the same development folds as logistic regression. The 311 reserved golden records remain unused. No LLM calls, full-corpus scoring or changes to the 10k sample.

Random Forest is evaluated directly on sparse character TF-IDF, and on fold-local 96-component truncated SVD. XGBoost is evaluated on the compact text representation with/without document-local and URL-rule features, plus heuristic features alone. No domain identities, source-label tags, annotation reasons, or sampling-stratum assignments are predictors. SVD fitting and normalization are confined to training data. LR on the same SVD text features controls for compression. Original LR sparse/hybrid predictions are reused without refitting.

Fixed configurations, no hyperparameter search and no early stopping against test folds. All learners use the same effective class-balance, duplicate and human/Qwen reliability weights. The SVD rank/variance and library versions are recorded. This is an exploratory extension after earlier CV results, not a fresh independent benchmark; conditional bootstrap intervals do not correct for selecting among models.

## Combined training

| CV | Model | Human macro F1 | Qwen macro F1 | Qwen GE P@25 | P@50 | P@100 | P@50 gain vs sparse LR (95% bootstrap) |
|---|---|---:|---:|---:|---:|---:|---|
| duplicate_grouped | lr_tfidf_baseline | 0.550 | 0.654 | 76.0% | 66.0% | 46.0% | +0.0% (+0.0%, +0.0%) |
| duplicate_grouped | lr_hybrid_baseline | 0.551 | 0.585 | 68.0% | 58.0% | 45.0% | -8.0% (-16.0%, +2.0%) |
| duplicate_grouped | rf_tfidf | 0.460 | 0.570 | 80.0% | 62.0% | 45.0% | -4.0% (-14.0%, +6.0%) |
| duplicate_grouped | rf_svd | 0.522 | 0.579 | 76.0% | 60.0% | 44.0% | -6.0% (-16.0%, +6.0%) |
| duplicate_grouped | rf_svd_heuristics | 0.511 | 0.590 | 64.0% | 60.0% | 46.0% | -6.0% (-16.0%, +6.0%) |
| duplicate_grouped | xgb_svd | 0.506 | 0.646 | 72.0% | 62.0% | 44.0% | -4.0% (-16.0%, +6.0%) |
| duplicate_grouped | xgb_svd_heuristics | 0.528 | 0.647 | 68.0% | 60.0% | 43.0% | -6.0% (-14.0%, +6.0%) |
| duplicate_grouped | xgb_heuristics_only | 0.469 | 0.520 | 48.0% | 52.0% | 41.0% | -14.0% (-24.0%, +0.0%) |
| duplicate_grouped | lr_svd_control | 0.498 | 0.585 | 68.0% | 66.0% | 48.0% | +0.0% (-6.0%, +12.0%) |
| source_disjoint | lr_tfidf_baseline | 0.512 | 0.630 | 72.0% | 66.0% | 46.0% | +0.0% (+0.0%, +0.0%) |
| source_disjoint | lr_hybrid_baseline | 0.441 | 0.512 | 76.0% | 60.0% | 40.0% | -6.0% (-14.0%, +4.0%) |
| source_disjoint | rf_tfidf | 0.401 | 0.586 | 80.0% | 66.0% | 45.0% | +0.0% (-8.0%, +10.0%) |
| source_disjoint | rf_svd | 0.450 | 0.586 | 72.0% | 62.0% | 46.0% | -4.0% (-12.0%, +6.0%) |
| source_disjoint | rf_svd_heuristics | 0.451 | 0.584 | 72.0% | 66.0% | 45.0% | +0.0% (-8.0%, +10.0%) |
| source_disjoint | xgb_svd | 0.448 | 0.607 | 72.0% | 64.0% | 44.0% | -2.0% (-12.0%, +8.0%) |
| source_disjoint | xgb_svd_heuristics | 0.477 | 0.631 | 72.0% | 66.0% | 47.0% | +0.0% (-12.0%, +10.0%) |
| source_disjoint | xgb_heuristics_only | 0.331 | 0.435 | 52.0% | 56.0% | 38.0% | -10.0% (-22.0%, +4.0%) |
| source_disjoint | lr_svd_control | 0.461 | 0.528 | 72.0% | 58.0% | 46.0% | -8.0% (-14.0%, +4.0%) |

## All training setups

| CV | Training | Model | Label source | n | Macro F1 | GE P@50 |
|---|---|---|---|---:|---:|---:|
| duplicate_grouped | golden_only | rf_tfidf | golden | 1243 | 0.432 | 30.0% |
| duplicate_grouped | golden_only | rf_tfidf | pilot | 500 | 0.393 | 66.0% |
| duplicate_grouped | golden_only | rf_svd | golden | 1243 | 0.489 | 28.0% |
| duplicate_grouped | golden_only | rf_svd | pilot | 500 | 0.476 | 60.0% |
| duplicate_grouped | golden_only | rf_svd_heuristics | golden | 1243 | 0.504 | 34.0% |
| duplicate_grouped | golden_only | rf_svd_heuristics | pilot | 500 | 0.470 | 56.0% |
| duplicate_grouped | golden_only | xgb_svd | golden | 1243 | 0.525 | 32.0% |
| duplicate_grouped | golden_only | xgb_svd | pilot | 500 | 0.519 | 54.0% |
| duplicate_grouped | golden_only | xgb_svd_heuristics | golden | 1243 | 0.527 | 34.0% |
| duplicate_grouped | golden_only | xgb_svd_heuristics | pilot | 500 | 0.511 | 58.0% |
| duplicate_grouped | golden_only | xgb_heuristics_only | golden | 1243 | 0.469 | 18.0% |
| duplicate_grouped | golden_only | xgb_heuristics_only | pilot | 500 | 0.418 | 44.0% |
| duplicate_grouped | golden_only | lr_svd_control | golden | 1243 | 0.501 | 26.0% |
| duplicate_grouped | golden_only | lr_svd_control | pilot | 500 | 0.501 | 62.0% |
| duplicate_grouped | golden_only | lr_tfidf_baseline | golden | 1243 | 0.502 | 28.0% |
| duplicate_grouped | golden_only | lr_tfidf_baseline | pilot | 500 | 0.553 | 62.0% |
| duplicate_grouped | golden_only | lr_hybrid_baseline | golden | 1243 | 0.559 | 30.0% |
| duplicate_grouped | golden_only | lr_hybrid_baseline | pilot | 500 | 0.457 | 48.0% |
| duplicate_grouped | pilot_only | rf_tfidf | golden | 1243 | 0.330 | 26.0% |
| duplicate_grouped | pilot_only | rf_tfidf | pilot | 500 | 0.552 | 58.0% |
| duplicate_grouped | pilot_only | rf_svd | golden | 1243 | 0.291 | 32.0% |
| duplicate_grouped | pilot_only | rf_svd | pilot | 500 | 0.441 | 60.0% |
| duplicate_grouped | pilot_only | rf_svd_heuristics | golden | 1243 | 0.393 | 24.0% |
| duplicate_grouped | pilot_only | rf_svd_heuristics | pilot | 500 | 0.599 | 62.0% |
| duplicate_grouped | pilot_only | xgb_svd | golden | 1243 | 0.320 | 24.0% |
| duplicate_grouped | pilot_only | xgb_svd | pilot | 500 | 0.408 | 64.0% |
| duplicate_grouped | pilot_only | xgb_svd_heuristics | golden | 1243 | 0.385 | 24.0% |
| duplicate_grouped | pilot_only | xgb_svd_heuristics | pilot | 500 | 0.565 | 64.0% |
| duplicate_grouped | pilot_only | xgb_heuristics_only | golden | 1243 | 0.342 | 18.0% |
| duplicate_grouped | pilot_only | xgb_heuristics_only | pilot | 500 | 0.588 | 46.0% |
| duplicate_grouped | pilot_only | lr_svd_control | golden | 1243 | 0.294 | 28.0% |
| duplicate_grouped | pilot_only | lr_svd_control | pilot | 500 | 0.506 | 64.0% |
| duplicate_grouped | pilot_only | lr_tfidf_baseline | golden | 1243 | 0.399 | 24.0% |
| duplicate_grouped | pilot_only | lr_tfidf_baseline | pilot | 500 | 0.582 | 66.0% |
| duplicate_grouped | pilot_only | lr_hybrid_baseline | golden | 1243 | 0.374 | 22.0% |
| duplicate_grouped | pilot_only | lr_hybrid_baseline | pilot | 500 | 0.603 | 54.0% |
| duplicate_grouped | combined | rf_tfidf | golden | 1243 | 0.460 | 26.0% |
| duplicate_grouped | combined | rf_tfidf | pilot | 500 | 0.570 | 62.0% |
| duplicate_grouped | combined | rf_svd | golden | 1243 | 0.522 | 42.0% |
| duplicate_grouped | combined | rf_svd | pilot | 500 | 0.579 | 60.0% |
| duplicate_grouped | combined | rf_svd_heuristics | golden | 1243 | 0.511 | 32.0% |
| duplicate_grouped | combined | rf_svd_heuristics | pilot | 500 | 0.590 | 60.0% |
| duplicate_grouped | combined | xgb_svd | golden | 1243 | 0.506 | 34.0% |
| duplicate_grouped | combined | xgb_svd | pilot | 500 | 0.646 | 62.0% |
| duplicate_grouped | combined | xgb_svd_heuristics | golden | 1243 | 0.528 | 30.0% |
| duplicate_grouped | combined | xgb_svd_heuristics | pilot | 500 | 0.647 | 60.0% |
| duplicate_grouped | combined | xgb_heuristics_only | golden | 1243 | 0.469 | 28.0% |
| duplicate_grouped | combined | xgb_heuristics_only | pilot | 500 | 0.520 | 52.0% |
| duplicate_grouped | combined | lr_svd_control | golden | 1243 | 0.498 | 28.0% |
| duplicate_grouped | combined | lr_svd_control | pilot | 500 | 0.585 | 66.0% |
| duplicate_grouped | combined | lr_tfidf_baseline | golden | 1243 | 0.550 | 32.0% |
| duplicate_grouped | combined | lr_tfidf_baseline | pilot | 500 | 0.654 | 66.0% |
| duplicate_grouped | combined | lr_hybrid_baseline | golden | 1243 | 0.551 | 34.0% |
| duplicate_grouped | combined | lr_hybrid_baseline | pilot | 500 | 0.585 | 58.0% |
| source_disjoint | golden_only | rf_tfidf | golden | 1243 | 0.374 | 26.0% |
| source_disjoint | golden_only | rf_tfidf | pilot | 500 | 0.426 | 62.0% |
| source_disjoint | golden_only | rf_svd | golden | 1243 | 0.403 | 22.0% |
| source_disjoint | golden_only | rf_svd | pilot | 500 | 0.443 | 54.0% |
| source_disjoint | golden_only | rf_svd_heuristics | golden | 1243 | 0.456 | 24.0% |
| source_disjoint | golden_only | rf_svd_heuristics | pilot | 500 | 0.474 | 52.0% |
| source_disjoint | golden_only | xgb_svd | golden | 1243 | 0.467 | 20.0% |
| source_disjoint | golden_only | xgb_svd | pilot | 500 | 0.509 | 50.0% |
| source_disjoint | golden_only | xgb_svd_heuristics | golden | 1243 | 0.471 | 24.0% |
| source_disjoint | golden_only | xgb_svd_heuristics | pilot | 500 | 0.487 | 54.0% |
| source_disjoint | golden_only | xgb_heuristics_only | golden | 1243 | 0.362 | 20.0% |
| source_disjoint | golden_only | xgb_heuristics_only | pilot | 500 | 0.371 | 42.0% |
| source_disjoint | golden_only | lr_svd_control | golden | 1243 | 0.433 | 18.0% |
| source_disjoint | golden_only | lr_svd_control | pilot | 500 | 0.468 | 52.0% |
| source_disjoint | golden_only | lr_tfidf_baseline | golden | 1243 | 0.486 | 28.0% |
| source_disjoint | golden_only | lr_tfidf_baseline | pilot | 500 | 0.502 | 68.0% |
| source_disjoint | golden_only | lr_hybrid_baseline | golden | 1243 | 0.448 | 30.0% |
| source_disjoint | golden_only | lr_hybrid_baseline | pilot | 500 | 0.432 | 54.0% |
| source_disjoint | pilot_only | rf_tfidf | golden | 1243 | 0.354 | 24.0% |
| source_disjoint | pilot_only | rf_tfidf | pilot | 500 | 0.546 | 58.0% |
| source_disjoint | pilot_only | rf_svd | golden | 1243 | 0.293 | 32.0% |
| source_disjoint | pilot_only | rf_svd | pilot | 500 | 0.373 | 60.0% |
| source_disjoint | pilot_only | rf_svd_heuristics | golden | 1243 | 0.344 | 32.0% |
| source_disjoint | pilot_only | rf_svd_heuristics | pilot | 500 | 0.519 | 62.0% |
| source_disjoint | pilot_only | xgb_svd | golden | 1243 | 0.274 | 20.0% |
| source_disjoint | pilot_only | xgb_svd | pilot | 500 | 0.360 | 48.0% |
| source_disjoint | pilot_only | xgb_svd_heuristics | golden | 1243 | 0.326 | 18.0% |
| source_disjoint | pilot_only | xgb_svd_heuristics | pilot | 500 | 0.469 | 54.0% |
| source_disjoint | pilot_only | xgb_heuristics_only | golden | 1243 | 0.322 | 18.0% |
| source_disjoint | pilot_only | xgb_heuristics_only | pilot | 500 | 0.564 | 56.0% |
| source_disjoint | pilot_only | lr_svd_control | golden | 1243 | 0.277 | 30.0% |
| source_disjoint | pilot_only | lr_svd_control | pilot | 500 | 0.482 | 60.0% |
| source_disjoint | pilot_only | lr_tfidf_baseline | golden | 1243 | 0.382 | 26.0% |
| source_disjoint | pilot_only | lr_tfidf_baseline | pilot | 500 | 0.652 | 62.0% |
| source_disjoint | pilot_only | lr_hybrid_baseline | golden | 1243 | 0.305 | 20.0% |
| source_disjoint | pilot_only | lr_hybrid_baseline | pilot | 500 | 0.561 | 58.0% |
| source_disjoint | combined | rf_tfidf | golden | 1243 | 0.401 | 28.0% |
| source_disjoint | combined | rf_tfidf | pilot | 500 | 0.586 | 66.0% |
| source_disjoint | combined | rf_svd | golden | 1243 | 0.450 | 20.0% |
| source_disjoint | combined | rf_svd | pilot | 500 | 0.586 | 62.0% |
| source_disjoint | combined | rf_svd_heuristics | golden | 1243 | 0.451 | 24.0% |
| source_disjoint | combined | rf_svd_heuristics | pilot | 500 | 0.584 | 66.0% |
| source_disjoint | combined | xgb_svd | golden | 1243 | 0.448 | 22.0% |
| source_disjoint | combined | xgb_svd | pilot | 500 | 0.607 | 64.0% |
| source_disjoint | combined | xgb_svd_heuristics | golden | 1243 | 0.477 | 18.0% |
| source_disjoint | combined | xgb_svd_heuristics | pilot | 500 | 0.631 | 66.0% |
| source_disjoint | combined | xgb_heuristics_only | golden | 1243 | 0.331 | 22.0% |
| source_disjoint | combined | xgb_heuristics_only | pilot | 500 | 0.435 | 56.0% |
| source_disjoint | combined | lr_svd_control | golden | 1243 | 0.461 | 26.0% |
| source_disjoint | combined | lr_svd_control | pilot | 500 | 0.528 | 58.0% |
| source_disjoint | combined | lr_tfidf_baseline | golden | 1243 | 0.512 | 28.0% |
| source_disjoint | combined | lr_tfidf_baseline | pilot | 500 | 0.630 | 66.0% |
| source_disjoint | combined | lr_hybrid_baseline | golden | 1243 | 0.441 | 34.0% |
| source_disjoint | combined | lr_hybrid_baseline | pilot | 500 | 0.512 | 60.0% |

## Per-class precision/recall: combined training

| CV | Model | Source | Class | Support | Precision | Recall | F1 |
|---|---|---|---|---:|---:|---:|---:|
| duplicate_grouped | rf_tfidf | golden | None | 455 | 0.617 | 0.754 | 0.679 |
| duplicate_grouped | rf_tfidf | golden | Minimal–Basic | 692 | 0.752 | 0.663 | 0.705 |
| duplicate_grouped | rf_tfidf | golden | Good–Excellent | 64 | 0.246 | 0.266 | 0.256 |
| duplicate_grouped | rf_tfidf | golden | Problematic Content | 32 | 0.500 | 0.125 | 0.200 |
| duplicate_grouped | rf_tfidf | pilot | None | 164 | 0.550 | 0.970 | 0.702 |
| duplicate_grouped | rf_tfidf | pilot | Minimal–Basic | 266 | 0.811 | 0.436 | 0.567 |
| duplicate_grouped | rf_tfidf | pilot | Good–Excellent | 54 | 0.562 | 0.667 | 0.610 |
| duplicate_grouped | rf_tfidf | pilot | Problematic Content | 16 | 1.000 | 0.250 | 0.400 |
| duplicate_grouped | rf_svd | golden | None | 455 | 0.705 | 0.646 | 0.674 |
| duplicate_grouped | rf_svd | golden | Minimal–Basic | 692 | 0.739 | 0.701 | 0.720 |
| duplicate_grouped | rf_svd | golden | Good–Excellent | 64 | 0.211 | 0.531 | 0.302 |
| duplicate_grouped | rf_svd | golden | Problematic Content | 32 | 0.889 | 0.250 | 0.390 |
| duplicate_grouped | rf_svd | pilot | None | 164 | 0.616 | 0.744 | 0.674 |
| duplicate_grouped | rf_svd | pilot | Minimal–Basic | 266 | 0.718 | 0.545 | 0.620 |
| duplicate_grouped | rf_svd | pilot | Good–Excellent | 54 | 0.447 | 0.778 | 0.568 |
| duplicate_grouped | rf_svd | pilot | Problematic Content | 16 | 0.833 | 0.312 | 0.455 |
| duplicate_grouped | rf_svd_heuristics | golden | None | 455 | 0.673 | 0.747 | 0.708 |
| duplicate_grouped | rf_svd_heuristics | golden | Minimal–Basic | 692 | 0.770 | 0.684 | 0.724 |
| duplicate_grouped | rf_svd_heuristics | golden | Good–Excellent | 64 | 0.241 | 0.438 | 0.311 |
| duplicate_grouped | rf_svd_heuristics | golden | Problematic Content | 32 | 0.750 | 0.188 | 0.300 |
| duplicate_grouped | rf_svd_heuristics | pilot | None | 164 | 0.582 | 0.970 | 0.728 |
| duplicate_grouped | rf_svd_heuristics | pilot | Minimal–Basic | 266 | 0.841 | 0.417 | 0.558 |
| duplicate_grouped | rf_svd_heuristics | pilot | Good–Excellent | 54 | 0.478 | 0.796 | 0.597 |
| duplicate_grouped | rf_svd_heuristics | pilot | Problematic Content | 16 | 1.000 | 0.312 | 0.476 |
| duplicate_grouped | xgb_svd | golden | None | 455 | 0.710 | 0.631 | 0.668 |
| duplicate_grouped | xgb_svd | golden | Minimal–Basic | 692 | 0.739 | 0.720 | 0.729 |
| duplicate_grouped | xgb_svd | golden | Good–Excellent | 64 | 0.214 | 0.516 | 0.303 |
| duplicate_grouped | xgb_svd | golden | Problematic Content | 32 | 0.636 | 0.219 | 0.326 |
| duplicate_grouped | xgb_svd | pilot | None | 164 | 0.624 | 0.659 | 0.641 |
| duplicate_grouped | xgb_svd | pilot | Minimal–Basic | 266 | 0.709 | 0.594 | 0.646 |
| duplicate_grouped | xgb_svd | pilot | Good–Excellent | 54 | 0.472 | 0.778 | 0.587 |
| duplicate_grouped | xgb_svd | pilot | Problematic Content | 16 | 0.733 | 0.688 | 0.710 |
| duplicate_grouped | xgb_svd_heuristics | golden | None | 455 | 0.678 | 0.721 | 0.699 |
| duplicate_grouped | xgb_svd_heuristics | golden | Minimal–Basic | 692 | 0.774 | 0.704 | 0.737 |
| duplicate_grouped | xgb_svd_heuristics | golden | Good–Excellent | 64 | 0.248 | 0.453 | 0.320 |
| duplicate_grouped | xgb_svd_heuristics | golden | Problematic Content | 32 | 0.615 | 0.250 | 0.356 |
| duplicate_grouped | xgb_svd_heuristics | pilot | None | 164 | 0.608 | 0.878 | 0.718 |
| duplicate_grouped | xgb_svd_heuristics | pilot | Minimal–Basic | 266 | 0.812 | 0.504 | 0.622 |
| duplicate_grouped | xgb_svd_heuristics | pilot | Good–Excellent | 54 | 0.476 | 0.741 | 0.580 |
| duplicate_grouped | xgb_svd_heuristics | pilot | Problematic Content | 16 | 0.714 | 0.625 | 0.667 |
| duplicate_grouped | xgb_heuristics_only | golden | None | 455 | 0.640 | 0.738 | 0.686 |
| duplicate_grouped | xgb_heuristics_only | golden | Minimal–Basic | 692 | 0.810 | 0.598 | 0.688 |
| duplicate_grouped | xgb_heuristics_only | golden | Good–Excellent | 64 | 0.146 | 0.344 | 0.205 |
| duplicate_grouped | xgb_heuristics_only | golden | Problematic Content | 32 | 0.232 | 0.406 | 0.295 |
| duplicate_grouped | xgb_heuristics_only | pilot | None | 164 | 0.572 | 0.970 | 0.719 |
| duplicate_grouped | xgb_heuristics_only | pilot | Minimal–Basic | 266 | 0.859 | 0.274 | 0.416 |
| duplicate_grouped | xgb_heuristics_only | pilot | Good–Excellent | 54 | 0.375 | 0.778 | 0.506 |
| duplicate_grouped | xgb_heuristics_only | pilot | Problematic Content | 16 | 0.360 | 0.562 | 0.439 |
| duplicate_grouped | lr_svd_control | golden | None | 455 | 0.678 | 0.673 | 0.675 |
| duplicate_grouped | lr_svd_control | golden | Minimal–Basic | 692 | 0.778 | 0.546 | 0.642 |
| duplicate_grouped | lr_svd_control | golden | Good–Excellent | 64 | 0.163 | 0.641 | 0.260 |
| duplicate_grouped | lr_svd_control | golden | Problematic Content | 32 | 0.327 | 0.562 | 0.414 |
| duplicate_grouped | lr_svd_control | pilot | None | 164 | 0.634 | 0.720 | 0.674 |
| duplicate_grouped | lr_svd_control | pilot | Minimal–Basic | 266 | 0.745 | 0.417 | 0.535 |
| duplicate_grouped | lr_svd_control | pilot | Good–Excellent | 54 | 0.343 | 0.907 | 0.497 |
| duplicate_grouped | lr_svd_control | pilot | Problematic Content | 16 | 0.545 | 0.750 | 0.632 |
| duplicate_grouped | lr_tfidf_baseline | golden | None | 455 | 0.659 | 0.765 | 0.708 |
| duplicate_grouped | lr_tfidf_baseline | golden | Minimal–Basic | 692 | 0.791 | 0.689 | 0.737 |
| duplicate_grouped | lr_tfidf_baseline | golden | Good–Excellent | 64 | 0.237 | 0.359 | 0.286 |
| duplicate_grouped | lr_tfidf_baseline | golden | Problematic Content | 32 | 0.733 | 0.344 | 0.468 |
| duplicate_grouped | lr_tfidf_baseline | pilot | None | 164 | 0.588 | 0.939 | 0.723 |
| duplicate_grouped | lr_tfidf_baseline | pilot | Minimal–Basic | 266 | 0.842 | 0.462 | 0.597 |
| duplicate_grouped | lr_tfidf_baseline | pilot | Good–Excellent | 54 | 0.500 | 0.759 | 0.603 |
| duplicate_grouped | lr_tfidf_baseline | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| duplicate_grouped | lr_hybrid_baseline | golden | None | 455 | 0.673 | 0.804 | 0.733 |
| duplicate_grouped | lr_hybrid_baseline | golden | Minimal–Basic | 692 | 0.828 | 0.668 | 0.739 |
| duplicate_grouped | lr_hybrid_baseline | golden | Good–Excellent | 64 | 0.216 | 0.391 | 0.278 |
| duplicate_grouped | lr_hybrid_baseline | golden | Problematic Content | 32 | 0.520 | 0.406 | 0.456 |
| duplicate_grouped | lr_hybrid_baseline | pilot | None | 164 | 0.592 | 0.945 | 0.728 |
| duplicate_grouped | lr_hybrid_baseline | pilot | Minimal–Basic | 266 | 0.859 | 0.414 | 0.558 |
| duplicate_grouped | lr_hybrid_baseline | pilot | Good–Excellent | 54 | 0.443 | 0.796 | 0.570 |
| duplicate_grouped | lr_hybrid_baseline | pilot | Problematic Content | 16 | 0.538 | 0.438 | 0.483 |
| source_disjoint | rf_tfidf | golden | None | 455 | 0.534 | 0.732 | 0.617 |
| source_disjoint | rf_tfidf | golden | Minimal–Basic | 692 | 0.706 | 0.545 | 0.615 |
| source_disjoint | rf_tfidf | golden | Good–Excellent | 64 | 0.185 | 0.234 | 0.207 |
| source_disjoint | rf_tfidf | golden | Problematic Content | 32 | 0.750 | 0.094 | 0.167 |
| source_disjoint | rf_tfidf | pilot | None | 164 | 0.542 | 0.976 | 0.697 |
| source_disjoint | rf_tfidf | pilot | Minimal–Basic | 266 | 0.807 | 0.425 | 0.557 |
| source_disjoint | rf_tfidf | pilot | Good–Excellent | 54 | 0.583 | 0.648 | 0.614 |
| source_disjoint | rf_tfidf | pilot | Problematic Content | 16 | 1.000 | 0.312 | 0.476 |
| source_disjoint | rf_svd | golden | None | 455 | 0.656 | 0.567 | 0.608 |
| source_disjoint | rf_svd | golden | Minimal–Basic | 692 | 0.667 | 0.618 | 0.642 |
| source_disjoint | rf_svd | golden | Good–Excellent | 64 | 0.171 | 0.531 | 0.259 |
| source_disjoint | rf_svd | golden | Problematic Content | 32 | 0.667 | 0.188 | 0.293 |
| source_disjoint | rf_svd | pilot | None | 164 | 0.549 | 0.616 | 0.580 |
| source_disjoint | rf_svd | pilot | Minimal–Basic | 266 | 0.650 | 0.545 | 0.593 |
| source_disjoint | rf_svd | pilot | Good–Excellent | 54 | 0.506 | 0.815 | 0.624 |
| source_disjoint | rf_svd | pilot | Problematic Content | 16 | 1.000 | 0.375 | 0.545 |
| source_disjoint | rf_svd_heuristics | golden | None | 455 | 0.613 | 0.738 | 0.670 |
| source_disjoint | rf_svd_heuristics | golden | Minimal–Basic | 692 | 0.728 | 0.579 | 0.645 |
| source_disjoint | rf_svd_heuristics | golden | Good–Excellent | 64 | 0.176 | 0.375 | 0.240 |
| source_disjoint | rf_svd_heuristics | golden | Problematic Content | 32 | 0.625 | 0.156 | 0.250 |
| source_disjoint | rf_svd_heuristics | pilot | None | 164 | 0.544 | 0.951 | 0.692 |
| source_disjoint | rf_svd_heuristics | pilot | Minimal–Basic | 266 | 0.810 | 0.353 | 0.492 |
| source_disjoint | rf_svd_heuristics | pilot | Good–Excellent | 54 | 0.484 | 0.815 | 0.607 |
| source_disjoint | rf_svd_heuristics | pilot | Problematic Content | 16 | 1.000 | 0.375 | 0.545 |
| source_disjoint | xgb_svd | golden | None | 455 | 0.680 | 0.503 | 0.578 |
| source_disjoint | xgb_svd | golden | Minimal–Basic | 692 | 0.649 | 0.637 | 0.643 |
| source_disjoint | xgb_svd | golden | Good–Excellent | 64 | 0.176 | 0.562 | 0.268 |
| source_disjoint | xgb_svd | golden | Problematic Content | 32 | 0.381 | 0.250 | 0.302 |
| source_disjoint | xgb_svd | pilot | None | 164 | 0.599 | 0.610 | 0.604 |
| source_disjoint | xgb_svd | pilot | Minimal–Basic | 266 | 0.680 | 0.590 | 0.632 |
| source_disjoint | xgb_svd | pilot | Good–Excellent | 54 | 0.457 | 0.778 | 0.575 |
| source_disjoint | xgb_svd | pilot | Problematic Content | 16 | 0.800 | 0.500 | 0.615 |
| source_disjoint | xgb_svd_heuristics | golden | None | 455 | 0.653 | 0.688 | 0.670 |
| source_disjoint | xgb_svd_heuristics | golden | Minimal–Basic | 692 | 0.719 | 0.595 | 0.651 |
| source_disjoint | xgb_svd_heuristics | golden | Good–Excellent | 64 | 0.179 | 0.469 | 0.259 |
| source_disjoint | xgb_svd_heuristics | golden | Problematic Content | 32 | 0.391 | 0.281 | 0.327 |
| source_disjoint | xgb_svd_heuristics | pilot | None | 164 | 0.588 | 0.860 | 0.698 |
| source_disjoint | xgb_svd_heuristics | pilot | Minimal–Basic | 266 | 0.797 | 0.474 | 0.594 |
| source_disjoint | xgb_svd_heuristics | pilot | Good–Excellent | 54 | 0.489 | 0.833 | 0.616 |
| source_disjoint | xgb_svd_heuristics | pilot | Problematic Content | 16 | 0.800 | 0.500 | 0.615 |
| source_disjoint | xgb_heuristics_only | golden | None | 455 | 0.488 | 0.662 | 0.562 |
| source_disjoint | xgb_heuristics_only | golden | Minimal–Basic | 692 | 0.700 | 0.283 | 0.403 |
| source_disjoint | xgb_heuristics_only | golden | Good–Excellent | 64 | 0.135 | 0.438 | 0.206 |
| source_disjoint | xgb_heuristics_only | golden | Problematic Content | 32 | 0.094 | 0.406 | 0.153 |
| source_disjoint | xgb_heuristics_only | pilot | None | 164 | 0.533 | 0.933 | 0.678 |
| source_disjoint | xgb_heuristics_only | pilot | Minimal–Basic | 266 | 0.746 | 0.177 | 0.286 |
| source_disjoint | xgb_heuristics_only | pilot | Good–Excellent | 54 | 0.325 | 0.741 | 0.452 |
| source_disjoint | xgb_heuristics_only | pilot | Problematic Content | 16 | 0.259 | 0.438 | 0.326 |
| source_disjoint | lr_svd_control | golden | None | 455 | 0.687 | 0.578 | 0.628 |
| source_disjoint | lr_svd_control | golden | Minimal–Basic | 692 | 0.711 | 0.504 | 0.590 |
| source_disjoint | lr_svd_control | golden | Good–Excellent | 64 | 0.136 | 0.641 | 0.225 |
| source_disjoint | lr_svd_control | golden | Problematic Content | 32 | 0.294 | 0.625 | 0.400 |
| source_disjoint | lr_svd_control | pilot | None | 164 | 0.553 | 0.604 | 0.577 |
| source_disjoint | lr_svd_control | pilot | Minimal–Basic | 266 | 0.633 | 0.357 | 0.457 |
| source_disjoint | lr_svd_control | pilot | Good–Excellent | 54 | 0.327 | 0.889 | 0.478 |
| source_disjoint | lr_svd_control | pilot | Problematic Content | 16 | 0.500 | 0.750 | 0.600 |
| source_disjoint | lr_tfidf_baseline | golden | None | 455 | 0.617 | 0.738 | 0.672 |
| source_disjoint | lr_tfidf_baseline | golden | Minimal–Basic | 692 | 0.746 | 0.600 | 0.665 |
| source_disjoint | lr_tfidf_baseline | golden | Good–Excellent | 64 | 0.190 | 0.375 | 0.253 |
| source_disjoint | lr_tfidf_baseline | golden | Problematic Content | 32 | 0.688 | 0.344 | 0.458 |
| source_disjoint | lr_tfidf_baseline | pilot | None | 164 | 0.554 | 0.909 | 0.688 |
| source_disjoint | lr_tfidf_baseline | pilot | Minimal–Basic | 266 | 0.790 | 0.410 | 0.540 |
| source_disjoint | lr_tfidf_baseline | pilot | Good–Excellent | 54 | 0.494 | 0.759 | 0.599 |
| source_disjoint | lr_tfidf_baseline | pilot | Problematic Content | 16 | 0.900 | 0.562 | 0.692 |
| source_disjoint | lr_hybrid_baseline | golden | None | 455 | 0.541 | 0.776 | 0.637 |
| source_disjoint | lr_hybrid_baseline | golden | Minimal–Basic | 692 | 0.726 | 0.379 | 0.498 |
| source_disjoint | lr_hybrid_baseline | golden | Good–Excellent | 64 | 0.187 | 0.500 | 0.272 |
| source_disjoint | lr_hybrid_baseline | golden | Problematic Content | 32 | 0.276 | 0.500 | 0.356 |
| source_disjoint | lr_hybrid_baseline | pilot | None | 164 | 0.531 | 0.896 | 0.667 |
| source_disjoint | lr_hybrid_baseline | pilot | Minimal–Basic | 266 | 0.764 | 0.316 | 0.447 |
| source_disjoint | lr_hybrid_baseline | pilot | Good–Excellent | 54 | 0.400 | 0.741 | 0.519 |
| source_disjoint | lr_hybrid_baseline | pilot | Problematic Content | 16 | 0.462 | 0.375 | 0.414 |

## Interpretation limits

Compare Random Forest sparse versus SVD to identify compression effects, then compare learners sharing SVD. A weaker tree result does not establish that all possible XGBoost settings are worse. A stronger result on Qwen labels does not establish stronger human-label validity. Source-disjoint results are essential because document styles and URL-rule flags can encode source biases. No model result establishes balanced actual class yields over the unscored 140k candidate pool. Problematic remains separate; all existing exclusions and sampling constraints still apply.
