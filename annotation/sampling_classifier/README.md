# Non-LLM sampling-classifier experiment

This experiment evaluates character TF-IDF, document-local heuristic features
and class-balanced logistic regression using existing labels only. It does not
modify the current 10k dataset or call any annotation API.

```sh
uv run python -m unittest discover -s annotation/sampling_classifier -p 'test_*.py'
uv run python -u annotation/sampling_classifier/experiment.py
uv run python annotation/sampling_classifier/analyze.py
```

The input is the pinned root export `golden_plus_500_qwen.csv`: 1,557 human
golden records and 500 Qwen pilot records. Human four-class consensus is used
for golden targets; existing Qwen four-class labels are used for pilot targets.
The four classes are None, Minimal–Basic, Good–Excellent and Problematic Content.
Golden records without a four-class consensus are excluded from supervision.
Qwen labels on golden records are never substituted for human targets.

Before any development evaluation, `reports/holdout_manifest.json` freezes a
grouped approximately 20% golden holdout. Connected pilot records would also be
excluded. No holdout predictions or performance estimates are generated. The
whole golden set has informed earlier work, so this newly reserved subset cannot
be called a historically untouched final benchmark.

Duplicate grouping joins canonical/compact copies, original FineWeb IDs,
normalized URL aliases and literal near/partial copies. All-pairs character
cosine screening retrieves candidates for exact word-shingle checks. The
grouping vocabulary is discarded, not reused for classifier learning. It is
label-free but approximate; transformed copies can escape it.

Three training setups (golden only, pilot only, combined) use common held-out
development folds. Combined training weights Qwen targets 0.5 relative to human
targets; inverse duplicate-group size reduces copy multiplicity. All vocabulary,
IDF, numeric scaling and categorical encoding are fitted within training folds.
Hyperparameters are fixed; no tuning uses the reserved holdout.

The main model adds document-local features and URL-rule flags to char_wb 3–5
gram TF-IDF. Ablations remove URL flags or all numeric features, use domain
identity alone, or add explicit domain identity. An additional source-disjoint
CV groups whole domain families and duplicate components together. Actual
sampling strata, source labels, Qwen reasons, educational labels and IDs never
enter the predictor matrix. Both label sources receive consistent features from
FineWeb plain text; corpus-level boilerplate frequencies are not predictors.

Reports retain human-source and Qwen-source metrics separately. Precision@K
compares ranking of Good–Excellent records. The old heuristic baseline uses
saved original-high first, then expanded-high, with seeded label-independent
ties. Pilot design-weighted metrics target the original 10k distribution, not
the full 140k candidate pool. Conditional group bootstraps assess ranking
differences without retraining. Class-balanced probabilities are not calibrated
class prevalences.

`config.json` fixes a conservative candidate-scoring gate before results:
combined/main-model pilot P@50 must improve by at least 10 percentage points
with a positive bootstrap lower bound under both CV schemes; human-source
macro F1 must reach 0.50 under both. Passing this screen permits further
exploration, not guaranteed sampling yields. Failure means no full-corpus
scoring or 9,500-record selection on this evidence.

Outputs: `reports/report.md`, metrics and fold audits, source-separated OOF
predictions, frozen input/code manifests, duplicate-group evidence, and scoring
decision. Fold checkpoints contain probabilities/indices only in ignored
`data/`; they can resume the identical experiment without repeating completed
fits. Experiment inputs and configuration are fingerprinted. Do not change the
reserved holdout when changing a model or experimental configuration.

Completed results are in [the evaluation report](reports/report.md) and
[source-bias / yield analysis](reports/yield_and_bias_analysis.md), with
machine-readable metrics, OOF probabilities and fold audits beside them.
The primary hybrid failed the conservative scoring gate on unseen-domain human
macro F1. Combined text-only was a stronger exploratory ablation; its favorable
ranking result does not validate 140k class yields or make the primary gate pass.
The existing 10k and the fixed 500 remain unchanged; no 140k scoring or new
selection was performed.

## Random Forest / XGBoost extension

```sh
uv run python -m unittest discover -s annotation/sampling_classifier -p 'test_*.py'
uv run python -u annotation/sampling_classifier/trees.py
```

The extension reuses the original frozen folds, holdout and label-source
reliability weights. `trees_config.json` fixes seven model/representation
variants before the run: Random Forest on sparse TF-IDF; Random Forest and
XGBoost on 96-dimensional fold-local SVD with/without heuristic features;
XGBoost on heuristic features alone; and logistic regression on SVD as a
compression control. Original sparse and hybrid LR predictions are reused.
All three training setups and both CV schemes are retained. No early stopping
or hyperparameter tuning uses the outer test folds.

Tree results, class metrics, conditional bootstrap comparisons and OOF scores
are in `reports/trees/`. Identical-fold checkpoints are in ignored `data/trees/`.
This is an exploratory extension using already inspected development folds;
comparing more variants does not create an independent confirmation set.

XGBoost is pinned to 2.1.x for compatibility with this Intel Mac. On macOS the
runner uses a process-local library path to the OpenMP runtime bundled with
scikit-learn, if available. It does not change the shell environment or require
an OpenMP system installation. Other platforms use their normal XGBoost runtime.

The completed [tree comparison report](reports/trees/report.md) covers 210 new
fits. On combined training with unseen domains, RF + compact text/heuristics and
XGBoost + compact text/heuristics match sparse LR at 66% GE P@50. XGBoost has
similar Qwen macro F1 (0.631 versus 0.630), but lower human macro F1 (0.477 versus
0.512). These settings provide no demonstrated reason to replace sparse LR.
The golden holdout and existing 10k remain unchanged.

## Late-fusion hybrid scoring

```sh
uv run python -u annotation/sampling_classifier/late_fusion.py
```

This compares TF-IDF alone with a convex score blend, rather than concatenating
features: `(1 - alpha) * text_scores + alpha * heuristic_scores`.
`late_fusion_config.json` fixes the grid and two objectives. Alpha is chosen on
fresh three-fold INNER-CV predictions inside each frozen outer training fold;
outer test predictions/labels never select alpha. The two separate heuristic
branches use direct high/none rule hypotheses (uncertain abstains), or a learned
four-class heuristic-only logistic head. Features/rules are recomputed uniformly
on plain text for both label sources; corpus boilerplate is set to zero, so this
is a local rule proxy rather than the original corpus-aware Markdown assignment.

Combined human/Qwen training and both outer CV schemes are retained. The
reserved golden holdout is not scored. A complementary foldwise top-decile
diagnostic avoids comparing score magnitudes across outer models with different
alpha values. See `reports/late_fusion/` for the evaluation, selected weights,
inner-fold audit and OOF scores. Nested selection limits tuning leakage, but the
development dataset has been inspected before; it is not an independent new
benchmark. No annotation calls or 10k changes are made.

Completed [late-fusion results](reports/late_fusion/report.md): ranking-tuned
direct-rule blending gives 62% grouped / 68% unseen-domain GE P@50, versus
66% / 66% for TF-IDF alone. The unseen-domain +2-point gain has a conditional
bootstrap interval of -4 to +10 points. Learned-heuristic blends do not give a
consistent ranking advantage either. Keep TF-IDF as the default ranker; the
hybrids remain exploratory rather than a validated sampler replacement.
