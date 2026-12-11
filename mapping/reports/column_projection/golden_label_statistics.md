
## Golden-test label statistics

These distributions describe **test only**.

## Educational-label representation by match outcome

This analysis uses all **1,557 golden rows**, counted once each. Groups: **151 exact**, **1,346 non-exact mapped**, and **60 unmatched**. Non-exact mapped excludes unmatched rows.

Each cell gives the label count and its percentage within that column’s group. For non-exact and unmatched groups, the final number is the **representation ratio**: label share in that group divided by its share in the full golden dataset. **Above 1× means overrepresented; below 1× means underrepresented.** The comparison baseline is the full golden set, not the much smaller exact-match subset.

Human disagreement rows are shown as a separate non-class category, so every group uses its full row count as denominator. Model tables use the existing labels assigned to the golden text; transferred labels are not additional independent annotations.

### Human

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 569 (36.5%) | 72 (47.7%) | 470 (34.9%); 0.96× | 27 (45.0%); 1.23× |
| Minimal | 340 (21.8%) | 37 (24.5%) | 292 (21.7%); 0.99× | 11 (18.3%); 0.84× |
| Basic | 526 (33.8%) | 28 (18.5%) | 490 (36.4%); 1.08× | 8 (13.3%); 0.39× |
| Good | 60 (3.9%) | 8 (5.3%) | 52 (3.9%); 1.00× | 0 (0.0%); 0.00× |
| Excellent | 20 (1.3%) | 1 (0.7%) | 19 (1.4%); 1.10× | 0 (0.0%); 0.00× |
| Problematic Content | 39 (2.5%) | 5 (3.3%) | 21 (1.6%); 0.62× | 13 (21.7%); 8.65× |
| No single human label (disagreement) | 3 (0.2%) | 0 (0.0%) | 2 (0.1%); 0.77× | 1 (1.7%); 8.65× |

### Qwen3.8-27B

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 387 (24.9%) | 57 (37.7%) | 309 (23.0%); 0.92× | 21 (35.0%); 1.41× |
| Minimal | 469 (30.1%) | 54 (35.8%) | 402 (29.9%); 0.99× | 13 (21.7%); 0.72× |
| Basic | 511 (32.8%) | 22 (14.6%) | 478 (35.5%); 1.08× | 11 (18.3%); 0.56× |
| Good | 166 (10.7%) | 15 (9.9%) | 150 (11.1%); 1.05× | 1 (1.7%); 0.16× |
| Excellent | 2 (0.1%) | 0 (0.0%) | 2 (0.1%); 1.16× | 0 (0.0%); 0.00× |
| Problematic Content | 22 (1.4%) | 3 (2.0%) | 5 (0.4%); 0.26× | 14 (23.3%); 16.51× |

### Muse Spark Open

| Educational value | All golden | Exact | Non-exact mapped (ratio) | Unmatched (ratio) |
|---|---:|---:|---:|---:|
| None | 641 (41.2%) | 84 (55.6%) | 529 (39.3%); 0.95× | 28 (46.7%); 1.13× |
| Minimal | 217 (13.9%) | 27 (17.9%) | 187 (13.9%); 1.00× | 3 (5.0%); 0.36× |
| Basic | 387 (24.9%) | 16 (10.6%) | 359 (26.7%); 1.07× | 12 (20.0%); 0.80× |
| Good | 277 (17.8%) | 21 (13.9%) | 255 (18.9%); 1.06× | 1 (1.7%); 0.09× |
| Excellent | 14 (0.9%) | 0 (0.0%) | 14 (1.0%); 1.16× | 0 (0.0%); 0.00× |
| Problematic Content | 21 (1.3%) | 3 (2.0%) | 2 (0.1%); 0.11× | 16 (26.7%); 19.77× |

These are descriptive distributions, not significance tests or evidence that educational value causes a matching outcome. Rare classes and the 60-row unmatched group can have large ratios based on only a few documents; inspect the counts alongside ratios.

The tables above show original educational classes. Both merged-class label schemes remain available as columns in the test configuration.
