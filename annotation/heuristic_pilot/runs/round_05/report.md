# Heuristic pilot: round 5

Coverage: **100/100**. Model: `Qwen/Qwen3.8-27B`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 20 | 0 | 8 | 6 | 4 | 1 | 1 |
| high_expanded | 20 | 2 | 13 | 3 | 2 | 0 | 0 |
| none | 40 | 23 | 15 | 2 | 0 | 0 | 0 |
| uncertain | 10 | 1 | 7 | 2 | 0 | 0 | 0 |
| random_control | 10 | 5 | 2 | 1 | 1 | 0 | 1 |

| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |
|---|---|---:|---|
| high_original | 5/20 = 25.0% (11.2%–46.9%) | 11/20 = 55.0% | 0/20 = 0.0% (0.0%–16.1%) |
| high_expanded | 2/20 = 10.0% (2.8%–30.1%) | 5/20 = 25.0% | 2/20 = 10.0% (2.8%–30.1%) |
| none | 0/40 = 0.0% (0.0%–8.8%) | 2/40 = 5.0% | 23/40 = 57.5% (42.2%–71.5%) |
| uncertain | 0/10 = 0.0% (0.0%–27.8%) | 2/10 = 20.0% | 1/10 = 10.0% (1.8%–40.4%) |
| random_control | 1/10 = 10.0% (1.8%–40.4%) | 2/10 = 20.0% | 5/10 = 50.0% (23.7%–76.3%) |

High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.
- Weighted high pool, good_excellent: **13.6%**.
- Weighted high pool, basic_or_higher: **32.2%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 1 | 8 | 11 |
| high_expanded | 0 | 15 | 5 |
| none | 0 | 38 | 2 |
| uncertain | 0 | 8 | 2 |
| random_control | 1 | 7 | 2 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 14 | 5 | 1 |
| high_expanded | 2 | 16 | 2 | 0 |
| none | 23 | 17 | 0 | 0 |
| uncertain | 1 | 9 | 0 | 0 |
| random_control | 5 | 3 | 1 | 1 |

## Interpretation and limitations

Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.

Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.

The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.

Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.

Token usage (provider-reported; successful and failed attempts retained by the request helper): `{"completion_tokens": 79285, "prompt_tokens": 320384, "total_tokens": 399669, "reasoning_tokens": 70587, "prompt_cache_hit_tokens": 139392, "prompt_cache_miss_tokens": 180992}`.

## Selected metadata

- high_original: lengths {'long': 15, 'medium': 5}; top domains [('tt.wikipedia.org', 4), ('kazanutlary.ru', 4), ('azatliq.org', 3), ('giylem.tatar', 2), ('kiziltan.ru', 2)].
- high_expanded: lengths {'long': 17, 'medium': 3}; top domains [('azatliq.org', 9), ('tatar-inform.tatar', 2), ('darelfonyn.kpfu.ru', 1), ('baltachtan.ru', 1), ('nurlat-tat.ru', 1)].
- none: lengths {'short': 23, 'long': 10, 'medium': 7}; top domains [('aznakaevo-rt.ru', 9), ('nashcheremshan.ru', 5), ('erlar.ru', 4), ('tatar-inform.tatar', 3), ('tatar-congress.org', 3)].
- uncertain: lengths {'short': 4, 'medium': 2, 'long': 4}; top domains [('tatar-congress.org', 2), ('kiziltan.ru', 2), ('sptatar.com', 1), ('baltasi.ru', 1), ('tatar-inform.tatar', 1)].
- random_control: lengths {'long': 5, 'medium': 2, 'short': 3}; top domains [('azatliq.org', 2), ('kamatani.ru', 1), ('algaburaevo.ru', 1), ('kiziltan.ru', 1), ('tatar-inform.tatar', 1)].
