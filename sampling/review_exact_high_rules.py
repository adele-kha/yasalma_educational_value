"""Aggregate rule diagnostics; no sample draw, LLM inference, or Hub writes."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sqlite3

import ahocorasick
from huggingface_hub import HfFileSystem

from sample_exact_crawlres import ROOT, REPORT, read_remote, save
from crawlres_features import FeatureExtractor, classify_baseline as classify
from pipeline import unpacked, read_json
from text_utils import canonical, visible_markdown

STRONG_MARKERS = {'нәрсә ул','дип атала','аңлата','аңлату','билгеләмә','күнегү','бирем','тәҗрибә',
    'мәсьәлә','чишелеш','сораулар','исәплә','исбатла','определение','упражнение','задача','решение','доказательство'}
PRECISE_MARKERS = {'нәрсә ул','дип атала','билгеләмә','күнегү','бирем','исәплә','исбатла',
    'теорема','формула','определение','упражнение','доказательство'}
VARIANTS = [
    dict(name='baseline',general=4),
    dict(name='general_3',general=3),
    dict(name='general_2',general=2),
    dict(name='general_2_strong_marker',general=2,marker=True),
    dict(name='prefix_4',general=4,prefix=True),
    dict(name='prefix_3',general=3,prefix=True),
    dict(name='prefix_2',general=2,prefix=True),
    dict(name='prefix_2_strong_marker',general=2,prefix=True,marker=True),
    dict(name='prefix_2_strong_marker_no_news_path',general=2,prefix=True,marker=True,no_news=True),
    dict(name='university_subdomains',general=4,subdomains=True),
    dict(name='trusted_short_explanations',general=4,trusted_short=True),
    dict(name='prefix_2_marker_trusted_short',general=2,prefix=True,marker=True,trusted_short=True),
    dict(name='baseline_plus_general2_marker',general=2,marker=True,baseline_union=True),
    dict(name='baseline_plus_prefix3_precise',general=3,prefix=True,precise=True,baseline_union=True),
    dict(name='baseline_plus_prefix2_precise',general=2,prefix=True,precise=True,baseline_union=True),
    dict(name='baseline_plus_prefix2_precise_no_news',general=2,prefix=True,precise=True,baseline_union=True,no_news=True),
]


def prefix_matcher(terms):
    matcher=ahocorasick.Automaton()
    for term in set(terms):matcher.add_word(term,term)
    matcher.make_automaton();return matcher


def prefix_terms(normal,matcher):
    found=set()
    for end,term in matcher.iter(normal):
        start=end-len(term)+1
        if start and normal[start-1]!=' ':continue
        if end+1==len(normal) or normal[end+1]==' ':found.add(term);continue
        if ' ' not in term and len(term)>=4:
            stop=normal.find(' ',end+1);tail=normal[end+1:stop if stop>=0 else len(normal)]
            if tail.isalpha():found.add(term)
    return sorted(found)


def evaluate(f,boiler,q,p,variant,prefixed,subdomains):
    features=dict(f);settings=dict(p,high_min_general_hits=variant['general'])
    if variant.get('prefix'):features['educational_terms']=prefixed
    if variant.get('subdomains'):settings['exploratory_domains']=p['exploratory_domains']+subdomains
    result=classify(features,boiler,q,settings)
    if variant.get('marker') and result['pool']=='high_candidates' and not STRONG_MARKERS.intersection(features['educational_terms']):
        result['pool']='uncertain'
    if variant.get('precise') and result['pool']=='high_candidates' and not PRECISE_MARKERS.intersection(features['educational_terms']):
        result['pool']='uncertain'
    if variant.get('no_news') and result['pool']=='high_candidates' and f['news_path']:result['pool']='uncertain'
    if variant.get('trusted_short') and f['domain'] in p['high_domains']:
        unique=max(0,f['length']-round(boiler*f['length']))
        suspect=f['tt_subdomain'] or f['suspicious_terms'] or f['language'] not in [None,'tat','tt','tat_Cyrl']
        clean=boiler<p['heavy_boilerplate_fraction'] and f['link_density']<=p['high_max_link_density'] and f['repetition']<=p['high_max_repetition']
        if unique>=300 and (f['substantial_paragraphs']>=1 or f['sentences']>=3) and clean and not suspect and result['none_score']<3 and not f['wiki_non_article']:
            result['pool']='high_candidates'
    if variant.get('baseline_union') and classify(f,boiler,q,p)['pool']=='high_candidates':result['pool']='high_candidates'
    return result


def blockers(f,boiler,q,p,c):
    edu=len(f['educational_terms']);unique=max(0,f['length']-round(boiler*f['length']))
    source=(f['domain'] in p['high_domains'] or f['domain'] in p['basic_domains'] or
        f['wikipedia'] and not f['wiki_non_article'] or edu>=p['high_min_general_hits'] or
        (f['domain'] in p['exploratory_domains'] or f['domain'].endswith(('.narod.ru','.ucoz.ru'))) and edu>=p['high_min_educational_hits'])
    tests=dict(no_source_or_four_keyword_gate=not source,below_length_floor=unique<q[0],
        insufficient_paragraphs_or_sentences=not(f['substantial_paragraphs']>=p['high_min_substantial_paragraphs'] or f['sentences']>=p['high_min_sentences']),
        excessive_links=f['link_density']>p['high_max_link_density'],excessive_repetition=f['repetition']>p['high_max_repetition'],
        heavy_boilerplate=boiler>=p['heavy_boilerplate_fraction'],
        suspect_or_language=f['tt_subdomain'] or bool(f['suspicious_terms']) or f['language'] not in [None,'tat','tt','tat_Cyrl'],
        none_signal_conflict=c['none_score']>=3,nonarticle_wikipedia=f['wiki_non_article'])
    failed=[name for name,value in tests.items() if value]
    assert (not failed)==(c['pool']=='high_candidates')
    return failed


def main():
    cache=ROOT/'sampling/cache/crawlres_10k_exact';manifest=read_json(cache/'manifest.json');p=manifest['policy']
    q=read_json(cache/'population.json')['length_quantiles'];db=sqlite3.connect(f'file:{cache}/catalog.sqlite?mode=ro',uri=True)
    domains=dict(db.execute('SELECT domain,COUNT(*) FROM eligible GROUP BY domain'))
    subdomains=[host for host in domains if any(host.endswith('.'+root) for root in p['exploratory_domains'])]
    frequent=dict(db.execute('SELECT key,n FROM paragraphs WHERE n>=?',(p['boilerplate_min_documents'],)))
    matcher=prefix_matcher(p['educational_terms']);pools={v['name']:Counter() for v in VARIANTS}
    sites={v['name']:Counter() for v in VARIANTS};fails=Counter();single=Counter();hits=Counter();seen=0
    for file in manifest['crawl']['files']:
        low=file['path']+':';high=file['path']+';'
        eligible={loc:(boiler,pool) for loc,boiler,pool in db.execute('SELECT loc,boilerplate,pool FROM eligible WHERE loc>=? AND loc<?',(low,high))}
        source=sqlite3.connect(f'file:{cache}/shards/{Path(file["path"]).stem}.sqlite?mode=ro',uri=True)
        for loc,features,payload in source.execute('SELECT loc,features,payload FROM docs WHERE features IS NOT NULL'):
            if loc not in eligible:continue
            f=unpacked(features);record=unpacked(payload);boiler,expected=eligible[loc]
            prefixed=prefix_terms(canonical(record['fineweb_text']),matcher)
            base=classify(f,boiler,q,p)
            failed=blockers(f,boiler,q,p,base);fails.update(failed)
            if len(failed)==1:single[failed[0]]+=1
            hits[(len(f['educational_terms']),len(prefixed))]+=1
            for variant in VARIANTS:
                c=evaluate(f,boiler,q,p,variant,prefixed,subdomains);pools[variant['name']][c['pool']]+=1
                if c['pool']=='high_candidates':sites[variant['name']][f['site']]+=1
            seen+=1
            if seen%20000==0:print(f'Reviewed aggregate features: {seen:,}',flush=True)
        source.close()
    # Human-label calibration is descriptive on an already inspected golden
    # set. Evaluate all reference plain texts and the exact Markdown subset
    # separately, avoiding transferred labels on non-equivalent Markdown.
    fields=['fineweb_text','fineweb_urls','upstream_fineweb_url','crawl_res_text','crawl_res_url','match_label','human_educational_value']
    golden=read_remote(HfFileSystem(),p['mapped_repo'],p['mapped_revision'],'data/test/golden.parquet',fields)
    extractor=FeatureExtractor(p);calibration={scope:{v['name']:Counter() for v in VARIANTS} for scope in ['golden_plain','golden_exact_markdown']}
    for row in golden:
        for scope in calibration:
            if scope=='golden_exact_markdown' and row['match_label']!='exact_match':continue
            text=row['fineweb_text'] if scope=='golden_plain' else row['crawl_res_text']
            url=(row['upstream_fineweb_url'] or next(iter(row['fineweb_urls']),None)) if scope=='golden_plain' else row['crawl_res_url']
            normal=canonical(text) if scope=='golden_plain' else visible_markdown(text)
            f=extractor.extract(dict(text=text,url=url),normal)
            threshold=max(p['boilerplate_min_documents'],math.ceil(domains.get(f['domain'],0)*p['boilerplate_domain_fraction']))
            boiler=min(1,sum(size for key,size in f['paragraphs'] if frequent.get(key,0)>=threshold)/max(1,f['length']))
            prefixed=prefix_terms(normal,matcher)
            for variant in VARIANTS:
                if evaluate(f,boiler,q,p,variant,prefixed,subdomains)['pool']=='high_candidates':
                    calibration[scope][variant['name']][row['human_educational_value'] or 'disagreement']+=1
    cap=math.floor(sum(p['pools'].values())*p['domain_cap_fraction']);result=[]
    for variant in VARIANTS:
        name=variant['name'];entry=dict(variant=variant,pools=dict(pools[name]),
            high_upper_bound_after_domain_caps=sum(min(n,cap,p['wikipedia_cap'] if site=='wikipedia.org' else cap) for site,n in sites[name].items()),
            top_high_sites=sites[name].most_common(12),human_calibration={})
        for scope in calibration:
            c=calibration[scope][name];known=sum(c.values())-c['disagreement']
            entry['human_calibration'][scope]=dict(selected=sum(c.values()),labels=dict(c),
                basic_or_higher=sum(c[label] for label in ['Basic','Good','Excellent']),good_excellent=c['Good']+c['Excellent'],
                basic_or_higher_percent=100*sum(c[label] for label in ['Basic','Good','Excellent'])/known if known else None,
                good_excellent_percent=100*(c['Good']+c['Excellent'])/known if known else None)
        result.append(entry)
    report=dict(eligible=seen,blockers=dict(fails),single_blockers=dict(single),variants=result,
        method='Automated aggregate diagnostics only; no records sampled, no LLM calls, no Hub modifications. Golden calibration is exploratory, not held-out validation.')
    save(REPORT/'high_rule_review.json',report)
    lines=['# Exact-population high-rule review','',report['method'],'',f'Eligible documents: {seen:,}.','',
        '| Rule | High candidates | Upper bound after site caps | None candidates | Golden plain: Basic+ / Good+ | Exact golden Markdown: Basic+ / Good+ |','|---|---:|---:|---:|---|---|']
    for entry in result:
        def cell(scope):
            c=entry['human_calibration'][scope]
            return f'{c["basic_or_higher"]}/{c["selected"]} / {c["good_excellent"]}/{c["selected"]}'
        lines.append(f'| {entry["variant"]["name"]} | {entry["pools"].get("high_candidates",0):,} | {entry["high_upper_bound_after_domain_caps"]:,} | {entry["pools"].get("none_candidates",0):,} | {cell("golden_plain")} | {cell("golden_exact_markdown")} |')
    lines+=['','Caps are upper bounds before shared-pool allocation, random controls, denser exclusions and near-duplicate rejection.','',
        'Keyword-prefix variants recognize alphabetic suffixes after existing single-word educational terms of at least four characters; phrases retain exact boundaries. Strong markers use a predefined subset of existing definition/instruction terms. None/suspect/cleanliness gates are unchanged.','',
        'Trusted-short variants admit only original high_domains with ≥300 unique characters, ≥1 substantial paragraph or ≥3 sentences, clean text and no strong None/suspect signals.','',
        '## Baseline blockers (overlapping)','']
    lines += [f'- {key}: {value:,}; sole blocker: {single[key]:,}' for key,value in fails.most_common()]
    (REPORT/'high_rule_review.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps([dict(name=e['variant']['name'],high=e['pools'].get('high_candidates',0),capped=e['high_upper_bound_after_domain_caps']) for e in result],indent=2))


if __name__=='__main__':main()
