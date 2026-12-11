# Exact-population high-rule review

Automated aggregate diagnostics only; no records sampled, no LLM calls, no Hub modifications. Golden calibration is exploratory, not held-out validation.

Eligible documents: 140,617.

| Rule | High candidates | Upper bound after site caps | None candidates | Golden plain: Basic+ / Good+ | Exact golden Markdown: Basic+ / Good+ |
|---|---:|---:|---:|---|---|
| baseline | 969 | 969 | 6,421 | 475/523 / 43/523 | 21/25 / 5/25 |
| general_3 | 2,083 | 2,083 | 6,297 | 476/540 / 43/540 | 21/25 / 5/25 |
| general_2 | 5,743 | 5,166 | 5,993 | 485/593 / 47/593 | 21/31 / 5/31 |
| general_2_strong_marker | 4,324 | 4,068 | 5,993 | 120/178 / 26/178 | 7/10 / 3/10 |
| prefix_4 | 2,556 | 2,556 | 6,230 | 479/549 / 44/549 | 21/29 / 5/29 |
| prefix_3 | 5,485 | 5,142 | 5,986 | 490/596 / 49/596 | 21/34 / 5/34 |
| prefix_2 | 13,817 | 11,390 | 5,531 | 503/697 / 54/697 | 22/42 / 6/42 |
| prefix_2_strong_marker | 13,013 | 10,762 | 5,531 | 232/387 / 43/387 | 12/28 / 4/28 |
| prefix_2_strong_marker_no_news_path | 8,076 | 5,825 | 5,531 | 224/340 / 37/340 | 12/22 / 4/22 |
| university_subdomains | 1,070 | 1,070 | 6,421 | 476/537 / 43/537 | 21/29 / 5/29 |
| trusted_short_explanations | 1,118 | 1,118 | 6,421 | 476/527 / 43/527 | 22/26 / 5/26 |
| prefix_2_marker_trusted_short | 13,238 | 10,987 | 5,531 | 246/415 / 46/415 | 16/35 / 4/35 |
| baseline_plus_general2_marker | 4,593 | 4,332 | 5,993 | 484/581 / 46/581 | 21/27 / 5/27 |
| baseline_plus_prefix3_precise | 2,966 | 2,966 | 5,986 | 484/561 / 48/561 | 21/29 / 5/29 |
| baseline_plus_prefix2_precise | 5,122 | 5,007 | 5,531 | 488/589 / 49/589 | 21/31 / 5/31 |
| baseline_plus_prefix2_precise_no_news | 3,516 | 3,401 | 5,531 | 483/568 / 45/568 | 21/28 / 5/28 |

Caps are upper bounds before shared-pool allocation, random controls, denser exclusions and near-duplicate rejection.

Keyword-prefix variants recognize alphabetic suffixes after existing single-word educational terms of at least four characters; phrases retain exact boundaries. Strong markers use a predefined subset of existing definition/instruction terms. None/suspect/cleanliness gates are unchanged.

Trusted-short variants admit only original high_domains with ≥300 unique characters, ≥1 substantial paragraph or ≥3 sentences, clean text and no strong None/suspect signals.

## Baseline blockers (overlapping)

- no_source_or_four_keyword_gate: 139,146; sole blocker: 89,159
- below_length_floor: 46,340; sole blocker: 158
- insufficient_paragraphs_or_sentences: 20,329; sole blocker: 5
- none_signal_conflict: 6,521; sole blocker: 96
- suspect_or_language: 86; sole blocker: 2
- excessive_links: 8; sole blocker: 0
- excessive_repetition: 1; sole blocker: 0
