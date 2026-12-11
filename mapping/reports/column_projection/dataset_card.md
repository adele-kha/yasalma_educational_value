---
viewer: true
language:
- tt
task_categories:
- text-classification
configs:
- config_name: train
  default: true
  data_files:
  - split: train
    path: data/train/*.parquet
- config_name: test
  data_files:
  - split: test
    path: data/test/*.parquet
---

# Tatar FineWeb ↔ crawl-res mapping

This alignment inventory contains **5,596,297 train rows with 10 columns** and **1,557 golden test rows with 28 columns**.

The selected columns retain their values, row order, and split membership from [the preceding full-schema snapshot](https://huggingface.co/datasets/yasalma/mapped-crawlres-fineweb/tree/20bddcdcd0b1e5286d2ccf0645ecc8c9d9da1c60). The test annotations are preserved; historical versions also contain the removed diagnostic fields.

## Columns

| Column | Description |
|---|---|
| `fineweb_id` | FineWeb document ID; nullable when the FineWeb side is missing. |
| `fineweb_text` | Full FineWeb plain text; original annotated text for golden test documents. |
| `fineweb_urls` | List of URLs associated with the FineWeb text. |
| `upstream_fineweb_id` | Recovered upstream FineWeb ID; duplicates fineweb_id in train. |
| `upstream_fineweb_url` | Recovered upstream FineWeb URL. |
| `crawl_res_id` | Original crawl-res document ID. |
| `crawl_res_url` | Original crawl-res URL. |
| `crawl_res_text` | Full original crawl-res Markdown. |
| `match_label` | exact_match, same_page, near_match, weak_match, or not_found. |
| `mapping_direction` | paired, crawl_only, or fineweb_only in train; golden in test. |

Test also retains these human, Qwen and Muse annotation/provenance fields:

- `human_educational_value`
- `human_educational_value_labels`
- `human_educational_value_raw_labels`
- `human_educational_value_three_classes`
- `human_educational_value_four_classes`
- `human_annotator_ids`
- `qwen_educational_value`
- `qwen_educational_value_labels`
- `qwen_educational_value_raw_labels`
- `qwen_educational_value_three_classes`
- `qwen_educational_value_four_classes`
- `qwen_model`
- `muse_educational_value`
- `muse_educational_value_labels`
- `muse_educational_value_raw_labels`
- `muse_educational_value_three_classes`
- `muse_educational_value_four_classes`
- `muse_model`

`*_educational_value` is the original six-class consensus, null if the saved labels disagree. `*_labels` contains standardized labels and `*_raw_labels` their original formatting. The three-class merge is None–Minimal / Basic–Good–Excellent / Problematic Content. The four-class merge is None / Minimal–Basic / Good–Excellent / Problematic Content. Human annotator IDs and exact model names are preserved.

The different schemas use separate HF configurations: **train** (default, split `train`) and **test** (split `test`). Both are viewable in the same repository by selecting the configuration.

```python
from datasets import load_dataset
train = load_dataset("yasalma/mapped-crawlres-fineweb", "train", split="train", streaming=True)
test = load_dataset("yasalma/mapped-crawlres-fineweb", "test", split="test", streaming=True)
```

Both text fields are **full and unmodified**. A missing counterpart has null fields or an empty URL list. Source IDs can repeat across rows because matching can be one-to-many.

## Splits and source scope

- **test** contains the original 1,557 golden documents, existing mapping results, and unchanged human/Qwen/Muse labels.
- **train** contains candidate pairs and unmatched records from either source after golden-related exclusion.

Sources: all **4,265,586** records from [yasalma/crawl-res](https://huggingface.co/datasets/yasalma/crawl-res) at `dc8f0d22c2287e5f8214b26992d87a176aa454a4`, and **1,921,373** scoped Tatar-Cyrillic records from [FineWeb-2](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) at `af9c13333eb981300149d5ca60a8e9d659b276b9`: retained train, retained test, and removed train. This is the Tatar-Cyrillic scope, not multilingual FineWeb. Published test membership is defined by the golden set independently of upstream partitions.

Train represents **4,242,258 crawl-res source records** and **1,868,133 FineWeb source records**. Distinct source counts differ from pair counts.

## Match-label legend

| Label | Meaning |
|---|---|
| `exact_match` | Equal normalized visible word/number sequences; casing, punctuation, whitespace and Unicode presentation may differ. |
| `same_page` | Same conservative normalized URL, Belem numeric node/print identity, or verified Wikipedia page-ID evidence in the preserved golden test. Different versions/extractions can have different content. |
| `near_match` | Strong literal character/token similarity, containment, partial passages or reordered-word evidence; a candidate rather than proven equivalent content. |
| `weak_match` | Broader URL-alias evidence or weaker literal text overlap; document identity is unconfirmed. |
| `not_found` | No counterpart retained by the configured retrieval among nonquarantined records. This does not prove absolute absence. |

## Match statistics

Counts refer to mapping rows. Percentages use each split's row count; one-to-many mappings mean these are not distinct-document percentages.

| Match label | Train rows | Train share | Test rows | Test share |
|---|---:|---:|---:|---:|
| `exact_match` | 142,520 | 2.55% | 151 | 9.70% |
| `same_page` | 1,499,575 | 26.80% | 1,073 | 68.91% |
| `near_match` | 18,730 | 0.33% | 226 | 14.52% |
| `weak_match` | 49,983 | 0.89% | 47 | 3.02% |
| `not_found` | 3,885,489 | 69.43% | 60 | 3.85% |
| Total | 5,596,297 | 100% | 1,557 | 100% |

Distinct source coverage in train: **1,098,450 / 4,242,258 crawl-res records** have a retained counterpart (25.89%), and **1,126,452 / 1,868,133 FineWeb records** have a retained counterpart (60.30%). These are retrieval results, not proof that other counterparts do not exist.

`mapping_direction` is `paired` for candidate pairs, `crawl_only` for crawl-res records without a retained FineWeb counterpart, and `fineweb_only` for FineWeb records without a retained crawl-res counterpart. It is `golden` throughout test, including golden rows without a crawl-res candidate.

## Matching policy

This procedure describes train. Test preserves historical golden results, including 24 `same_page` links established using frozen Wikipedia page-ID evidence. Those lookups are not rerun for train.

1. Index scoped FineWeb records by canonical text hash, URL aliases, and rare literal words. Canonicalization uses Unicode NFKC, case folding, HTML unescaping, and word/number tokenization.
2. Render crawl-res Markdown into visible text for comparison while retaining original texts for export.
3. Retrieve global exact-text matches and URL candidates. When neither exists, retrieve candidates sharing at least 2 rare words. Index up to 4 longest qualifying words per FineWeb record, at least 8 characters long, appearing in at most 3 indexed records. Queries use up to 16 long words.
4. Retain all qualifying retrieved candidates. Near checks require at least 0.85 character/compact similarity and 0.75 token-multiset Dice; reordered checks use 0.95 Dice. Partial checks require substantial literal containment or reference coverage of at least 0.95 plus surviving passages. Weak lexical candidates require at least 0.5 character/compact similarity and 0.4 reference-token coverage. Broader URL aliases can independently retain weak candidates.
5. Keep unmatched records from both sources. Retrieval is approximate, not an exhaustive Cartesian comparison or a guarantee that every true counterpart was found. **No embeddings or semantic similarity are used.**

Conservative URL equality folds HTTP/HTTPS, default ports, and certain encodings while preserving meaningful path/query distinctions. Broader aliases additionally normalize www, tracking parameters, query order, path case, Wikipedia mobile/title forms, and wrapped target URLs. Broader aliases alone do not prove same-page content. Belem node/print/printpdf numeric identities are linked.

## Golden exclusion

Original golden texts, known candidate variants, native IDs, and URL aliases form a literal exclusion guard. It covers direct ID/URL/text matches, compact hashes, partial copies, and sufficient rare character passages. Exclusions propagate across shared IDs, normalized URLs, and exact/compact hashes until stable.

**23,328 crawl-res records** and **53,240 FineWeb records** are withheld as golden-related components. These are source-record counts, not extra labeled test rows. Screening is approximate and cannot prove the absence of every transformed copy. The golden set has already informed model/prompt selection; it is not a previously unused final benchmark.

Only the selected train/test Parquet data and this description are published. Code and aggregate audit reports are maintained in the project workspace.

## Golden-test label statistics

These distributions describe **test only**.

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

The tables above show original educational classes. Both merged-class label schemes remain available as columns in the test configuration.
