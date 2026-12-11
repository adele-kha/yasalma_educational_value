---
viewer: true
language:
- tt
task_categories:
- text-classification
configs:
- config_name: default
  default: true
  data_files:
  - split: train
    path: data/train/*.parquet
  - split: test
    path: data/test/*.parquet
---

# Full Tatar FineWeb ↔ crawl-res mapping

This is a full-corpus alignment inventory, with **5,596,297 train rows** and the existing **1,557 golden rows as test**.
The train split contains all recovered candidate pairs and unmatched records from either source, with a null missing side. Multiple candidate pairs can share a source ID. `pair_id` identifies an alignment row.

Scope: all **4,265,586** records in [yasalma/crawl-res](https://huggingface.co/datasets/yasalma/crawl-res) at `dc8f0d22c2287e5f8214b26992d87a176aa454a4`, and all **1,921,373** indexed Tatar-Cyrillic records from [FineWeb-2](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) at `af9c13333eb981300149d5ca60a8e9d659b276b9`: retained train, retained test, and removed train. This is not the multilingual FineWeb corpus. The input native partition is recorded independently in `fineweb_partition`; the published test split consists only of the golden references.

## Splits and labels

- **test** preserves the previous golden mapping's 1,557 rows, full texts, URLs, IDs, match categories, human labels and Qwen/Muse predictions. Existing column values are unchanged. New source/provenance columns are nullable where unavailable.
- **train** contains the rest of the alignment inventory after golden-related quarantine. Educational labels and predictions are **null**: no new annotation or LLM inference has been performed. Missing labels are not the educational class `None`. Transfer flags in train are false because there are no labels to transfer; they do not prohibit later annotation of approximate matches.

The golden set has already informed prompt/model selection. Naming it `test` does not make it a pristine, previously unused final benchmark.

## Match-label legend

| Label | Meaning |
|---|---|
| `exact_match` | Equal normalized visible word/number sequences; punctuation, casing, whitespace and Unicode presentation may differ. |
| `same_page` | Same conservative normalized URL, the same Belem numeric node/print identity, or a verified Wikipedia page ID in the preserved golden test split. Page versions/extractions can have very different content. |
| `near_match` | Strong literal character/token similarity, containment, partial passages or reordered-word evidence. A candidate, not proven equivalent content. |
| `weak_match` | Broader URL-alias evidence or weaker literal text overlap. Document identity is not confirmed. |
| `not_found` | No counterpart was retained by the configured retrieval methods among nonquarantined records. One text is null; `mapping_direction` indicates which side exists. This does not prove absolute absence. |

Train counts:

| Match label | Alignment rows |
|---|---:|
| `near_match` | 18,730 |
| `same_page` | 1,499,575 |
| `not_found` | 3,885,489 |
| `weak_match` | 49,983 |
| `exact_match` | 142,520 |

## Matching procedure and limits

The procedure below describes **train**. **Test** preserves the historical golden matching results, including 24 `same_page` links established using frozen Wikipedia page-ID evidence. Those page-ID lookups are not rerun for train. Existing test texts, match labels and annotations remain unchanged.

1. Index all scoped FineWeb records by canonical text hash, URL aliases and rare literal words. Unicode normalization is NFKC with case folding, HTML unescaping and word/number tokenization.
2. Render the original crawl-res Markdown to visible text for matching. Original text fields remain **full and unmodified**.
3. Retrieve global exact-text matches and URL candidates. When neither exists, retrieve candidates sharing at least 2 rare words. The index retains the 4 longest qualifying words per FineWeb record, at least 8 characters long, appearing in at most 3 indexed records; queries use up to 16 long words.
4. Retain all qualifying retrieved pairs, not just one preferred pair. Near checks use at least 0.85 character/compact similarity and 0.75 token-multiset Dice; reordered checks use 0.95 Dice. Partial checks require substantial literal containment or high reference coverage plus surviving passages. Weak lexical candidates require at least 0.50 character/compact similarity and 0.40 reference-token coverage; broader URL aliases can independently retain weak candidates.
5. Retain unmatched records from both sides, with the missing side null. Complete source-record coverage is accounted for by train plus quarantine. **Candidate retrieval is approximate, not an exhaustive Cartesian comparison or a guarantee that all true counterparts were found.** No embeddings or semantic similarity are used.

Conservative URL equality folds HTTP/HTTPS, default ports and certain encodings while preserving meaningful path/query distinctions. Broader retrieval aliases additionally normalize `www`, tracking parameters, query order, path case, Wikipedia mobile/title forms and wrapped target URLs. Broader aliases alone do not prove same-page content. Belem `/node/ID`, `/print/ID` and `/printpdf/ID` share a numeric retrieval/deduplication identity.

Metrics may be null when they were not computed for metadata-only links. For lexical comparisons, metrics below a retrieval cutoff are null rather than falsely reported as zero; `similarity_censored_below` records the cutoff. Metrics are lexical measurements, not semantic confidence probabilities.

## Golden exclusion and split isolation

Original golden texts, known source/candidate variants, native IDs and URL aliases form a literal exclusion guard. Direct text/URL/ID matches, compact hashes, partial copies and sufficient rare character passages are protected. Quarantine is then propagated across shared IDs, normalized URLs and exact/compact text hashes across both sources until stable.

**23,328 crawl-res records** and **53,240 FineWeb records** are withheld from train as golden-related components. These are source-record counts, not additional labeled test rows; the test split remains exactly 1,557 rows. Literal leakage screening is approximate and cannot prove the absence of every transformed copy.

## Columns and coverage

`fineweb_text` and `crawl_res_text` contain full source text (golden original annotated text in test). URLs and native IDs are retained in `fineweb_id`, `crawl_res_id`, `fineweb_urls` and `crawl_res_url`. `reference_id` identifies golden references and is null for ordinary train records. Legacy golden annotation/merge/agreement columns remain available.

`mapping_direction` is `paired`, `crawl_only`, `fineweb_only` in train, and `golden` in test. `fineweb_metadata_json` and `crawl_res_metadata_json` preserve source metadata for train records. `crawl_res_locator` and `fineweb_source_matches` identify source parquet rows. A short or empty source extraction is retained as stored, not reconstructed or truncated.

Train represents **4,242,258 distinct crawl-res source records** and **1,868,133 distinct FineWeb source records**. Distinct source counts differ from alignment-row counts because candidate relations can be one-to-many. All uploaded shard byte hashes, row counts, source coverage totals and preservation of original golden values were checked before publishing.

Only the main train/test Parquet shards and this description are published. Local export shards are deleted after remote hash verification. Code and aggregate audit reports are maintained in the project workspace.

## Golden-test label statistics

The following distributions describe **test only**; train has no educational annotations.

## Educational-label representation by match outcome

This analysis uses all **1,557 golden rows**, counted once each. Groups: **151 exact**, **1,346 non-exact mapped**, and **60 unmatched**. Non-exact mapped excludes unmatched rows.

Each cell gives the label count and its percentage within that column’s group. For non-exact and unmatched groups, the final number is the **representation ratio**: label share in that group divided by its share in the full golden dataset. **Above 1× means overrepresented; below 1× means underrepresented.** The comparison baseline is the full golden set, not the much smaller exact-match subset.

Human disagreement rows are shown as a separate non-class category, so every group uses its full row count as denominator. Model tables use the existing labels assigned to the golden text; transferred labels are not additional independent annotations.

### Human

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 569 (36.5%) | 72 (47.7%) | 470 (34.9%); 0.96× | 27 (45.0%); 1.23× |
| Minimal | 340 (21.8%) | 37 (24.5%) | 292 (21.7%); 0.99× | 11 (18.3%); 0.84× |
| Basic | 526 (33.8%) | 28 (18.5%) | 490 (36.4%); 1.08× | 8 (13.3%); 0.39× |
| Good | 60 (3.9%) | 8 (5.3%) | 52 (3.9%); 1.00× | 0 (0.0%); 0.00× |
| Excellent | 20 (1.3%) | 1 (0.7%) | 19 (1.4%); 1.10× | 0 (0.0%); 0.00× |
| Problematic Content | 39 (2.5%) | 5 (3.3%) | 21 (1.6%); 0.62× | 13 (21.7%); 8.65× |
| No single human label (disagreement) | 3 (0.2%) | 0 (0.0%) | 2 (0.1%); 0.77× | 1 (1.7%); 8.65× |

### Qwen3.8-27B

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 387 (24.9%) | 57 (37.7%) | 309 (23.0%); 0.92× | 21 (35.0%); 1.41× |
| Minimal | 469 (30.1%) | 54 (35.8%) | 402 (29.9%); 0.99× | 13 (21.7%); 0.72× |
| Basic | 511 (32.8%) | 22 (14.6%) | 478 (35.5%); 1.08× | 11 (18.3%); 0.56× |
| Good | 166 (10.7%) | 15 (9.9%) | 150 (11.1%); 1.05× | 1 (1.7%); 0.16× |
| Excellent | 2 (0.1%) | 0 (0.0%) | 2 (0.1%); 1.16× | 0 (0.0%); 0.00× |
| Problematic Content | 22 (1.4%) | 3 (2.0%) | 5 (0.4%); 0.26× | 14 (23.3%); 16.51× |

### Muse Spark Open

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 641 (41.2%) | 84 (55.6%) | 529 (39.3%); 0.95× | 28 (46.7%); 1.13× |
| Minimal | 217 (13.9%) | 27 (17.9%) | 187 (13.9%); 1.00× | 3 (5.0%); 0.36× |
| Basic | 387 (24.9%) | 16 (10.6%) | 359 (26.7%); 1.07× | 12 (20.0%); 0.80× |
| Good | 277 (17.8%) | 21 (13.9%) | 255 (18.9%); 1.06× | 1 (1.7%); 0.09× |
| Excellent | 14 (0.9%) | 0 (0.0%) | 14 (1.0%); 1.16× | 0 (0.0%); 0.00× |
| Problematic Content | 21 (1.3%) | 3 (2.0%) | 2 (0.1%); 0.11× | 16 (26.7%); 19.77× |

These are descriptive distributions, not significance tests or evidence that educational value causes a matching outcome. Rare classes and the 60-row unmatched group can have large ratios based on only a few documents; inspect the counts alongside ratios.

The tables above show original educational classes. Both merged-class label schemes remain available as columns in the main dataset.
