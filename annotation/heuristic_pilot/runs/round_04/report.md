# Heuristic pilot: round 4

Coverage: **100/100**. Model: `Qwen/Qwen3.8-27B`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 20 | 0 | 5 | 6 | 9 | 0 | 0 |
| high_expanded | 20 | 1 | 14 | 2 | 3 | 0 | 0 |
| none | 40 | 27 | 8 | 3 | 1 | 0 | 1 |
| uncertain | 10 | 4 | 4 | 1 | 0 | 0 | 1 |
| random_control | 10 | 6 | 3 | 1 | 0 | 0 | 0 |

| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |
|---|---|---:|---|
| high_original | 9/20 = 45.0% (25.8%–65.8%) | 15/20 = 75.0% | 0/20 = 0.0% (0.0%–16.1%) |
| high_expanded | 3/20 = 15.0% (5.2%–36.0%) | 5/20 = 25.0% | 1/20 = 5.0% (0.9%–23.6%) |
| none | 1/40 = 2.5% (0.4%–12.9%) | 4/40 = 10.0% | 27/40 = 67.5% (52.0%–79.9%) |
| uncertain | 0/10 = 0.0% (0.0%–27.8%) | 1/10 = 10.0% | 4/10 = 40.0% (16.8%–68.7%) |
| random_control | 0/10 = 0.0% (0.0%–27.8%) | 1/10 = 10.0% | 6/10 = 60.0% (31.3%–83.2%) |

High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.
- Weighted high pool, good_excellent: **22.2%**.
- Weighted high pool, basic_or_higher: **37.0%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 0 | 5 | 15 |
| high_expanded | 0 | 15 | 5 |
| none | 1 | 35 | 4 |
| uncertain | 1 | 8 | 1 |
| random_control | 0 | 9 | 1 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 11 | 9 | 0 |
| high_expanded | 1 | 16 | 3 | 0 |
| none | 27 | 11 | 1 | 1 |
| uncertain | 4 | 5 | 0 | 1 |
| random_control | 6 | 4 | 0 | 0 |

## Interpretation and limitations

Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.

Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.

The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.

Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.

Token usage (provider-reported; successful and failed attempts retained by the request helper): `{"completion_tokens": 87300, "prompt_tokens": 353869, "total_tokens": 441169, "reasoning_tokens": 78694, "prompt_cache_hit_tokens": 141952, "prompt_cache_miss_tokens": 211917}`.

## Selected metadata

- high_original: lengths {'long': 18, 'medium': 2}; top domains [('azatliq.org', 6), ('kpfu.ru', 4), ('kazanutlary.ru', 3), ('tt.wikipedia.org', 2), ('kiziltan.ru', 1)].
- high_expanded: lengths {'medium': 3, 'long': 17}; top domains [('azatliq.org', 4), ('dumrt.ru', 2), ('intertat.tatar', 2), ('akbars.academy', 1), ('vatantat.ru', 1)].
- none: lengths {'long': 10, 'medium': 7, 'short': 23}; top domains [('tatar-inform.tatar', 6), ('nashcheremshan.ru', 4), ('aznakaevo-rt.ru', 4), ('iuldash-t.ru', 2), ('intertat.tatar', 2)].
- uncertain: lengths {'medium': 7, 'long': 1, 'short': 2}; top domains [('vatantat.ru', 2), ('tatar-congress.org', 1), ('builttobrag.com', 1), ('tatfrontu.ru', 1), ('tdpress.ru', 1)].
- random_control: lengths {'medium': 3, 'short': 5, 'long': 2}; top domains [('azatliq.org', 3), ('saby-rt.ru', 1), ('tukai-rt.ru', 1), ('buinsk.tatarstan.ru', 1), ('kazgau.ru', 1)].
