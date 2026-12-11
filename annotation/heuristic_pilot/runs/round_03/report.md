# Heuristic pilot: round 3

Coverage: **100/100**. Model: `Qwen/Qwen3.8-27B`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 20 | 0 | 5 | 3 | 12 | 0 | 0 |
| high_expanded | 20 | 0 | 12 | 4 | 0 | 0 | 4 |
| none | 40 | 20 | 16 | 3 | 1 | 0 | 0 |
| uncertain | 10 | 2 | 6 | 2 | 0 | 0 | 0 |
| random_control | 10 | 1 | 7 | 1 | 1 | 0 | 0 |

| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |
|---|---|---:|---|
| high_original | 12/20 = 60.0% (38.7%–78.1%) | 15/20 = 75.0% | 0/20 = 0.0% (0.0%–16.1%) |
| high_expanded | 0/20 = 0.0% (0.0%–16.1%) | 4/20 = 20.0% | 0/20 = 0.0% (0.0%–16.1%) |
| none | 1/40 = 2.5% (0.4%–12.9%) | 4/40 = 10.0% | 20/40 = 50.0% (35.2%–64.8%) |
| uncertain | 0/10 = 0.0% (0.0%–27.8%) | 2/10 = 20.0% | 2/10 = 20.0% (5.7%–51.0%) |
| random_control | 1/10 = 10.0% (1.8%–40.4%) | 2/10 = 20.0% | 1/10 = 10.0% (1.8%–40.4%) |

High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.
- Weighted high pool, good_excellent: **14.4%**.
- Weighted high pool, basic_or_higher: **33.2%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 0 | 5 | 15 |
| high_expanded | 4 | 12 | 4 |
| none | 0 | 36 | 4 |
| uncertain | 0 | 8 | 2 |
| random_control | 0 | 8 | 2 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 8 | 12 | 0 |
| high_expanded | 0 | 16 | 0 | 4 |
| none | 20 | 19 | 1 | 0 |
| uncertain | 2 | 8 | 0 | 0 |
| random_control | 1 | 8 | 1 | 0 |

## Interpretation and limitations

Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.

Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.

The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.

Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.

Token usage (provider-reported; successful and failed attempts retained by the request helper): `{"completion_tokens": 90785, "prompt_tokens": 331812, "total_tokens": 422597, "reasoning_tokens": 81915, "prompt_cache_hit_tokens": 136576, "prompt_cache_miss_tokens": 195236}`.

## Selected metadata

- high_original: lengths {'long': 19, 'medium': 1}; top domains [('azatliq.org', 5), ('kazanutlary.ru', 3), ('intertat.tatar', 2), ('kpfu.ru', 1), ('sarmanyaq.ucoz.ru', 1)].
- high_expanded: lengths {'long': 18, 'medium': 2}; top domains [('azatliq.org', 4), ('kzn.ru', 2), ('kt.tatar.ru', 1), ('nkamsk-rt.ru', 1), ('avangard-t-kushn.ru', 1)].
- none: lengths {'short': 22, 'long': 14, 'medium': 4}; top domains [('aznakaevo-rt.ru', 6), ('tatar-inform.tatar', 4), ('nashcheremshan.ru', 4), ('metshin.ru', 2), ('shahrikazan.ru', 2)].
- uncertain: lengths {'medium': 4, 'long': 2, 'short': 4}; top domains [('tatar-congress.org', 2), ('za.kzn.ru', 1), ('shahrikazan.ru', 1), ('giylem.tatar', 1), ('izgenur.tatar', 1)].
- random_control: lengths {'medium': 2, 'short': 3, 'long': 5}; top domains [('azatliq.org', 3), ('vatantat.ru', 1), ('tatar-inform.tatar', 1), ('aznakaevo-rt.ru', 1), ('sov.kazantrud.ru', 1)].
