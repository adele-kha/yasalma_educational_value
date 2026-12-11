# Heuristic annotation pilot

Check whether the exact-only 10k sample's high and none pools enrich the intended
educational labels, using the completed Qwen3.8-27B human-inspired setup. This
measures agreement with Qwen, not accuracy against humans.

Run the first round (or resume its incomplete requests):

```sh
uv run --env-file .env python annotation/heuristic_pilot/run.py
```

The frozen source is `yasalma/crawl-res-llm-annotation-10k-subset` at revision
`47d4bfdd6a6e88b922b0c873e8f410e03bb28957`. Allocation: 20 original high,
20 expanded high, 40 none, 10 uncertain, 10 random controls. No selection by
inspection or extra domain/length balancing is applied. Metadata distributions
are reported descriptively. Configuration is in `config.json`.

Only full FineWeb plain text is inserted into the unchanged human-inspired
prompt. No URL, sampling group, score, tier, or matched keyword is passed to
Qwen. Temperature is zero; response budget is 4,096 tokens. Provider model
availability is checked before inference, with no automatic model substitution.

Primary outcomes are Good/Excellent among high candidates and None among none
candidates. Basic+ and None/Minimal are secondary outcomes. Original versus
expanded high tiers are reported separately; their overall high-pool point
estimate is weighted by population sizes 962 and 3,038. Marginal 95% Wilson
intervals show the uncertainty of each small group. Both earlier class merges
are derived from the six original labels without further inference. There is
no human ground truth or predeclared numerical pass threshold for this pilot.

`runs/round_01/` contains the frozen manifest, prompt snapshot, model catalog,
resumable response checkpoint, text-free comparisons, aggregate report, and a
human review queue. Review candidates include a label-independent random ten
plus major high-to-None/Problematic and none-to-Good/Excellent disagreements.
Human review is not performed automatically. Full paired pilot texts and their
annotation export are in ignored `data/`; no full 10k data copy is retained.
The script reads Hugging Face through ranged file access rather than downloading
a dataset checkout. No HF dataset is modified by this experiment.

After assessing round 1, run a fresh round explicitly:

```sh
uv run --env-file .env python annotation/heuristic_pilot/run.py --round 2
```

Later rounds retain the configuration and exclude IDs from every recorded prior
round. Round seeds are `seed + round - 1`. Do not edit rules or prompts between
rounds intended to be pooled. A changed setup requires a separate experiment
version. Only round 1 is requested initially; later rounds are not automatic.

Rounds 1–5 are complete: 500 unique texts, with no repeated crawl IDs,
FineWeb IDs or normalized text hashes. Allocation totals: 100 original high,
100 expanded high, 200 none, 50 uncertain and 50 random controls. See the
[500-document report](reports/rounds_01_02_03_04_05/report.md) and
[all 500 labels and reasons](reports/rounds_01_02_03_04_05/comparisons.csv).
The earlier [200-document report](reports/rounds_01_02/report.md) is preserved.
Generate the combined report from
existing predictions without API calls:

```sh
uv run python annotation/heuristic_pilot/summarize_rounds.py --rounds 1 2 3 4 5
```

Stages `--stage sample`, `--stage annotate`, and `--stage report` support
inspection and resumption. Configuration, code, sample and prompt hashes are
checked on resume. Failed calls remain failures and never become None labels.

Tests:

```sh
uv run python -m unittest discover -s annotation/heuristic_pilot -p 'test_*.py'
```
