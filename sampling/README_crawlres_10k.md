# Heuristic 10k crawl-res sampling

## TF-IDF-guided exact-match rebuild

```sh
uv run --env-file .env python sampling/rebuild_tfidf_10k.py all
```

This workflow preserves the 500 existing Qwen pilot rows and selects 9,500 fresh
exact-matched FineWeb/crawl-res pairs using the combined-development TF-IDF +
logistic-regression ranker. It does not call Qwen. The 311 reserved golden
holdout rows are excluded from model fitting; all golden/native-test exclusions
remain in candidate preparation. New scores are not educational annotations.

The editable overlay is `configs/crawlres_10k_tfidf.json`. New selection targets:
5,000 Good–Excellent-ranked, 2,500 None-ranked, 1,000 Minimal–Basic-ranked,
500 random controls, 400 high-entropy examples, and 100 Problematic diagnostics.
Targets express sampling intent rather than assigned classes. Original source
caps, Wikipedia/short limits, source/length diversity, exact matching and
literal/near-duplicate checks apply to the fixed 500 plus all additions.

Stages `profile`, `score`, `select`, `publish` support checkpointed execution.
The whole eligible exact-pair population is scored. Selection considers descending
score bands, with source/length balancing within each band. Every selected pair
is reverified against the pinned current mapping before one atomic HF update.
`text` is full FineWeb plain text and `crawl_res_text` is full Markdown.
`qwen_label` is retained only for the existing 500, with new rows explicitly
`unannotated`. The description distinguishes predictions from annotations.
Generated data/model caches are deleted only after remote checksum and streaming
loader verification. Aggregate reports remain in `reports/crawlres_10k_tfidf/`.

## Historical rule-based exact-match workflow

```sh
uv run --env-file .env python sampling/sample_exact_crawlres.py all
```

The current annotation subset is sampled only from `exact_match` pairs in the
mapped train data. `configs/crawlres_10k_exact.json` inherits the established URL
rules, lexical lists, seed, 4,000/4,000/1,000/1,000 pool allocation, and domain/
Wikipedia caps from `configs/crawlres_10k.json`. Quantiles and paragraph-frequency
statistics are recalculated on the eligible deduplicated exact-match population.
The controls use random priorities without educational-score constraints, with
global metadata caps applied to all pools.

High eligibility preserves original positives and adds a literal definition/
instruction rule: at least two existing educational terms, with alphabetic
suffixes permitted for single-word terms of at least four characters, including
one predefined definition/instruction marker. Original quality, length, language
and negative-signal gates still apply. `high_candidate_tier` distinguishes
`original` and `expanded`; `educational_terms_prefix` records the expanded hits.
No uncertain-to-high fallback is permitted. The policy was approved after the
aggregate review in `reports/crawlres_10k_exact/high_rule_review.md`; its small
human-label diagnostic suggests lower precision, not guaranteed high labels.

`text` is full FineWeb plain text for annotation. `crawl_res_text` retains the
full original Markdown; `fineweb_text` and the source IDs/URLs make the linkage
explicit. Original crawl-res metadata/source strata are recovered from the
immutable full-schema mapping ancestor. Every selected pair is rechecked against
the current slim mapped snapshot before publication. The golden quarantine is
inherited, with additional literal golden and reserved native-FineWeb-test guards.
No LLM or saved educational labels choose candidates.

Stages `profile`, `select`, and `publish` allow resumable work. Only a validated
complete sample replaces `yasalma/crawl-res-llm-annotation-10k-subset`, together
with its updated card in one commit. Generated cache and sample exports are
deleted after remote checksum verification. Aggregate evidence remains under
`sampling/reports/crawlres_10k_exact`.

## Historical full-crawl workflow

`sample_crawlres.py` streams the complete pinned crawl-res revision recorded in
the mapping manifest. It does not restrict the population to FineWeb-aligned
records, and does not call LLMs, use embeddings, or use saved model labels to
choose documents. Pool names express selection intent, not educational labels.

The editable policy is `configs/crawlres_10k.json`. Defaults are 4,000 high-value
candidates, 4,000 None candidates, 1,000 uncertain candidates, and 1,000 random
controls, with seed 42. The domain cap is 10% of the complete sample; Wikipedia
is capped at 1,000 records with at most 15% short texts. Wikipedia language hosts
share one cap group; KPFU subdomains share another.

```sh
uv run --env-file .env python sampling/sample_crawlres.py all
```

Stages are also available separately: `profile`, `catalog`, `paragraphs`,
`classify`, and `select`. Profile checkpoints resume completed batches and shards.
Catalog/profile inputs, policy, and core code hashes are frozen; changing them
requires a different `cache_dir` rather than silently mixing runs. Later analysis
stages can restart without downloading the text corpus again.

## Eligibility and golden exclusion

- Retain nonempty visible word/number text and the complete original record.
- Protect all golden texts, recovered source URLs, known candidate texts/IDs,
  current Wikipedia redirects/page IDs, and broad normalized URL aliases. This
  includes golden references with no recovered crawl-res counterpart. The prior
  FineWeb-test exclusion guard is additionally reserved.
- Reject exact normalized or whitespace-compacted protected text, full partial
  copies, and documents with sufficient distinct rare literal protected passages.
  Shared-passage screening is deliberately conservative and can exclude related
  content that is not a true golden duplicate.
- Propagate quarantine across records connected by ID, normalized URL, canonical
  text hash, or compact text hash until stable.
- Deduplicate on those same keys, choosing deterministic seed-based random
  representatives. URL deduplication also folds Wikipedia title/mobile URL and
  Belem print/node variants. Chained nonprotected duplicate groups are not an
  exhaustive global near-duplicate clustering.

The final sample receives a denser literal-passage golden check. Leakage
screening is approximate and cannot prove the absence of every transformed copy.

## Features and heuristic pools

Lengths come from full Markdown rendering, followed by HTML unescaping, Unicode
NFKC normalization, case folding and word/number tokenization. Length-bin
boundaries are exact order statistics at the configured corpus quantiles of the
eligible deduplicated population. The original Markdown is never truncated.

Paragraph-frequency profiling counts distinct normalized raw Markdown lines
40–800 characters long within each eligible domain. A line is treated as
boilerplate if it appears in at least the larger of five documents or 2% of the
domain's eligible documents. This is a transparent approximation to repeated
template detection; shorter navigation lines are covered by other indicators.

High candidates require sufficient unique prose and acceptable link/repetition
levels, together with an educational-source or vocabulary signal. Giylem and
educational-content sites get source signals; Wikipedia article namespaces and
Tatarica provide Basic-or-higher reference candidates. Belem and Darelfonyn are
not blanket high-value allowlists.

None candidates combine commercial terms, short administrative content,
navigation/boilerplate measures and URL-path signals. Matching one educational
and one None heuristic routes a document to the uncertain pool. `tt.*` outside
Wikipedia, suspicious vocabulary, or known non-Tatar language metadata also
route to uncertainty; they are not automatically assigned None. No language
prediction is run, and source language metadata can itself be imperfect.

Scores, matched terms, primary rule, eligibility pool, and final requested pool
are exported. Full thresholds and lexical lists are in the saved policy.

## Selection and random-control interpretation

Draw the random control first, using stable uniform random priorities over the
exact/compact/URL/ID-deduplicated eligible population. Educational heuristics do
not constrain it. Final leakage screening and near-duplicate rejection still
apply: the resulting control is **not** a simple random sample over fully
resolved global near-duplicate clusters.

Targeted pools balance rule, source and length strata. Within strata, candidates
follow seed-based random priorities, not highest-score ordering. Global domain
and Wikipedia limits apply. Near-identical selected documents are rejected using
literal word-shingle Jaccard overlap with a bounded bottom-hash retrieval index.
This near-duplicate search is approximate.

If a requested pool cannot be filled under its criteria and caps, configured
fallback pools may supply replacements. Such records retain both the requested
and actual eligibility pools, and all fallbacks are counted. Domain caps and
golden exclusions are never silently relaxed.

## Outputs

The root `crawlres_sample_10k/` directory contains the complete sample as
`sample.parquet`, `sample.jsonl`, and `sample.json`; the policy, pinned manifest,
population/selection summary and a README accompany it. A 40-document diagnostic
review pack contains ten full records per pool. It is a subset of the sample,
not an additional selection or independent evaluation set.

Large resumable SQLite caches stay under ignored `sampling/cache/`. Neither
sample nor caches are uploaded to Hugging Face by the sampler.

Verification:

```sh
uv run python -m unittest discover -s sampling -p 'test_crawlres_sampler.py'
uv run python sampling/audit_crawlres_sample.py
uv run python sampling/report_crawlres_sample.py
```
