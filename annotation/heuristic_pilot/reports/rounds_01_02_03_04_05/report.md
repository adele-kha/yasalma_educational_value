# Heuristic pilot: combined rounds 1, 2, 3, 4, 5

**500 unique texts**, with no repeated crawl IDs, FineWeb IDs or normalized text hashes. All annotations succeeded. Source revision, Qwen model, prompt, settings and heuristics match across rounds. Each later round explicitly excluded all IDs from earlier included rounds.

| Stratum | n | None | Minimal | Basic | Good | Excellent | Problematic |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_original | 100 | 0 | 34 | 26 | 36 | 2 | 2 |
| high_expanded | 100 | 9 | 66 | 12 | 7 | 0 | 6 |
| none | 200 | 119 | 66 | 10 | 2 | 0 | 3 |
| uncertain | 50 | 16 | 21 | 6 | 3 | 0 | 4 |
| random_control | 50 | 20 | 22 | 3 | 4 | 0 | 1 |

| Stratum | Good/Excellent | Basic+ | None | None/Minimal |
|---|---|---|---|---|
| high_original | 38/100 = 38.0% (29.1%–47.8%) | 64/100 = 64.0% (54.2%–72.7%) | 0/100 = 0.0% (0.0%–3.7%) | 34/100 = 34.0% (25.5%–43.7%) |
| high_expanded | 7/100 = 7.0% (3.4%–13.7%) | 19/100 = 19.0% (12.5%–27.8%) | 9/100 = 9.0% (4.8%–16.2%) | 75/100 = 75.0% (65.7%–82.5%) |
| none | 2/200 = 1.0% (0.3%–3.6%) | 12/200 = 6.0% (3.5%–10.2%) | 119/200 = 59.5% (52.6%–66.1%) | 185/200 = 92.5% (88.0%–95.4%) |
| uncertain | 3/50 = 6.0% (2.1%–16.2%) | 9/50 = 18.0% (9.8%–30.8%) | 16/50 = 32.0% (20.8%–45.8%) | 37/50 = 74.0% (60.4%–84.1%) |
| random_control | 4/50 = 8.0% (3.2%–18.8%) | 7/50 = 14.0% (7.0%–26.2%) | 20/50 = 40.0% (27.6%–53.8%) | 42/50 = 84.0% (71.5%–91.7%) |

Parentheses show marginal 95% Wilson intervals, without finite-population correction.

| Round | Original high: Good/Excellent | Expanded high: Good/Excellent | None candidates: None |
|---|---:|---:|---:|
| 1 | 4/20 (20.0%) | 1/20 (5.0%) | 24/40 (60.0%) |
| 2 | 8/20 (40.0%) | 1/20 (5.0%) | 25/40 (62.5%) |
| 3 | 12/20 (60.0%) | 0/20 (0.0%) | 20/40 (50.0%) |
| 4 | 9/20 (45.0%) | 3/20 (15.0%) | 27/40 (67.5%) |
| 5 | 5/20 (25.0%) | 2/20 (10.0%) | 23/40 (57.5%) |

Overall high-pool point estimates weight original and expanded rates by population counts 962 and 3,038, not their equal pilot sample sizes.
- good_excellent: **14.5%**.
- basic_or_higher: **29.8%**.

## Three-class merge

| Stratum | Problematic Content | None–Minimal | Basic–Good–Excellent |
|---|---:|---:|---:|
| high_original | 2 | 34 | 64 |
| high_expanded | 6 | 75 | 19 |
| none | 3 | 185 | 12 |
| uncertain | 4 | 37 | 9 |
| random_control | 1 | 42 | 7 |

## Four-class merge

| Stratum | None | Minimal–Basic | Good–Excellent | Problematic Content |
|---|---:|---:|---:|---:|
| high_original | 0 | 60 | 38 | 2 |
| high_expanded | 9 | 78 | 7 | 6 |
| none | 119 | 76 | 2 | 3 |
| uncertain | 16 | 27 | 3 | 4 |
| random_control | 20 | 25 | 4 | 1 |

These results measure agreement with Qwen, not human-verified precision or accuracy. Small samples and domain clustering limit interpretation; the binomial intervals do not adjust for domain-level dependence. No post-hoc pass threshold or heuristic change was introduced. Fresh rounds improve sampling coverage but do not remove systematic model or heuristic bias. No additional inference or HF publication was performed by this summary script.
