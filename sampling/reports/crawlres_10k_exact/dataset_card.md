---
viewer: true
language:
- tt
task_categories:
- text-classification
tags:
- educational-value
- annotation
- unannotated
- heuristic-sampling
- exact-match
configs:
- config_name: default
  default: true
  data_files:
  - split: train
    path: sample.parquet
---

# Exact-matched crawl-res / FineWeb annotation subset

**10,000 unannotated documents**, all with **`match_label = exact_match`**, selected from the golden-excluded train portion of [yasalma/mapped-crawlres-fineweb](https://huggingface.co/datasets/yasalma/mapped-crawlres-fineweb/tree/202b08e58f0615f1c1db1acbd372ce2c56188f9a). The `text` column contains **FineWeb plain text, identical to `fineweb_text`**. `crawl_res_text` retains the **full original Markdown** and `fineweb_text` the **full FineWeb plain text**. Neither text is truncated.

The selection seed is **42**. **No LLMs, embeddings, model predictions, or human educational labels are used to choose candidates.** Pool names express heuristic selection intent, not assigned educational classes. This update resamples the eligible exact-match population; it is not simply a filtered copy of the previous sample.

## Exact-match eligibility and provenance

The source mapping has **142,520 exact-match pair rows** before this sampler's additional exclusions and deduplication. Only `exact_match` and `paired` rows can enter the candidate cache. Every pair is rechecked for equality of normalized visible word/number sequences: Markdown rendering, HTML unescaping, Unicode NFKC, case folding, and whitespace/word normalization. Exact matching here does not mean raw Markdown and plain-text bytes are identical.

The sampler inherits the mapping train split's global golden quarantine. To preserve the original source/language strata and metadata, it recovers original crawl-res metadata from [the full-schema ancestor](https://huggingface.co/datasets/yasalma/mapped-crawlres-fineweb/tree/20bddcdcd0b1e5286d2ccf0645ecc8c9d9da1c60). The retained mapping columns were previously verified unchanged between that ancestor and the slim schema. Before publication **all 10,000 selected links and full text values are checked again against the current mapped snapshot**, including its exact-match label.

After additional protected-record checks and exact/compact/URL/ID deduplication, the eligible population contains **140,617 unique documents**. The full exact-match population is profiled; features are not extrapolated from a preview. The raw sources remain the pinned crawl-res and Tatar-Cyrillic FineWeb-2 snapshots recorded by the mapping.

## Value-pool allocation

| Requested `sampling_pool` | Documents | Share |
|---|---:|---:|
| `high_candidates` | 4,000 | 40% |
| `random_control` | 1,000 | 10% |
| `uncertain` | 1,000 | 10% |
| `none_candidates` | 4,000 | 40% |

`high_candidates` combines educational-source/vocabulary signals with sufficient unique prose and acceptable link/repetition levels. It can include Basic content. `none_candidates` uses commercial, short administrative, navigation and repetitive-content signals. `uncertain` covers conflicting, suspicious, language-related or insufficient signals. `random_control` is drawn first without educational-score constraints from the deduplicated exact-match population. Global domain/Wikipedia limits apply to controls too; the control is not an unconstrained simple random sample.

Actual heuristic eligibility is recorded separately from the requested pool:

| `eligible_heuristic_pool` | Documents |
|---|---:|
| `high_candidates` | 4,042 |
| `uncertain` | 1,920 |
| `none_candidates` | 4,038 |

Configured fallback usage: `{}`. An empty dictionary means no fallbacks were needed. Fallbacks, if present, use the same configured alternatives as the original policy and retain their actual eligibility/rationale. They never relax exact matching, golden exclusions, or domain caps.

## URL logic and document heuristics

- Educational-domain signals: `giylem.tatar`, `infourok.ru`, `educontest.net`, `nsportal.ru`, `multiurok.ru`.
- Reference signals: Wikipedia article namespaces and `tatarica.org`. Wikipedia is not automatically Good/Excellent; known talk, user, template, portal, category and project namespaces do not qualify as high by source alone.
- Exploratory signals: `visit-tatarstan.com`, `tatarile.tatar`, `kpfu.ru`, plus subdomains of `narod.ru` and `ucoz.ru`; these require educational vocabulary/prose support.
- News and announcement URL paths add low-value candidate signals. News-like paths on `belem.ru`, `darelfonyn.kpfu.ru`, `tatar-inform.tatar` receive an additional signal. Belem and university domains are not blanket high-value allowlists.
- Contact, login, registration, cart/catalog, privacy, category/tag and comment paths add administrative/navigation signals. Commercial vocabulary, short administrative content, repeated lines and very little unique body text provide supporting evidence.
- **`tt.*` outside Wikipedia is routed to uncertainty, not automatically to None.** Suspicious literal vocabulary, existing non-Tatar language metadata, and conflicting strong high/None signals also route to uncertainty. No new language classifier runs.

The original lexical lists and quality/negative gates are retained from `sampling/configs/crawlres_10k.json`. The approved high-candidate expansion preserves every original high positive and additionally requires at least **2 distinct educational terms**, including a definition/instruction marker. Existing single-word terms of at least four characters may have alphabetic suffixes; multiword phrases require exact word boundaries. Markers: `нәрсә ул`, `дип атала`, `билгеләмә`, `күнегү`, `бирем`, `исәплә`, `исбатла`, `теорема`, `формула`, `определение`, `упражнение`, `доказательство`. Expanded candidates must still pass the original sufficient-length/prose, cleanliness, language and conflicting-None gates. Original high candidates remain eligible without the additional marker requirement.

The high pool contains **962 original-rule** and **3,038 expanded-rule** candidates. `high_candidate_tier` records `original` or `expanded` for any heuristically high record, including controls; it is null for other records. No uncertain candidates are substituted into the high quota.

An aggregate rule review used existing human golden labels descriptively before this policy was chosen. This small, previously inspected diagnostic is not held-out validation: among 151 exact golden texts, the original rule flagged 25 (21 Basic-or-higher), while this expansion flagged 31 (21 Basic-or-higher). The expansion increases coverage and may reduce precision; high candidates are not guaranteed Good/Excellent. Golden records remain excluded from this sample. No individual training candidate's human or model label is consulted.

All heuristic features are computed on the original Markdown's visible text, which is canonically equal to its paired FineWeb text. A URL alone is not an educational label.

Targeted pools balance rule, original source collection, and length strata. They follow seed-based random priorities within strata, not highest-score ordering. Length boundaries are recalculated on the eligible exact-match population: **short ≤579**, **medium ≤1,299**, and **long above 1,299** normalized characters.

## Caps and duplicates

Each domain cap group is limited to **1,000 documents (10%)**. Wikipedia language hosts share one group; KPFU subdomains share another. Wikipedia is capped at **1,000** documents, with no more than **15%** short texts. Actual Wikipedia selection: **145**, including **21** short texts.

URL deduplication folds www/HTTP/HTTPS aliases, selected tracking/query/path variants, Wikipedia mobile/title forms, and Belem node/print/printpdf numeric identities. Source IDs, normalized text hashes, compact hashes and URLs are deduplicated before selection. Duplicate multiplicity does not increase random-control priority.

Selected near-duplicates use literal 5-word-shingle Jaccard overlap at **0.9**, with a bounded bottom-hash retrieval index. Selection uses 32 keys and the independent audit 64 keys; the similarity threshold is unchanged. Retrieval is approximate. Random controls also undergo leakage and selected-sample near-duplicate screening, so they are not a simple random sample over fully resolved global near-duplicate clusters.

## Golden and reserved-test exclusion

The mapped train already excludes globally connected golden-related records and known candidate variants. This sampler additionally protects **1,557 published golden texts**, their available Markdown, source IDs and URL aliases, and **1,744 upstream FineWeb test records** under the existing reserved-test policy. It checks canonical/compact hashes, literal partial copies and rare character passages. Exclusions propagate across matching IDs, URLs and canonical/compact hashes within the exact-match population. A denser literal guard is applied at selection and audit.

**334 candidate mapping rows** were additionally quarantined. Literal screening is conservative and approximate; it cannot prove the absence of every paraphrased or transformed copy. No semantic similarity is used.

## Columns and audit

- `text`: FineWeb plain text, identical to `fineweb_text`.
- `fineweb_text`, `crawl_res_text`: full paired plain text and original Markdown.
- `id`, `url`, original source metadata: original crawl-res fields; original Markdown is retained as `crawl_res_text` when `text` is plain text.
- `fineweb_id`, `fineweb_urls`, `upstream_fineweb_id`, `upstream_fineweb_url`: exact counterpart identifiers and links.
- `match_label`, `mapping_direction`: always `exact_match` and `paired`.
- `mapping_dataset`, `mapping_revision`, `mapping_locator`, `source_locator`: pinned mapped source and physical mapped row; `crawl_res_locator` points to the original crawl-res row.
- `sampling_pool`, `eligible_heuristic_pool`, `sampling_rule`, `sampling_reasons`, heuristic scores and matched terms: transparent selection evidence.
- `high_candidate_tier`, `educational_terms_prefix`: original versus expanded high-rule eligibility and suffix-aware lexical evidence.
- Domain/cap group, normalized length/bin, boilerplate, repetition/link and Tatar-character fractions, normalized text hash and seed: reproducibility/audit fields. Scores are heuristic points, not calibrated probabilities.

All 10,000 records passed exact-pair verification, current-mapping value comparison, deduplication, wider near-duplicate auditing, quota/cap checks and the final literal exclusion guard. Only `sample.parquet` and this description are published. Generated local data and caches are removed after verified publication; code, policy and aggregate reports remain in the project workspace.

## Domain cap groups

| Group | Selected |
|---|---:|
| `azatliq.org` | 1,000 |
| `aznakaevo-rt.ru` | 541 |
| `tatar-inform.tatar` | 428 |
| `kiziltan.ru` | 397 |
| `intertat.tatar` | 386 |
| `tatar-congress.org` | 278 |
| `kpfu.ru` | 267 |
| `kazanutlary.ru` | 266 |
| `erlar.ru` | 244 |
| `nashcheremshan.ru` | 237 |
| `dumrt.ru` | 184 |
| `vatantat.ru` | 174 |
| `zamansulyshy.ru` | 165 |
| `omet-rb.com` | 151 |
| `kzn.ru` | 145 |
| `wikipedia.org` | 145 |
| `shahrikazan.ru` | 139 |
| `tukai-rt.ru` | 118 |
| `baltaci.ru` | 106 |
| `giylem.tatar` | 103 |
| `kukmor-rt.ru` | 99 |
| `zainsk-rt.ru` | 98 |
| `(missing)` | 84 |
| `tuganaylar.ru` | 84 |
| `yashel-uzan.ru` | 71 |
| `aktanysh-rt.ru` | 68 |
| `metshin.ru` | 67 |
| `kitap.tatar.ru` | 66 |
| `yanarysh.ru` | 65 |
| `tatar-today.ru` | 61 |
| `okt-tuganyak.ru` | 59 |
| `laishevskyi.ru` | 54 |
| `alki-rt.ru` | 50 |
| `bugulma-tat.ru` | 49 |
| `saby-rt.ru` | 48 |
| `tatarstan.ru` | 48 |
| `igenche.ru` | 46 |
| `tatar-islam.com` | 46 |
| `madanizhomga.ru` | 45 |
| `shahrichalli.ru` | 43 |
| `yutazy.ru` | 42 |
| `baltachtan.ru` | 41 |
| `alluki.ru` | 38 |
| `beznen.ru` | 38 |
| `tulpar.info` | 38 |
| `chistopol-rt.ru` | 36 |
| `chishme.ru` | 34 |
| `shigriyat.ru` | 34 |
| `spas-rt.ru` | 34 |
| `agro.tatar.ru` | 33 |
| `alabuganury.ru` | 33 |
| `kazgau.ru` | 32 |
| `nkamsk-rt.ru` | 31 |
| `nurlat-tat.ru` | 31 |
| `buinsk.tatarstan.ru` | 30 |
| `glagolitsa-rt.ru` | 30 |
| `zags.kzn.ru` | 30 |
| `educontest.net` | 27 |
| `tinchurinteatr.ru` | 26 |
| `ktrb.ru` | 25 |
| `sterlibashevskierodniki-t.ru` | 25 |
| `infourok.ru` | 24 |
| `omet-rb.ru` | 24 |
| `iuldash-t.ru` | 23 |
| `muslumirc.ru` | 23 |
| `irort.ru` | 22 |
| `sarman-rt.ru` | 22 |
| `tulachi.ru` | 22 |
| `web-colibri.ru` | 22 |
| `blvesti-t.ru` | 21 |
| `kaibicy.ru` | 21 |
| `mendeleevskyi.ru` | 21 |
| `selet.biz` | 21 |
| `tt.ruwiki.ru` | 21 |
| `sptatar.com` | 20 |
| `trt-tv.ru` | 20 |
| `alekseyevsk.ru` | 19 |
| `shayantv.ru` | 19 |
| `tetyushy.ru` | 19 |
| `trt.net.tr` | 19 |
| `apastovo.ru` | 18 |
| `chuprale-online.ru` | 18 |
| `digital.tatar.ru` | 18 |
| `mon.tatar.ru` | 18 |
| `avangard-t-kushn.ru` | 17 |
| `islamtatar.ru` | 17 |
| `kamalteatr.ru` | 17 |
| `kzio.kzn.ru` | 17 |
| `tukai.ru` | 17 |
| `alshvesti-t.ru` | 16 |
| `xn----7sbcaucqbthgyg0d8d5c.xn--p1ai` | 16 |
| `atnya-rt.ru` | 15 |
| `atormyshy.ru` | 15 |
| `magarif-uku.ru` | 15 |
| `maydan.tatar` | 15 |
| `mincult.tatar.ru` | 15 |
| `pedportal.net` | 15 |
| `rsloboda-rt.ru` | 15 |
| `uzen-rb.ru` | 15 |
| `buinsk-tat.ru` | 14 |
| `gailya.ru` | 14 |
| `mert.tatarstan.ru` | 14 |
| `syuyumbike.ru` | 14 |
| `tat.dspkazan.com` | 14 |
| `tatfrontu.ru` | 13 |
| `traynews.com` | 13 |
| `aur-heber.info` | 12 |
| `avyltan.ru` | 12 |
| `buzdyak-t.ru` | 12 |
| `intertat.ru` | 12 |
| `lilihayrullina.ucoz.ru` | 12 |
| `radiotatarstana.ru` | 12 |
| `tourism.tatar.ru` | 12 |
| `algaburaevo.ru` | 11 |
| `bavly-tat.ru` | 11 |
| `belizv-tat.ru` | 11 |
| `biektaw.ru` | 11 |
| `tat.nur.tatar` | 11 |
| `aksubayevo.ru` | 10 |
| `belem.ru` | 10 |
| `beznenmiras.ru` | 10 |
| `kamatani.ru` | 10 |
| `kitaphane.tatarstan.ru` | 10 |
| `menzela.ru` | 10 |
| `mzio.tatar.ru` | 10 |
| `salavatkupere.com` | 10 |
| `tatyash.ru` | 10 |
| `tnv.ru` | 10 |
| `yardemtat.ru` | 10 |
| `100.tatarstan.ru` | 9 |
| `aksubayevo.tatarstan.ru` | 9 |
| `gosalcogol.tatar.ru` | 9 |
| `kazantrud.ru` | 9 |
| `kt.tatar.ru` | 9 |
| `lib2.podelise.ru` | 9 |
| `m.123ru.net` | 9 |
| `matbugat.ru` | 9 |
| `minzdrav.tatar.ru` | 9 |
| `novoshishminsk.ru` | 9 |
| `tat.kamatannari.ru` | 9 |
| `tatvest.ru` | 9 |
| `watan.su` | 9 |
| `yktuldan.ru` | 9 |
| `aktanysh-media.ru` | 8 |
| `avianovsav.kzn.ru` | 8 |
| `borbash.life.tatar` | 8 |
| `jw.org` | 8 |
| `m.vk.com` | 8 |
| `maxreferal.ru` | 8 |
| `metshin.com` | 8 |
| `nur.tatar` | 8 |
| `tatagrolizing.ru` | 8 |
| `tatvestnik-t.ru` | 8 |
| `visit-tatarstan.com` | 8 |
| `airatik.ucoz.ru` | 7 |
| `almet-rt.ru` | 7 |
| `chelny-rt.ru` | 7 |
| `gisu.tatar.ru` | 7 |
| `idel-tat.ru` | 7 |
| `igelek.ru` | 7 |
| `im-tatar.ru` | 7 |
| `kamskoye-ustye.tatarstan.ru` | 7 |
| `laishevo.tatarstan.ru` | 7 |
| `leninogorsk.tatar.ru` | 7 |
| `mchs.tatar.ru` | 7 |
| `mindortrans.tatar.ru` | 7 |
| `tatar-duslyk.ru` | 7 |
| `tataram.ru` | 7 |
| `tida.tatar.ru` | 7 |
| `almattrud.ru` | 6 |
| `eco.tatar.ru` | 6 |
| `goszakupki.tatar.ru` | 6 |
| `gzalilova.ru` | 6 |
| `kadria.su` | 6 |
| `kalebtatar.ru` | 6 |
| `maratkabirov.com` | 6 |
| `muzagit.ru` | 6 |
| `novosheshminsk.tatarstan.ru` | 6 |
| `nurlat.tatar.ru` | 6 |
| `obrnadzor.tatar.ru` | 6 |
| `pestreci.tatar.ru` | 6 |
| `protatarstan.ru` | 6 |
| `sahne.ru` | 6 |
| `samtatnews.ru` | 6 |
| `sms-style.ru` | 6 |
| `tan-barda.ru` | 6 |
| `tatarkino.ru` | 6 |
| `verhniy-uslon.tatar.ru` | 6 |
| `100tatarstan.ru` | 5 |
| `akbars.academy` | 5 |
| `arskmedia.ru` | 5 |
| `calendar.tatar` | 5 |
| `challytrud.ru` | 5 |
| `cson-kazan.ru` | 5 |
| `gabdullatukay.ru` | 5 |
| `gji.tatar.ru` | 5 |
| `karievteatr.ru` | 5 |
| `kuk.tatartrud.ru` | 5 |
| `mtsz.tatar.ru` | 5 |
| `ojm.tatar.ru` | 5 |
| `oktyabr-t.ru` | 5 |
| `piter.tatar` | 5 |
| `rustemzaripov.blogspot.com` | 5 |
| `shahrikazan.com` | 5 |
| `tatcentr12.ru` | 5 |
| `tatcultresurs.ru` | 5 |
| `tulachi.tatar.ru` | 5 |
| `unifirst.ru` | 5 |
| `worldskills2019.com` | 5 |
| `worldsteelprice.com` | 5 |
| `agryz-rt.ru` | 4 |
| `alekseevskiy.tatar.ru` | 4 |
| `alkeevskiy.tatarstan.ru` | 4 |
| `ashzori-t.ru` | 4 |
| `bugulma.tatar.ru` | 4 |
| `builttobrag.com` | 4 |
| `chelnyteatr.timepad.ru` | 4 |
| `fomsrt.ru` | 4 |
| `galoshi.org.ua` | 4 |
| `invest.kzn.ru` | 4 |
| `ishanich.ru` | 4 |
| `jobdescriptionsample.org` | 4 |
| `kamskoe-ustie.ru` | 4 |
| `kirmos.kzn.ru` | 4 |
| `lib-baltach.ru` | 4 |
| `magarif-vakyt.ru` | 4 |
| `medrese.kukmara.ru` | 4 |
| `mendeleevsk.tatar.ru` | 4 |
| `minsport.tatar.ru` | 4 |
| `minstroy.tatar.ru` | 4 |
| `mpt.tatar.ru` | 4 |
| `muslum-tat.narod.ru` | 4 |
| `new-knowledge.com` | 4 |
| `oprt.tatar.ru` | 4 |
| `saba-rt.ru` | 4 |
| `stena.tatar` | 4 |
| `tashlar.narod.ru` | 4 |
| `tatar-centr.blogspot.com` | 4 |
| `tatarhanim.de` | 4 |
| `xn--24-6kcaa0e7anbek4d9af.xn--p1ai` | 4 |
| `xn--90amcbj9j.xn--p1ai` | 4 |
| `yantann.com` | 4 |
| `yort.tatar` | 4 |
| `zainsk.tatar.ru` | 4 |
| `zelenodolsk.tatarstan.ru` | 4 |
| `aetova-doc.ucoz.net` | 3 |
| `aktanysh.tatar.ru` | 3 |
| `aktanysh.tatarstan.ru` | 3 |
| `almetpublic.art` | 3 |
| `amp-cloud.de` | 3 |
| `aznakaevotrud.ru` | 3 |
| `aznakayevo.tatar.ru` | 3 |
| `baltasi.ru` | 3 |
| `bibl-miyaky.ucoz.ru` | 3 |
| `emet73.ru` | 3 |
| `galiya-safiullina.ru` | 3 |
| `garfondrt.ru` | 3 |
| `gongtv.ru` | 3 |
| `hebergementwebs.com` | 3 |
| `icdc.ru` | 3 |
| `ihlastan.ru` | 3 |
| `ilhamgazite.ru` | 3 |
| `innopolis.com` | 3 |
| `jutaza.tatar.ru` | 3 |
| `kaitam.ru` | 3 |
| `kazan.aero` | 3 |
| `kazan2013.com` | 3 |
| `kazzoobotsad.ru` | 3 |
| `kotlausaite.ru` | 3 |
| `kukmor.tatar.ru` | 3 |
| `librarykukmor.ru` | 3 |
| `mamadysh-rt.ru` | 3 |
| `mamadysh.tatarstan.ru` | 3 |
| `mchs.tatarstan.ru` | 3 |
| `mincult.tatarstan.ru` | 3 |
| `minji.ru` | 3 |
| `minjust.tatar.ru` | 3 |
| `old.yalkyn.com` | 3 |
| `pestrecy-rt.ru` | 3 |
| `sabantuyjournal.ru` | 3 |
| `saby.tatar.ru` | 3 |
| `sharantat.ru` | 3 |
| `sozzai.ru` | 3 |
| `strictlycash.co.uk` | 3 |
| `tashkichu.ucoz.site` | 3 |
| `tatarbaby.ru` | 3 |
| `tatarlarsamara.org` | 3 |
| `tatfolk.ru` | 3 |
| `tatislam.com` | 3 |
| `ufatat.ru` | 3 |
| `upch.tatar.ru` | 3 |
| `wikiplanet.click` | 3 |
| `wikisource.org` | 3 |
| `woscience.com` | 3 |
| `yalkyn.ru` | 3 |
| `yanchikovo.ru` | 3 |
| `zaynsktrud.ru` | 3 |
| `zhitov.ru` | 3 |
| `agro.tatarstan.ru` | 2 |
| `agryz.tatarstan.ru` | 2 |
| `aigizia.jimdo.com` | 2 |
| `almetyevsk.tatar.ru` | 2 |
| `argamak.tatar` | 2 |
| `arhiv.tatar.ru` | 2 |
| `aygul.tatar` | 2 |
| `bash.news` | 2 |
| `booklover.do.am` | 2 |
| `borbash.blogspot.com` | 2 |
| `cheremshan.tatarstan.ru` | 2 |
| `chistopol.tatarstan.ru` | 2 |
| `cinetux.online` | 2 |
| `degeflooring.com` | 2 |
| `digital.tatarstan.ru` | 2 |
| `dinikitap.ru` | 2 |
| `dizayn-jurnali.com` | 2 |
| `dp-adilet.kz` | 2 |
| `dspkazan.com` | 2 |
| `e-riu.ru` | 2 |
| `echovekov.ru` | 2 |
| `etegen.ru` | 2 |
| `fx-consultant.ru` | 2 |
| `gglot.com` | 2 |
| `gosalcogol.tatarstan.ru` | 2 |
| `gossov.tatarstan.ru` | 2 |
| `gulzada.ru` | 2 |
| `hebeiyida.com` | 2 |
| `ijat-rt.ru` | 2 |
| `izgenur.tatar` | 2 |
| `kamala.tatmuseum.ru` | 2 |
| `kamskoye-ustye.tatar.ru` | 2 |
| `kazan-circus.ru` | 2 |
| `kazan-kremlin.ru` | 2 |
| `kddm.kzn.ru` | 2 |
| `khalit.ucoz.ru` | 2 |
| `khazina.ucoz.ru` | 2 |
| `kitap.ucoz.ru` | 2 |
| `kobimedya.com` | 2 |
| `ktto.ru` | 2 |
| `kunelradio.ru` | 2 |
| `leninogorsk.tatarstan.ru` | 2 |
| `lib.bugulma.ws` | 2 |
| `mamashir.ucoz.ru` | 2 |
| `mayakrbt.ru` | 2 |
| `minem-gimnaziyam.jimdo.com` | 2 |
| `minleshoz.tatar.ru` | 2 |
| `minzalateatr.ru` | 2 |
| `minzdrav.tatarstan.ru` | 2 |
| `mos.kazantrud.ru` | 2 |
| `mosobltatar.ru` | 2 |
| `mtsz.tatarstan.ru` | 2 |
| `muzda.ru` | 2 |
| `mzio.tatarstan.ru` | 2 |
| `nbrt.timepad.ru` | 2 |
| `nchti.ru` | 2 |
| `obrazovanie.kzn.ru` | 2 |
| `obrnadzor.tatarstan.ru` | 2 |
| `ojm.tatarstan.ru` | 2 |
| `podelise.ru` | 2 |
| `president.tatar.ru` | 2 |
| `proekts.maratkabirov.com` | 2 |
| `ribnaya-sloboda.tatarstan.ru` | 2 |
| `ru.wikimedia.org` | 2 |
| `rustamzakuan.ru` | 2 |
| `sabantuytatar.ru` | 2 |
| `saby.tatarstan.ru` | 2 |
| `saf-radio.ru` | 2 |
| `saniyagabit.ucoz.ru` | 2 |
| `selo-morty.ucoz.ru` | 2 |
| `shop.tatmedia.ru` | 2 |
| `slotsltd.com` | 2 |
| `smi.kazanobr.ru` | 2 |
| `sms-express.uk` | 2 |
| `sov.kazantrud.ru` | 2 |
| `sportacadem.ru` | 2 |
| `sterlibashevskierodniki.ru` | 2 |
| `sultanovna.jimdo.com` | 2 |
| `supersadovod.ru` | 2 |
| `t.kuran-hafiz.ru` | 2 |
| `tartip.ru` | 2 |
| `tartip.tatar` | 2 |
| `tat.e-islam.ru` | 2 |
| `tat.speaker.tatarstan.ru` | 2 |
| `tat.sprt.tatar` | 2 |
| `tat.tatmuseum.ru` | 2 |
| `tatar.org.ru` | 2 |
| `tatar73.ru` | 2 |
| `tatarile.tatar` | 2 |
| `tatarskie-pesni-tekst.ru` | 2 |
| `tatfil.ru` | 2 |
| `tatshop.ru` | 2 |
| `tbsh.org` | 2 |
| `tdpress.ru` | 2 |
| `tetushi.tatarstan.ru` | 2 |
| `tmtv-online.ru` | 2 |
| `tmtv.tatar` | 2 |
| `tocur.do.am` | 2 |
| `tokaevo.ucoz.ru` | 2 |
| `tourism.tatarstan.ru` | 2 |
| `tsxluggage.com` | 2 |
| `tt.teatrbua.com` | 2 |
| `tukay.tatar.ru` | 2 |
| `uchbash.com` | 2 |
| `upch.tatarstan.ru` | 2 |
| `ursaevo.ucoz.net` | 2 |
| `vahpriv.kzn.ru` | 2 |
| `verhniy-uslon.tatarstan.ru` | 2 |
| `vgor.tatartrud.ru` | 2 |
| `wikipedia.fondvsg.ru` | 2 |
| `xn--b1ab7abhqb1b.xn--p1ai` | 2 |
| `xspamer.ru` | 2 |
| `yalkyn.com` | 2 |
| `yzoem.ru` | 2 |
| `za.kzn.ru` | 2 |
| `zaibib.ru` | 2 |
| `zelenodolsk.tatar.ru` | 2 |
| `zen.yandex.ru` | 2 |
| `1xbet-de.icu` | 1 |
| `1xbet-es.icu` | 1 |
| `1xbets.top` | 1 |
| `accountingexpert.com.br` | 1 |
| `addnt.ru` | 1 |
| `adiplar.belem.ru` | 1 |
| `agencysnob.com` | 1 |
| `agryz.tatar.ru` | 1 |
| `aigyl.jimdo.com` | 1 |
| `airpullfilter.com` | 1 |
| `akcharlak.com` | 1 |
| `aktanish.jimdo.com` | 1 |
| `al-quran.info` | 1 |
| `alabugtrud.ru` | 1 |
| `alk.tatartrud.ru` | 1 |
| `alkeevskiy.tatar.ru` | 1 |
| `almetyevsk.tatarstan.ru` | 1 |
| `altinumarta.narod.ru` | 1 |
| `anafisa.jimdo.com` | 1 |
| `apanay.tatar` | 1 |
| `apastovo.tatar.ru` | 1 |
| `ar.forvo.com` | 1 |
| `archtat.ru` | 1 |
| `arhiv.tatarstan.ru` | 1 |
| `arsk.tatarstan.ru` | 1 |
| `arskspo.ucoz.ru` | 1 |
| `artistlar.ru` | 1 |
| `atn.tatartrud.ru` | 1 |
| `atnya.tatar.ru` | 1 |
| `author-24.fun` | 1 |
| `author24.ru` | 1 |
| `avalanches.com` | 1 |
| `awilim.ucoz.org` | 1 |
| `axqj.pxav.docsautumn.date` | 1 |
| `aybagar.eu` | 1 |
| `azatlyk-vatan.blogspot.com` | 1 |
| `aznakayevo.tatarstan.ru` | 1 |
| `aznkultura.ru` | 1 |
| `bahetle.com` | 1 |
| `baigysh.tatar` | 1 |
| `bashklip.ru` | 1 |
| `bavly.tatar.ru` | 1 |
| `bermenchek.ru` | 1 |
| `bg.forvo.com` | 1 |
| `bio116.ru` | 1 |
| `blog.os-store.com` | 1 |
| `bmkgene.com` | 1 |
| `bolgar.academy` | 1 |
| `bombora.com` | 1 |
| `bs.forvo.com` | 1 |
| `bugulma-tatarstan.ru` | 1 |
| `bugulmatrud.ru` | 1 |
| `bui.tatartrud.ru` | 1 |
| `bulbtek.com` | 1 |
| `buraevo.bashkortostan.ru` | 1 |
| `cabelproduct.ru` | 1 |
| `caydaq.tatar` | 1 |
| `ccew.lmne.manualmost.cricket` | 1 |
| `cet.tatarstan.ru` | 1 |
| `ch-printing.com` | 1 |
| `chalib.permculture.ru` | 1 |
| `chatovod.com` | 1 |
| `cher.tatartrud.ru` | 1 |
| `chinasourcing.cn` | 1 |
| `chipbom.tw` | 1 |
| `chistaytrud.ru` | 1 |
| `chistopol.tatar.ru` | 1 |
| `chiswear.com` | 1 |
| `cihan.tatar` | 1 |
| `ciskazan2021.com` | 1 |
| `citahs.nygirlofmydreams.com` | 1 |
| `coinfalls.com` | 1 |
| `collegembip.com` | 1 |
| `coloridoprinting.com` | 1 |
| `copybook_maxims.academic.ru` | 1 |
| `creativesociety.com` | 1 |
| `cs.forvo.com` | 1 |
| `cstk.tatar` | 1 |
| `curei.gq` | 1 |
| `da.forvo.com` | 1 |
| `danil.matbugat.ru` | 1 |
| `de.forvo.com` | 1 |
| `depamu-pump.com` | 1 |
| `dereksiz.org` | 1 |
| `dic.academic.ru` | 1 |
| `displayss.com` | 1 |
| `distributor.obuchajka.ru` | 1 |
| `dlailabel.com` | 1 |
| `dm-compressor.com` | 1 |
| `dolgi-ostrov.ucoz.ru` | 1 |
| `domain.tatar` | 1 |
| `elbette.ru` | 1 |
| `emtd.cooh.downloaduser.cricket` | 1 |
| `engschool18.ru` | 1 |
| `enzhe.me` | 1 |
| `erm-news.ru` | 1 |
| `erpr.nlrd.downloaduser.racing` | 1 |
| `eu.forvo.com` | 1 |
| `expresscasino.com` | 1 |
| `f-sadriev.hostenko.com` | 1 |
| `feedz.ru` | 1 |
| `files.kazgau.ru` | 1 |
| `flatsresale.com` | 1 |
| `forest.bashkortostan.ru` | 1 |
| `forvo.com` | 1 |
| `fotoloid.ru` | 1 |
| `freejesusfilm.netlify.app` | 1 |
| `g-tukay.tatmuseum.ru` | 1 |
| `gafuri.ucoz.ru` | 1 |
| `gakil-sagirov.ucoz.ru` | 1 |
| `ganodermabuy.com` | 1 |
| `gbo58.ru` | 1 |
| `girls247cam.com` | 1 |
| `gji.tatarstan.ru` | 1 |
| `gl-fiber.com` | 1 |
| `gnsa.nhqh.docsthere.bid` | 1 |
| `goszakupki.tatarstan.ru` | 1 |
| `gpiy.ncxa.manualmoney.trade` | 1 |
| `gsn.tatar.ru` | 1 |
| `guport.tatar.ru` | 1 |
| `guv.tatar.ru` | 1 |
| `gymn19.ru` | 1 |
| `hadis.su` | 1 |
| `hbic.uhal.downloadcould.date` | 1 |
| `hekangfan.com` | 1 |
| `heli-furniture.com` | 1 |
| `help.chatovod.com` | 1 |
| `hi.forvo.com` | 1 |
| `holmbygden.se` | 1 |
| `hongyuexercise.com` | 1 |
| `hostelenot.ru` | 1 |
| `hotelnogai.ru` | 1 |
| `howlingpixel.com` | 1 |
| `ht-gear.com` | 1 |
| `hu.forvo.com` | 1 |
| `iawq.rgdn.tutorialout.party` | 1 |
| `idel-ural.org` | 1 |
| `igci.nixm.tutorialnow.review` | 1 |
| `igenche.rbsmi.ru` | 1 |
| `ilbyak-school.ucoz.ru` | 1 |
| `ilgamiyak.ucoz.ru` | 1 |
| `ilishkultura.ru` | 1 |
| `intereswall.ru` | 1 |
| `ioat.hnnt.instructionwell.webcam` | 1 |
| `iristech.co` | 1 |
| `islamdag.ru` | 1 |
| `isxaki.com` | 1 |
| `it.forvo.com` | 1 |
| `ivzk.dvpf.instructionmoney.cricket` | 1 |
| `iyyj.dzyj.tutorialmost.science` | 1 |
| `izbirkom.tatar.ru` | 1 |
| `ja.forvo.com` | 1 |
| `jnbe.lryb.tutorialuser.loan` | 1 |
| `joldyz.clan.su` | 1 |
| `jsadditive.com` | 1 |
| `jucelinoluz.news` | 1 |
| `jvfs.jicp.downloadhell.men` | 1 |
| `kabfizdav.jimdo.com` | 1 |
| `kai.ru` | 1 |
| `karaakkosh.com` | 1 |
| `karaidel-tat.ru` | 1 |
| `karyavdy.ucoz.ru` | 1 |
| `kaz.tgstat.com` | 1 |
| `kazan-new.ru` | 1 |
| `kazan-panorama.ru` | 1 |
| `kazan.vibirai.ru` | 1 |
| `kazan2015.com` | 1 |
| `kazanobr.ru` | 1 |
| `kazanreporter.ru` | 1 |
| `kfky.jicp.downloadhell.men` | 1 |
| `khalkym-minem.ucoz.ru` | 1 |
| `kilr.wskz.instructioninto.science` | 1 |
| `kingscalculator.com` | 1 |
| `kkel.akmk.docsother.trade` | 1 |
| `kniga.tatarstan.ru` | 1 |
| `knzt.mtjb.manualfall.date` | 1 |
| `ko.forvo.com` | 1 |
| `kondifitting.com` | 1 |
| `kopilkaurokov.ru` | 1 |
| `krshn.addnt.ru` | 1 |
| `kryashen.ru` | 1 |
| `kseidon.com` | 1 |
| `kt.tatarstan.ru` | 1 |
| `ku.forvo.com` | 1 |
| `kurtcalleja.com` | 1 |
| `kushmcbs.ru` | 1 |
| `kxch.ccor.tutorialgive.win` | 1 |
| `kzref.org` | 1 |
| `labargemoscow.ru` | 1 |
| `lancerushing.com` | 1 |
| `lasercontrolcard.com` | 1 |
| `lediant.com` | 1 |
| `lib.sheshma.ru` | 1 |
| `lv.forvo.com` | 1 |
| `m.realnoevremya.ru` | 1 |
| `maidantv.com` | 1 |
| `marhamatleyardam.com` | 1 |
| `marjani-mechet.ru` | 1 |
| `marlionllc.com` | 1 |
| `mc-idel.ru` | 1 |
| `mc-orion.ru` | 1 |
| `medke.com` | 1 |
| `mega-talant.com` | 1 |
| `meiy.rjnt.downloadonly.stream` | 1 |
| `mendel.addnt.ru` | 1 |
| `mendeleevsk.tatarstan.ru` | 1 |
| `menzelinsk.tatarstan.ru` | 1 |
| `meta.wikimedia.org` | 1 |
| `mic.tatarstan.ru` | 1 |
| `minfin.tatar.ru` | 1 |
| `minfin.tatarstan.ru` | 1 |
| `minleshoz.tatarstan.ru` | 1 |
| `minmol.tatar.ru` | 1 |
| `minstroy.tatarstan.ru` | 1 |
| `miras.belem.ru` | 1 |
| `mk-el.ru` | 1 |
| `mohammadiya.tatar` | 1 |
| `mon.tatarstan.ru` | 1 |
| `moneta116.ru` | 1 |
| `monitoring.tatarstan.ru` | 1 |
| `mootoroebike.com` | 1 |
| `moslimemguzel.mya5.ru` | 1 |
| `mpt.tatarstan.ru` | 1 |
| `mrofuse.com` | 1 |
| `msk.bahetle.com` | 1 |
| `msn-chatting.com` | 1 |
| `mubrikmpzzz.narod.ru` | 1 |
| `munchatashi.ru` | 1 |
| `muslimpress.ru` | 1 |
| `muslimsyzran.ru` | 1 |
| `muslumovo.tatar.ru` | 1 |
| `muslumovo.tatarstan.ru` | 1 |
| `mylinking.com` | 1 |
| `myquiz.ru` | 1 |
| `namazinfo.ru` | 1 |
| `naslediekazan.ru` | 1 |
| `nechkebil.ru` | 1 |
| `neu-presse.de` | 1 |
| `newgreen.it` | 1 |
| `nigels.com` | 1 |
| `nigez.ucoz.ru` | 1 |
| `nikifar.my1.ru` | 1 |
| `nish-drogganoe.tatarstan.ru` | 1 |
| `nizgar.ru` | 1 |
| `nizhgar-tatar.narod.ru` | 1 |
| `nov.kazantrud.ru` | 1 |
| `novobaltach.ru` | 1 |
| `nur.tatartrud.ru` | 1 |
| `nyiz.ecfs.downloadmoney.science` | 1 |
| `obr-bank.ru` | 1 |
| `obuchalka.org` | 1 |
| `oeqh.wjaf.tutorialuser.date` | 1 |
| `okn.tatar.ru` | 1 |
| `okn.tatarstan.ru` | 1 |
| `olbp.dskw.instructiononly.stream` | 1 |
| `old.idel-tat.ru` | 1 |
| `old.intertat.ru` | 1 |
| `old.metshin.ru` | 1 |
| `old.sahne.ru` | 1 |
| `old.syuyumbike.ru` | 1 |
| `oldtat.e-nkama.ru` | 1 |
| `oncort.ru` | 1 |
| `online-sms.org` | 1 |
| `onlinetestpad.com` | 1 |
| `openclass.ru` | 1 |
| `ostazz.ru` | 1 |
| `ot-dushi.ru` | 1 |
| `oten.hwqo.instructioncome.science` | 1 |
| `owcable.com` | 1 |
| `packagingch.com` | 1 |
| `pastelink.net` | 1 |
| `pedcollchelny.ru` | 1 |
| `perplatneohan.site123.me` | 1 |
| `pods.cfxw.instructiononly.webcam` | 1 |
| `politicallyvegan.com` | 1 |
| `ppt4web.ru` | 1 |
| `pravo.tatarstan.ru` | 1 |
| `pravoslavnu.ru` | 1 |
| `priroda-rt.my1.ru` | 1 |
| `psychology-msk.ru` | 1 |
| `punishteen.com` | 1 |
| `qdinar.wp.kukmara-rayon.ru` | 1 |
| `qianyespring.com` | 1 |
| `qnou.klkt.instructiononly.stream` | 1 |
| `qsuu.xuls.tutorialother.science` | 1 |
| `quieghai.acl2017.org` | 1 |
| `raila1.ucoz.ru` | 1 |
| `rania.ucoz.com` | 1 |
| `rdk-saby.do.am` | 1 |
| `rdk-tuliachi.ru` | 1 |
| `realnoevremya.ru` | 1 |
| `renacpower.com` | 1 |
| `rhinospike.com` | 1 |
| `rinatnurullin.ru` | 1 |
| `rooftops.jp` | 1 |
| `ru.convdocs.org` | 1 |
| `ru.forvo.com` | 1 |
| `saba-industrial.ru` | 1 |
| `sababash.ucoz.ru` | 1 |
| `sabiylar.ru` | 1 |
| `saidash.ru` | 1 |
| `sarmangimnazia.ucoz.ru` | 1 |
| `sarmanovo.tatar.ru` | 1 |
| `sarmanyaq.ucoz.ru` | 1 |
| `sarvarova-r.ru` | 1 |
| `sborniktukai.ucoz.ru` | 1 |
| `scanmarine.ru` | 1 |
| `sfoj.kuqk.downloadcould.cricket` | 1 |
| `shaequuch.tack.io` | 1 |
| `shaidullina.ucoz.ru` | 1 |
| `shaimiev.tatarstan.ru` | 1 |
| `shariq.ru` | 1 |
| `shipki21.ucoz.ru` | 1 |
| `shkodamoda56.ru` | 1 |
| `shn.tatarstan.ru` | 1 |
| `shop-flagman.ru` | 1 |
| `singlepassinkjetprinter.com` | 1 |
| `sintex-mebel.ru` | 1 |
| `slidegur.com` | 1 |
| `slotjar.com` | 1 |
| `sobes.tatarstan.ru` | 1 |
| `social-profi.ru` | 1 |
| `sokazan2022.com` | 1 |
| `soundproof-panel.com` | 1 |
| `sovedu.ru` | 1 |
| `sovetskiy.kzn.ru` | 1 |
| `spasskiy.tatar.ru` | 1 |
| `spkarabash.ru` | 1 |
| `sr.forvo.com` | 1 |
| `srxs.kokm.instructionlike.win` | 1 |
| `sryled.com` | 1 |
| `stapico.ru` | 1 |
| `stepik.org` | 1 |
| `stroy17.ru` | 1 |
| `sv.forvo.com` | 1 |
| `syiryshsmb.890m.com` | 1 |
| `szbz.giylem.pro` | 1 |
| `tabigatzakonnary.jimdofree.com` | 1 |
| `tapart.ru` | 1 |
| `tat-i.net` | 1 |
| `tat.e-nkama.ru` | 1 |
| `tat.gossov.tatarstan.ru` | 1 |
| `tat.mineps2017.com` | 1 |
| `tat.monkazan.ru` | 1 |
| `tat.tuganbatyr.ru` | 1 |
| `tatar-islam.ru` | 1 |
| `tatar-republic.ru` | 1 |
| `tatar-syz.ru` | 1 |
| `tatar_explanatory.academic.ru` | 1 |
| `tatar_russian.academic.ru` | 1 |
| `tatarca-text.narod.ru` | 1 |
| `tatarfantast.moy.su` | 1 |
| `tatarfl.com` | 1 |
| `tatarlar.kg` | 1 |
| `tatarmacal.jimdo.com` | 1 |
| `tatarradio.ru` | 1 |
| `tatarsms.ru` | 1 |
| `tatarstan.top` | 1 |
| `tatarstan24.tv` | 1 |
| `tatgim5.narod.ru` | 1 |
| `tatmedia.tatar.ru` | 1 |
| `tatmuseum.ru` | 1 |
| `tatobzor.ru` | 1 |
| `tatsar.ru` | 1 |
| `tehno-doc.ru` | 1 |
| `tekstovoi.ru` | 1 |
| `test.kazan-kremlin.ru` | 1 |
| `tet.tatartrud.ru` | 1 |
| `th.forvo.com` | 1 |
| `tinatort.ru` | 1 |
| `tjtwatervalve.com` | 1 |
| `toi.deutsch-service.ru` | 1 |
| `tokaevo-tat.ucoz.ru` | 1 |
| `topbitcoincard.com` | 1 |
| `topslotsite.com` | 1 |
| `toyotanadia.weebly.com` | 1 |
| `tr.forvo.com` | 1 |
| `translatewiki.net` | 1 |
| `transposh.org` | 1 |
| `ttal.ggrf.downloadnow.date` | 1 |
| `ttwarm.com` | 1 |
| `tugan-tel.tatar` | 1 |
| `tuganzhir.org` | 1 |
| `tukai-crb.ru` | 1 |
| `tukay-museum.ru` | 1 |
| `tukmak.ru` | 1 |
| `tulachi.tatarstan.ru` | 1 |
| `turklang.antat.ru` | 1 |
| `turklang.net` | 1 |
| `tyk.tatar` | 1 |
| `uchoba.fondvsg.ru` | 1 |
| `udmnk.ru` | 1 |
| `ujti.wyip.manualthan.trade` | 1 |
| `ummatour.ru` | 1 |
| `umo.tatarstan.ru` | 1 |
| `uniqueleathermosaic.com` | 1 |
| `universumnutra.com` | 1 |
| `unovo.ru` | 1 |
| `urazova.ru` | 1 |
| `urok.1sept.ru` | 1 |
| `usmtech.ru` | 1 |
| `ust.tatartrud.ru` | 1 |
| `vah.kazantrud.ru` | 1 |
| `valievalf.ucoz.ru` | 1 |
| `vclouds.tech` | 1 |
| `vdzz.szpw.instructioninto.racing` | 1 |
| `vi.forvo.com` | 1 |
| `villa.bokpil.eu` | 1 |
| `vkamenka.ru` | 1 |
| `voerly.com` | 1 |
| `vospitateljam.ru` | 1 |
| `vuslon.tatartrud.ru` | 1 |
| `vztw.rmhp.downloadsuper.science` | 1 |
| `waystogainweight.com` | 1 |
| `wbash.narod.ru` | 1 |
| `weburok.com` | 1 |
| `west-fox.com` | 1 |
| `wfy.deutsch-service.ru` | 1 |
| `wiki.fondvsg.ru` | 1 |
| `wikimediafoundation.org` | 1 |
| `wordcounteronline.net` | 1 |
| `wyida.com` | 1 |
| `xacitarxan.narod.ru` | 1 |
| `xn----dtbhtbbrhebfpirq0k.xn--p1ai` | 1 |
| `xn---52-cedi9a6b5b.xn--p1ai` | 1 |
| `xn--2017-43dag9d9azbpm.xn--p1ai` | 1 |
| `xn--80aacauqblgh1aht0ach8l0c.xn--p1ai` | 1 |
| `xn--80aagie6cnnb.xn--p1ai` | 1 |
| `xn--b1adchpc2aej1ivb.xn--p1ai` | 1 |
| `xn--c1alhbkcby.xn--80asehdb` | 1 |
| `xqev.iepa.manualthan.win` | 1 |
| `yaktiyaz.ru` | 1 |
| `yaktylyk.ru` | 1 |
| `yamac.ru` | 1 |
| `yasmina-z.ucoz.ru` | 1 |
| `ygzr.qqij.docsthese.cricket` | 1 |
| `yoykem.com.tr` | 1 |
| `ypld.kgqc.docsbody.faith` | 1 |
| `yue.forvo.com` | 1 |
| `yulduz.ucoz.ru` | 1 |
| `yummy-music.timepad.ru` | 1 |
| `zainsk.tatarstan.ru` | 1 |
| `zcul.rsgm.instructionthere.bid` | 1 |
| `zdbolnica.ru` | 1 |
| `zelenodoltrud.ru` | 1 |
| `zfqy.cptd.docsthan.men` | 1 |
| `zh.forvo.com` | 1 |
| `zhengchida.com` | 1 |
| `zhivoy-dom.com` | 1 |
| `zhyt-logistics.com` | 1 |
| `znanio.ru` | 1 |
| `zolotoepero25.ru` | 1 |
