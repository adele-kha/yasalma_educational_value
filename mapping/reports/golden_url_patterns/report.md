# Golden-source URL patterns versus human educational labels

All 1,557 golden IDs are counted once. URL choice: upstream_fineweb_url, otherwise the first recovered fineweb_urls entry. Crawl-res candidate URLs are not used. There are 1,538 rows with recovered URLs, 19 without, and 174 observed hosts after removing www. Human disagreements remain separate. Groups can overlap.

| URL group | n | None | Minimal | Basic | Good + Excellent | Problematic | Disagreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| all golden | 1557 | 569 | 340 | 526 | 80 | 39 | 3 |
| Wikipedia: ordinary article title | 435 | 5 | 25 | 378 | 25 | 2 | 0 |
| news/novosti/yanalyklar path | 348 | 202 | 97 | 22 | 16 | 10 | 1 |
| belem.ru | 336 | 226 | 97 | 12 | 1 | 0 | 0 |
| darelfonyn.kpfu.ru | 74 | 47 | 21 | 3 | 2 | 1 | 0 |
| giylem.tatar | 68 | 2 | 15 | 34 | 17 | 0 | 0 |
| tatarica.org | 48 | 0 | 6 | 38 | 1 | 3 | 0 |
| Wikipedia: colon-bearing title | 26 | 8 | 7 | 9 | 0 | 2 | 0 |
| tatar-inform.tatar | 22 | 16 | 6 | 0 | 0 | 0 | 0 |
| tt.* excluding Wikipedia | 15 | 4 | 2 | 0 | 0 | 9 | 0 |
| visit-tatarstan.com | 5 | 2 | 1 | 2 | 0 | 0 | 0 |
| infourok.ru | 5 | 0 | 0 | 2 | 3 | 0 | 0 |
| narod.ru / ucoz.ru subdomains | 2 | 1 | 0 | 1 | 0 | 0 | 0 |

## Interpretation

- Giylem is enriched for Good/Excellent: 17/68 (25.0%), compared with 80/1,557 (5.1%) overall.
- Ordinary Wikipedia articles mainly provide Basic examples: 378/435 (86.9%). Only 25/435 (5.7%) are Good/Excellent. In these URLs, the 26 colon-bearing Wikipedia titles are namespaces such as talk, template, portal and project pages; they contain no Good/Excellent examples. This URL screen is not a universal MediaWiki namespace parser.
- Belem (226/336 None) and Darelfonyn (47/74 None) are not supported as blanket high-value-domain rules. Their education-related domain names do not establish educational value.
- Tatarica is another plausible Basic-or-higher retrieval source: 38 Basic and one Excellent out of 48.
- tt.* excluding Wikipedia has 9/15 Problematic, 4 None and 2 Minimal: it is not a clean None signal.
- News-like paths have 202/348 None and 97 Minimal, but also 22 Basic and 16 Good/Excellent.
- Infourok has 5 rows: 2 Basic, 1 Good and 2 Excellent. Visit-Tatarstan has only 5 (2 Basic, 1 Minimal, 2 None); narod/ucoz has 2 (1 Basic, 1 None). No tatarile.tatar source URL occurs. All require further coverage before broad domain claims.

These are exploratory associations in the existing selected golden set, not population estimates for crawl-res, validated labeling rules or causal effects. No LLM inference, sample selection, or Hugging Face modification was performed.
