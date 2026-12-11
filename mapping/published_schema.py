"""User-selected public alignment schema and dataset description."""
DESCRIPTIONS = {
    'fineweb_id': 'FineWeb document ID; nullable when the FineWeb side is missing.',
    'fineweb_text': 'Full FineWeb plain text; original annotated text for golden test documents.',
    'fineweb_urls': 'List of URLs associated with the FineWeb text.',
    'upstream_fineweb_id': 'Recovered upstream FineWeb ID; duplicates fineweb_id in train.',
    'upstream_fineweb_url': 'Recovered upstream FineWeb URL.',
    'crawl_res_id': 'Original crawl-res document ID.',
    'crawl_res_url': 'Original crawl-res URL.',
    'crawl_res_text': 'Full original crawl-res Markdown.',
    'match_label': 'exact_match, same_page, near_match, weak_match, or not_found.',
    'mapping_direction': 'paired, crawl_only, or fineweb_only in train; golden in test.',
}


def public_columns(policy, split='train'):
    columns = list(policy['public_columns'])
    if split == 'test':
        columns += policy.get('test_additional_columns', [])
    if not columns or len(columns) != len(set(columns)):
        raise ValueError('public_columns must be nonempty and contain distinct field names')
    return columns


def golden_statistics(table):
    fields = ['match_label'] + [prefix + '_educational_value' + suffix
        for prefix in ['human','qwen','muse']
        for suffix in ['', '_three_classes', '_four_classes']]
    if not set(fields).issubset(table.column_names):
        return ''
    from label_representation import calculate, render
    report = render(calculate(table.select(fields).to_pylist()))
    report = report.replace('columns in the main dataset', 'columns in the test configuration')
    return '\n## Golden-test label statistics\n\nThese distributions describe **test only**.\n\n' + report + '\n'


def make_card(summary, manifest, previous_revision=None):
    p = manifest['policy']; repos = manifest['repositories']; q = summary['quarantine']
    columns = public_columns(p)
    test_columns = public_columns(p, 'test')
    fields = '\n'.join(f'| `{name}` | {DESCRIPTIONS.get(name, "Retained source field.")} |' for name in columns)
    rows = []
    for label in ['exact_match', 'same_page', 'near_match', 'weak_match', 'not_found']:
        train = summary['match_labels'].get(label, 0)
        test = summary['test_match_labels'].get(label, 0)
        rows.append(f'| `{label}` | {train:,} | {100*train/summary["train_rows"]:.2f}% | {test:,} | {100*test/summary["test_rows"]:.2f}% |')
    counts = '\n'.join(rows)
    label_fields = '\n'.join(f'- `{name}`' for name in test_columns if name not in columns)
    history = (f'\nThe selected columns retain their values, row order, and split membership from '
               f'[the preceding full-schema snapshot](https://huggingface.co/datasets/{p["repo_id"]}/tree/{previous_revision}). '
               'The test annotations are preserved; historical versions also contain the removed diagnostic fields.\n'
               if previous_revision else
               '\nTrain uses the selected alignment schema; test additionally retains educational annotations.\n')
    return f'''---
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

This alignment inventory contains **{summary['train_rows']:,} train rows with {len(columns)} columns** and **{summary['test_rows']:,} golden test rows with {len(test_columns)} columns**.
{history}
## Columns

| Column | Description |
|---|---|
{fields}

Test also retains these human, Qwen and Muse annotation/provenance fields:

{label_fields}

`*_educational_value` is the original six-class consensus, null if the saved labels disagree. `*_labels` contains standardized labels and `*_raw_labels` their original formatting. The three-class merge is None–Minimal / Basic–Good–Excellent / Problematic Content. The four-class merge is None / Minimal–Basic / Good–Excellent / Problematic Content. Human annotator IDs and exact model names are preserved.

The different schemas use separate HF configurations: **train** (default, split `train`) and **test** (split `test`). Both are viewable in the same repository by selecting the configuration.

```python
from datasets import load_dataset
train = load_dataset("{p['repo_id']}", "train", split="train", streaming=True)
test = load_dataset("{p['repo_id']}", "test", split="test", streaming=True)
```

Both text fields are **full and unmodified**. A missing counterpart has null fields or an empty URL list. Source IDs can repeat across rows because matching can be one-to-many.

## Splits and source scope

- **test** contains the original 1,557 golden documents, existing mapping results, and unchanged human/Qwen/Muse labels.
- **train** contains candidate pairs and unmatched records from either source after golden-related exclusion.

Sources: all **{q['source_crawl_records']:,}** records from [yasalma/crawl-res](https://huggingface.co/datasets/yasalma/crawl-res) at `{repos['crawl']['revision']}`, and **{q['source_fineweb_records']:,}** scoped Tatar-Cyrillic records from [FineWeb-2](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) at `{repos['fineweb']['revision']}`: retained train, retained test, and removed train. This is the Tatar-Cyrillic scope, not multilingual FineWeb. Published test membership is defined by the golden set independently of upstream partitions.

Train represents **{summary['train_crawl_records']:,} crawl-res source records** and **{summary['train_fineweb_records']:,} FineWeb source records**. Distinct source counts differ from pair counts.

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
{counts}
| Total | {summary['train_rows']:,} | 100% | {summary['test_rows']:,} | 100% |

Distinct source coverage in train: **{summary['train_paired_crawl_records']:,} / {summary['train_crawl_records']:,} crawl-res records** have a retained counterpart ({100*summary['train_paired_crawl_records']/summary['train_crawl_records']:.2f}%), and **{summary['train_paired_fineweb_records']:,} / {summary['train_fineweb_records']:,} FineWeb records** have a retained counterpart ({100*summary['train_paired_fineweb_records']/summary['train_fineweb_records']:.2f}%). These are retrieval results, not proof that other counterparts do not exist.

`mapping_direction` is `paired` for candidate pairs, `crawl_only` for crawl-res records without a retained FineWeb counterpart, and `fineweb_only` for FineWeb records without a retained crawl-res counterpart. It is `golden` throughout test, including golden rows without a crawl-res candidate.

## Matching policy

This procedure describes train. Test preserves historical golden results, including 24 `same_page` links established using frozen Wikipedia page-ID evidence. Those lookups are not rerun for train.

1. Index scoped FineWeb records by canonical text hash, URL aliases, and rare literal words. Canonicalization uses Unicode NFKC, case folding, HTML unescaping, and word/number tokenization.
2. Render crawl-res Markdown into visible text for comparison while retaining original texts for export.
3. Retrieve global exact-text matches and URL candidates. When neither exists, retrieve candidates sharing at least {p['rare_word_min_shared']} rare words. Index up to {p['rare_words_per_fineweb_record']} longest qualifying words per FineWeb record, at least {p['rare_word_min_chars']} characters long, appearing in at most {p['rare_word_max_reference_frequency']} indexed records. Queries use up to {p['rare_words_per_crawl_record']} long words.
4. Retain all qualifying retrieved candidates. Near checks require at least {p['near_character_similarity']} character/compact similarity and {p['near_token_dice']} token-multiset Dice; reordered checks use {p['reordered_token_dice']} Dice. Partial checks require substantial literal containment or reference coverage of at least {p['partial_reference_coverage']} plus surviving passages. Weak lexical candidates require at least {p['weak_character_similarity']} character/compact similarity and {p['weak_reference_coverage']} reference-token coverage. Broader URL aliases can independently retain weak candidates.
5. Keep unmatched records from both sources. Retrieval is approximate, not an exhaustive Cartesian comparison or a guarantee that every true counterpart was found. **No embeddings or semantic similarity are used.**

Conservative URL equality folds HTTP/HTTPS, default ports, and certain encodings while preserving meaningful path/query distinctions. Broader aliases additionally normalize www, tracking parameters, query order, path case, Wikipedia mobile/title forms, and wrapped target URLs. Broader aliases alone do not prove same-page content. Belem node/print/printpdf numeric identities are linked.

## Golden exclusion

Original golden texts, known candidate variants, native IDs, and URL aliases form a literal exclusion guard. It covers direct ID/URL/text matches, compact hashes, partial copies, and sufficient rare character passages. Exclusions propagate across shared IDs, normalized URLs, and exact/compact hashes until stable.

**{q['crawl_records']:,} crawl-res records** and **{q['fineweb_records']:,} FineWeb records** are withheld as golden-related components. These are source-record counts, not extra labeled test rows. Screening is approximate and cannot prove the absence of every transformed copy. The golden set has already informed model/prompt selection; it is not a previously unused final benchmark.

Only the selected train/test Parquet data and this description are published. Code and aggregate audit reports are maintained in the project workspace.
''' + summary.get('golden_label_statistics_markdown', '')
