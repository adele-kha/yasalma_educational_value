# Heuristic pilot: combined rounds 1, 2

**200 unique texts**, with no repeated crawl IDs, FineWeb IDs or normalized text hashes. All annotations succeeded. Source revision, Qwen model, prompt, settings and heuristics match across rounds. Each later round explicitly excluded all IDs from earlier included rounds.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 40 | 0 | 16 | 11 | 11 | 1 | 1 |
| high_expanded | 40 | 6 | 27 | 3 | 2 | 0 | 2 |
| none | 80 | 49 | 27 | 2 | 0 | 0 | 2 |
| uncertain | 20 | 9 | 4 | 1 | 3 | 0 | 3 |
| random_control | 20 | 8 | 10 | 0 | 2 | 0 | 0 |

| Stratum | Good/Excellent | Basic+ | None | None/Minimal |
|---|---|---|---|---|
| high_original | 12/40 = 30.0% (18.1%–45.4%) | 23/40 = 57.5% (42.2%–71.5%) | 0/40 = 0.0% (0.0%–8.8%) | 16/40 = 40.0% (26.3%–55.4%) |
| high_expanded | 2/40 = 5.0% (1.4%–16.5%) | 5/40 = 12.5% (5.5%–26.1%) | 6/40 = 15.0% (7.1%–29.1%) | 33/40 = 82.5% (68.1%–91.3%) |
| none | 0/80 = 0.0% (0.0%–4.6%) | 2/80 = 2.5% (0.7%–8.7%) | 49/80 = 61.3% (50.3%–71.2%) | 76/80 = 95.0% (87.8%–98.0%) |
| uncertain | 3/20 = 15.0% (5.2%–36.0%) | 4/20 = 20.0% (8.1%–41.6%) | 9/20 = 45.0% (25.8%–65.8%) | 13/20 = 65.0% (43.3%–81.9%) |
| random_control | 2/20 = 10.0% (2.8%–30.1%) | 2/20 = 10.0% (2.8%–30.1%) | 8/20 = 40.0% (21.9%–61.3%) | 18/20 = 90.0% (69.9%–97.2%) |

Parentheses show marginal 95% Wilson intervals, without finite-population correction.

| Round | Original high: Good/Excellent | Expanded high: Good/Excellent | None candidates: None |
|---|---:|---:|---:|
| 1 | 4/20 (20.0%) | 1/20 (5.0%) | 24/40 (60.0%) |
| 2 | 8/20 (40.0%) | 1/20 (5.0%) | 25/40 (62.5%) |

Overall high-pool point estimates weight original and expanded rates by population counts 962 and 3,038, not their equal pilot sample sizes.
- good_excellent: **11.0%**.
- basic_or_higher: **23.3%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 1 | 16 | 23 |
| high_expanded | 2 | 33 | 5 |
| none | 2 | 76 | 2 |
| uncertain | 3 | 13 | 4 |
| random_control | 0 | 18 | 2 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 27 | 12 | 1 |
| high_expanded | 6 | 30 | 2 | 2 |
| none | 49 | 29 | 0 | 2 |
| uncertain | 9 | 5 | 3 | 3 |
| random_control | 8 | 10 | 2 | 0 |

These results measure agreement with Qwen, not human-verified precision or accuracy. Small samples and domain clustering limit interpretation; the binomial intervals do not adjust for domain-level dependence. No post-hoc pass threshold or heuristic change was introduced. Fresh rounds improve sampling coverage but do not remove systematic model or heuristic bias. No additional inference or HF publication was performed by this summary script.
