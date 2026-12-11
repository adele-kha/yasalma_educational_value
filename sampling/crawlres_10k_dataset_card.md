---
viewer: true
language:
- tt
task_categories:
- text-classification
tags:
- educational-value
- annotation
- unannotated
- heuristic-sampling
- tatar
configs:
- config_name: default
  default: true
  data_files:
  - split: train
    path: sample.parquet
---

# crawl-res LLM annotation 10k subset

**10,000 documents sampled exclusively from
[yasalma/crawl-res](https://huggingface.co/datasets/yasalma/crawl-res)** for future
educational-value annotation and classifier training. The `text` column contains
the **full original crawl-res Markdown, untruncated**. Original IDs, URLs, source
metadata and sampling evidence are retained. FineWeb texts are not substituted
into this sample.

**This is an unannotated subset.** No LLMs, embeddings or saved model predictions
were used to select documents. Pool names express heuristic sampling intent;
they are not educational-value labels. The name describes the intended future
LLM-annotation stage, not annotations already present.

The source revision is
[`dc8f0d22c2287e5f8214b26992d87a176aa454a4`](https://huggingface.co/datasets/yasalma/crawl-res/tree/dc8f0d22c2287e5f8214b26992d87a176aa454a4).
All **4,265,586 records across 50 shards** were profiled using streaming batches.
The selection seed is **42**.

## Sampling pools

| `sampling_pool` | Documents | Meaning |
|---|---:|---|
| `high_candidates` | 4,000 | Educational-source or educational-vocabulary signals combined with sufficient unique prose and acceptable link/repetition levels. These may include Basic texts, not just Good/Excellent texts. |
| `none_candidates` | 4,000 | Commercial, short administrative, navigation-heavy or repetitive content signals suggest low educational value. This is not an assigned None label. |
| `uncertain` | 1,000 | Conflicting, suspicious, language-related or otherwise insufficient signals. |
| `random_control` | 1,000 | Selected without educational-score constraints, before targeted pools. Its recorded heuristic eligibility does not determine inclusion in this pool. |

All quotas were filled **without fallback selections**. Targeted selection
balances rule, source and corpus-length strata, with stable random ordering
within strata, rather than selecting only the highest-scoring pages.

## Excluding the golden dataset

The existing **1,557-document human-labeled golden set**, documented in
[yasalma/mapped-crawlres-fineweb](https://huggingface.co/datasets/yasalma/mapped-crawlres-fineweb),
is protected against inclusion. Exclusion covers all golden references, including
those with no recovered crawl-res counterpart, rather than only IDs in an exact
intersection.

The guard includes:

- Original golden texts and known historical/source-text variants.
- Recovered source URLs, known crawl-res candidate IDs and texts, including weak
  mapping candidates excluded conservatively.
- Wikipedia redirects/page IDs and normalized URL variants.
- Exact normalized and whitespace-compacted text hashes, literal partial copies
  and sufficiently overlapping rare character passages.

Exclusions are propagated across records connected by ID, normalized URL,
normalized text hash or compact text hash until stable. This prevents retaining
a differently identified copy of an excluded record. The pre-existing
**FineWeb test-partition guard is additionally reserved**.

In total, **7,996 valid crawl-res records were quarantined** by the combined
golden/known-variant/reserved-test guard. This is not a count of golden documents.
The final sample receives a denser literal-passage check after selection.

These are conservative, approximate lexical exclusion methods. They do not
prove the absence of every transformed or paraphrased copy. No semantic matching
is used.

## URL logic: signals, not automatic labels

Domain and path rules are combined with document-level features. A URL alone is
not treated as an educational label.

### High-value candidate signals

- Educational-domain signals include `giylem.tatar`, `infourok.ru`,
  `educontest.net`, `nsportal.ru` and `multiurok.ru`.
- Wikipedia main-namespace article URLs and `tatarica.org` provide reference-text
  signals. They are included as potential **Basic-or-higher** content, not assumed
  to be Good/Excellent.
- `visit-tatarstan.com`, `tatarile.tatar`, `kpfu.ru`, and subdomains of
  `narod.ru`/`ucoz.ru` are exploratory signals requiring educational vocabulary
  and prose support. Other domains can qualify through stronger content signals.
- Known Wikipedia talk, user, template, portal, category and project namespaces
  are not admitted to the high pool merely because they are on Wikipedia.

High candidates must also contain substantial unique prose, satisfy paragraph
or sentence requirements, and stay below link-density/repetition limits.

### None-value candidate signals

- Path segments such as `/news/`, `/novosti/`, `/yanalyklar/`, `/yaalyklar/`,
  `/announcements/` and `/events/` provide news/announcement signals.
- Contact, login, registration, cart, catalog, privacy, tag/category and comment
  path segments provide administrative/navigation signals.
- News-like paths on `belem.ru`, `darelfonyn.kpfu.ru` and `tatar-inform.tatar`
  receive an additional candidate signal. **Belem and university domains are not
  blanket high-value allowlists.**
- Commercial vocabulary, short administrative text, repeated lines and very
  little distinctive body text provide supporting document-level signals.

### Uncertain URL signals

**`tt.*` outside Wikipedia is routed to uncertainty, not automatically to None.**
The golden-set analysis found that such domains can contain Problematic Content.
Suspicious literal vocabulary and known non-Tatar language metadata likewise
trigger uncertainty. Existing language metadata is used as a flag; no new
language or educational classification model is run. Conflicting strong
high/None signals also route to uncertainty.

### URL normalization, deduplication and caps

- Host normalization removes `www.` and treats HTTP/HTTPS as aliases. Broader
  retrieval aliases decode paths, remove selected tracking parameters, normalize
  query order and recognize wrapped target URLs.
- Wikipedia title encodings, underscores/spaces and mobile URL variants are
  normalized. Known redirect/page-ID metadata supplies extra protected aliases.
- Belem `/node/ID`, `/print/ID` and `/printpdf/ID` share a numeric identity for
  duplicate/exclusion handling.
- Each domain cap group contributes at most **1,000 records (10%)**.
  Wikipedia language hosts share one group, and KPFU subdomains share another.
- Wikipedia contributes **1,000 records in total**, including **140 short
  records (14%)**, below the configured 15% ceiling.

Broader aliases are conservative retrieval/deduplication aids, not proof that
different URL variants contain equivalent text.

## Text features and duplicate handling

Feature computation renders Markdown to visible text, HTML-unescapes, applies
Unicode NFKC and case folding, and normalizes word/number sequences. Original
stored Markdown is not modified by this computation.

The eligible population contains **3,958,110 exact/compact/URL/ID-deduplicated
records**. Length bins use its corpus quantiles: short ≤316 normalized
characters, medium >316 and ≤946, and long >946. These lengths refer to normalized
visible text, not raw Markdown size or token counts.

Boilerplate is estimated from normalized raw Markdown lines 40–800 characters
long, repeated within a domain in at least the larger of five documents or 2%
of that domain's eligible records. Other features include paragraph/sentence
structure, link density, repeated lines, and distinct educational, commercial,
administrative and navigation terms. Scores are rule points, not calibrated
probabilities.

Selected-sample near-duplicates are screened with literal five-word-shingle
Jaccard overlap (threshold 0.90), using a bounded bottom-hash retrieval index.
The final audit uses a wider index; it found no remaining pairs under those
checks. Near-duplicate retrieval remains approximate.

The random control follows a stable random ordering of the deduplicated
population, followed by final leakage and selected-sample near-duplicate
rejection. It is **not a simple random sample over exhaustively resolved global
near-duplicate clusters**. The combined 10k subset is intentionally enriched by
heuristics and should not be treated as representative of crawl-res prevalence.

## Columns

| Columns | Contents |
|---|---|
| `id`, `url`, `text`, `source` | Native crawl-res ID, original URL, full original Markdown and source collection. |
| Original metadata columns | Available title, date, author, description, language metadata and other source fields; missing values remain missing. |
| `sampling_pool` | Requested selection pool from the legend above. |
| `eligible_heuristic_pool` | Heuristic eligibility independently recorded before the pool draw. |
| `sampling_rule`, `sampling_reasons` | Primary rule and all recorded supporting signals. |
| `high_candidate_score`, `none_candidate_score` | Transparent heuristic point scores, not assigned educational values. |
| `domain`, `domain_cap_group` | Normalized host and group used for caps. |
| `normalized_length`, `length_bin` | Normalized visible-text length and corpus-derived bin. |
| `boilerplate_fraction`, `unique_body_chars`, `link_density`, `repeated_line_fraction` | Document-structure estimates. |
| Vocabulary-term columns | Distinct matched educational, commercial and administrative terms. |
| `wikipedia_non_article`, `tatar_character_fraction` | Structural namespace and descriptive character signals. |
| `source_locator`, `normalized_text_sha256`, `sampling_seed` | Pinned parquet-row locator, normalized-text hash and selection seed. |
| `golden_exclusion_checks` | Passed configured ID, URL, text, passage and connected-record checks. |

## Validation and files

All **10,000 exported texts and original metadata** were checked against their
cached source records. Quotas, exact uniqueness, domain/Wikipedia limits and all
configured golden/reserved-test checks passed. No new educational annotations
were generated.

This repository contains only `sample.parquet` and this description. The default
Hugging Face viewer exposes all 10,000 rows in the `train` split. The split name
is organizational: no annotated train/validation/test partition has been made.

Reproducible sampling code and configuration are maintained in
[the project repository](https://github.com/adele-kha/yasalma_educational_value):
`sampling/sample_crawlres.py`, `sampling/crawlres_features.py`, and
`sampling/configs/crawlres_10k.json`.
