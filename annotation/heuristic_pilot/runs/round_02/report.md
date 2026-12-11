# Heuristic pilot: round 2

Coverage: **100/100**. Model: `Qwen/Qwen3.8-27B`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 20 | 0 | 10 | 2 | 8 | 0 | 0 |
| high_expanded | 20 | 4 | 10 | 3 | 1 | 0 | 2 |
| none | 40 | 25 | 12 | 1 | 0 | 0 | 2 |
| uncertain | 10 | 3 | 4 | 0 | 1 | 0 | 2 |
| random_control | 10 | 3 | 5 | 0 | 2 | 0 | 0 |

| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |
|---|---|---:|---|
| high_original | 8/20 = 40.0% (21.9%–61.3%) | 10/20 = 50.0% | 0/20 = 0.0% (0.0%–16.1%) |
| high_expanded | 1/20 = 5.0% (0.9%–23.6%) | 4/20 = 20.0% | 4/20 = 20.0% (8.1%–41.6%) |
| none | 0/40 = 0.0% (0.0%–8.8%) | 1/40 = 2.5% | 25/40 = 62.5% (47.0%–75.8%) |
| uncertain | 1/10 = 10.0% (1.8%–40.4%) | 1/10 = 10.0% | 3/10 = 30.0% (10.8%–60.3%) |
| random_control | 2/10 = 20.0% (5.7%–51.0%) | 2/10 = 20.0% | 3/10 = 30.0% (10.8%–60.3%) |

High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.
- Weighted high pool, good_excellent: **13.4%**.
- Weighted high pool, basic_or_higher: **27.2%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 0 | 10 | 10 |
| high_expanded | 2 | 14 | 4 |
| none | 2 | 37 | 1 |
| uncertain | 2 | 7 | 1 |
| random_control | 0 | 8 | 2 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 12 | 8 | 0 |
| high_expanded | 4 | 13 | 1 | 2 |
| none | 25 | 13 | 0 | 2 |
| uncertain | 3 | 4 | 1 | 2 |
| random_control | 3 | 5 | 2 | 0 |

## Interpretation and limitations

Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.

Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.

The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.

Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.

Token usage (provider-reported; successful and failed attempts retained by the request helper): `{"completion_tokens": 89327, "prompt_tokens": 355840, "total_tokens": 445167, "reasoning_tokens": 80963, "prompt_cache_hit_tokens": 128128, "prompt_cache_miss_tokens": 227712}`.

## Selected metadata

- high_original: lengths {'long': 20}; top domains [('azatliq.org', 6), ('kpfu.ru', 3), ('intertat.tatar', 2), ('kazanutlary.ru', 2), ('infourok.ru', 2)].
- high_expanded: lengths {'medium': 5, 'long': 15}; top domains [('azatliq.org', 7), ('intertat.tatar', 2), ('tatar-inform.tatar', 2), ('igenche.ru', 1), ('nyiz.ecfs.downloadmoney.science', 1)].
- none: lengths {'medium': 12, 'long': 7, 'short': 21}; top domains [('aznakaevo-rt.ru', 6), ('tukai-rt.ru', 3), ('erlar.ru', 3), ('kiziltan.ru', 3), ('nashcheremshan.ru', 3)].
- uncertain: lengths {'medium': 2, 'short': 3, 'long': 5}; top domains [('(missing)', 2), ('packagingch.com', 1), ('tatar-inform.tatar', 1), ('tatar-congress.org', 1), ('intertat.tatar', 1)].
- random_control: lengths {'short': 4, 'long': 4, 'medium': 2}; top domains [('azatliq.org', 4), ('baltachtan.ru', 1), ('chistopol-rt.ru', 1), ('vatantat.ru', 1), ('omet-rb.com', 1)].
