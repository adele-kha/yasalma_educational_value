# High-value rule decision summary

Decision: the user approved retaining the 4k/4k/1k/1k quotas using baseline_plus_prefix2_precise, with original versus expanded high-rule provenance recorded separately. This review preceded publication; see publication.json for the final upload status. Exact matching, golden exclusion and original domain/Wikipedia caps remain mandatory.

The eligible exact-match population has 140,617 documents. The source/keyword gate is the sole blocker for 89,159. Trusted-source coverage includes 339 Wikipedia and 270 Giylem documents.

| Rule | High candidates | Upper bound after site caps | Exact-golden flagged | Basic+ among flagged | Good/Excellent among flagged |
|---|---:|---:|---:|---:|---:|
| baseline | 969 | 969 | 25 | 21 | 5 |
| trusted_short_explanations | 1,118 | 1,118 | 26 | 22 | 5 |
| prefix_4 | 2,556 | 2,556 | 29 | 21 | 5 |
| prefix_3 | 5,485 | 5,142 | 34 | 21 | 5 |
| baseline_plus_prefix2_precise | 5,122 | 5,007 | 31 | 21 | 5 |

These are overlapping criteria evaluated on the same 151 exact golden Markdown documents. The small, already-inspected golden set provides exploratory diagnostics, not held-out validation or population precision.

The definition/instruction expansion retains baseline positives and adds clean, substantial texts with at least two educational terms (allowing alphabetic endings after existing single-word terms of at least four characters) and one precise definition/instruction marker. It retains all original negative-quality and suspect/language gates.

Recommendation for precision: retain strict high criteria and reallocate unfilled high slots to the explicitly named uncertain pool. If keeping 4,000 high-proxy slots is more important, the expansion has sufficient nominal headroom but lower observed purity; record core versus expanded provenance separately.

Capped counts are upper bounds before shared-pool allocation, random controls, denser literal exclusions and near-duplicate rejection.
