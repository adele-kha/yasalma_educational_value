# Heuristic pilot: round 1

Coverage: **100/100**. Model: `Qwen/Qwen3.8-27B`. Human-inspired prompt; full FineWeb plain text only; URLs and heuristic metadata hidden. No human ground truth is available for this pilot.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 20 | 0 | 6 | 9 | 3 | 1 | 1 |
| high_expanded | 20 | 2 | 17 | 0 | 1 | 0 | 0 |
| none | 40 | 24 | 15 | 1 | 0 | 0 | 0 |
| uncertain | 10 | 6 | 0 | 1 | 2 | 0 | 1 |
| random_control | 10 | 5 | 5 | 0 | 0 | 0 | 0 |

| Stratum | Good/Excellent (95% Wilson interval) | Basic+ | None (95% Wilson interval) |
|---|---|---:|---|
| high_original | 4/20 = 20.0% (8.1%–41.6%) | 13/20 = 65.0% | 0/20 = 0.0% (0.0%–16.1%) |
| high_expanded | 1/20 = 5.0% (0.9%–23.6%) | 1/20 = 5.0% | 2/20 = 10.0% (2.8%–30.1%) |
| none | 0/40 = 0.0% (0.0%–8.8%) | 1/40 = 2.5% | 24/40 = 60.0% (44.6%–73.7%) |
| uncertain | 2/10 = 20.0% (5.7%–51.0%) | 3/10 = 30.0% | 6/10 = 60.0% (31.3%–83.2%) |
| random_control | 0/10 = 0.0% (0.0%–27.8%) | 0/10 = 0.0% | 5/10 = 50.0% (23.7%–76.3%) |

High-pool estimates weight the two sampled tiers by their actual population sizes (original 962/4,000; expanded 3,038/4,000), rather than treating the 20/20 sample as representative of tier prevalence.
- Weighted high pool, good_excellent: **8.6%**.
- Weighted high pool, basic_or_higher: **19.4%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 1 | 6 | 13 |
| high_expanded | 0 | 19 | 1 |
| none | 0 | 39 | 1 |
| uncertain | 1 | 6 | 3 |
| random_control | 0 | 10 | 0 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 15 | 4 | 1 |
| high_expanded | 2 | 17 | 1 | 0 |
| none | 24 | 16 | 0 | 0 |
| uncertain | 6 | 1 | 2 | 1 |
| random_control | 5 | 5 | 0 | 0 |

## Interpretation and limitations

Primary hypotheses: high candidates should enrich Good/Excellent, while none candidates should enrich None. Basic+ and None/Minimal are secondary, distinct outcomes. Uncertain/control groups have no expected individual label. These are Qwen agreement/enrichment estimates, not accuracy against humans. No numeric pass threshold was specified, so none is invented after seeing results.

Wilson intervals are marginal approximate binomial intervals without finite-population correction; small groups have wide uncertainty. Weighted high estimates are point estimates only. Failed calls are excluded from proportions and reported separately; partial results should not be treated as final.

The existing human-inspired Qwen setup is reused without modifying heuristics or prompts. Randomly sampled within strata with a frozen seed and source revision; previous pilot-round IDs are excluded. Future rounds must retain this setup to be pooled. Changing rules requires a separate experiment version.

Inspect comparisons.csv for reasons, domain/length patterns and both merges. human_review_queue.json includes a label-independent random subset plus major disagreements; no human review has been performed. Full paired texts exist only in ignored data/ pilot files, not a local copy of the full 10k. No HF dataset was changed.

Token usage (provider-reported; successful and failed attempts retained by the request helper): `{"completion_tokens": 78194, "prompt_tokens": 332377, "total_tokens": 410571, "reasoning_tokens": 69557, "prompt_cache_hit_tokens": 119680, "prompt_cache_miss_tokens": 212697}`.

## Selected metadata

- high_original: lengths {'long': 17, 'medium': 3}; top domains [('azatliq.org', 5), ('giylem.tatar', 5), ('kpfu.ru', 2), ('intertat.tatar', 2), ('medrese.kukmara.ru', 1)].
- high_expanded: lengths {'long': 17, 'medium': 3}; top domains [('azatliq.org', 4), ('ktrb.ru', 1), ('kukmor-rt.ru', 1), ('dumrt.ru', 1), ('almetyevsk.tatarstan.ru', 1)].
- none: lengths {'short': 23, 'long': 7, 'medium': 10}; top domains [('aznakaevo-rt.ru', 12), ('tatar-inform.tatar', 4), ('erlar.ru', 3), ('zamansulyshy.ru', 2), ('kiziltan.ru', 2)].
- uncertain: lengths {'short': 4, 'medium': 2, 'long': 4}; top domains [('tt.ruwiki.ru', 1), ('darelfonyn.kpfu.ru', 1), ('tatar-congress.org', 1), ('kiziltan.ru', 1), ('vatantat.ru', 1)].
- random_control: lengths {'short': 2, 'medium': 2, 'long': 6}; top domains [('azatliq.org', 4), ('obrnadzor.tatar.ru', 1), ('kzio.kzn.ru', 1), ('dumrt.ru', 1), ('tat.dspkazan.com', 1)].
