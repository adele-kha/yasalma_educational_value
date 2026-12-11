"""Literal leakage guards and transparent document features; no predictive models."""
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'mapping'))
import ahocorasick
from pipeline import packed, unpacked
from search_remaining import url_aliases
from search_print_urls import identity as print_identity
from text_utils import canonical, digest, visible_markdown, LINK, TAGS


def stable_priority(seed, key):
    return int.from_bytes(hashlib.blake2b(f'{seed}:{key}'.encode(),digest_size=7).digest(),'big')


def host_and_site(url):
    try: host=(urlsplit(url or '').hostname or '').casefold().removeprefix('www.')
    except ValueError: host=''
    site = 'wikipedia.org' if host.endswith('.wikipedia.org') else 'kpfu.ru' if host=='kpfu.ru' or host.endswith('.kpfu.ru') else host or '(missing)'
    return host or '(missing)',site


def dedup_url(url):
    aliases=url_aliases(url)
    node=print_identity(url)
    if node:return 'belem:'+node
    return next(iter(sorted(a for a in aliases if a.startswith('wiki:'))),None) or next(iter(sorted(a for a in aliases if a.startswith('generic:'))),None)


class LiteralGuard:
    def __init__(self, state, policy, final=False):
        self.policy=policy
        self.ids=set(state['ids']);self.aliases=set(state['aliases']);self.hashes=set()
        self.variants=[];seen=set()
        for ref,text in state['variants']:
            compact=text.replace(' ','')
            self.hashes.update([digest(text),digest(compact)])
            if compact not in seen: self.variants.append(compact);seen.add(compact)
        prefix='golden_final_' if final else 'golden_'
        width=policy[prefix+'anchor_chars'];count=policy[prefix+'anchor_count']
        anchors=defaultdict(set)
        for index,text in enumerate(self.variants):
            if len(text)<width:continue
            for step in range(count):
                pos=(len(text)-width)*step//max(1,count-1)
                anchors[text[pos:pos+width]].add(index)
        self.counts=Counter();self.automaton=ahocorasick.Automaton()
        for number,(anchor,indices) in enumerate(sorted(anchors.items())):
            if len(indices)>policy['golden_max_anchor_reference_frequency']:continue
            self.automaton.add_word(anchor,(number,tuple(indices)));self.counts.update(indices)
        if len(self.automaton):self.automaton.make_automaton()

    def reason(self, record, normal):
        if record.get('id') in self.ids:return 'protected_id'
        if url_aliases(record.get('url')) & self.aliases:return 'protected_url_alias'
        compact=normal.replace(' ','')
        if digest(normal) in self.hashes or digest(compact) in self.hashes:return 'protected_exact_text'
        hits=defaultdict(set)
        if len(self.automaton):
            for _,(anchor,indices) in self.automaton.iter(compact):
                for index in indices:hits[index].add(anchor)
        for index,matched in hits.items():
            if len(self.variants[index])>=3*self.policy['golden_anchor_chars'] and self.variants[index] in compact:
                return 'protected_partial_copy'
            needed=max(self.policy['golden_min_anchor_hits'],math.ceil(self.policy['golden_anchor_coverage']*self.counts[index]))
            if len(matched)>=needed:return 'protected_literal_passages'
        return None


class FeatureExtractor:
    def __init__(self,policy):
        self.policy=policy;terms=defaultdict(list)
        for category in ['educational','commercial','administrative','navigation','suspicious']:
            for term in policy[category+'_terms']:terms[canonical(term)].append(category)
        self.terms=ahocorasick.Automaton()
        for term,categories in terms.items():self.terms.add_word(term,(term,tuple(categories)))
        self.terms.make_automaton()

    def extract(self,record,normal):
        p=self.policy;raw=record['text'];host,site=host_and_site(record.get('url'))
        try:parsed=urlsplit(record.get('url') or '')
        except ValueError:parsed=urlsplit('')
        path=unquote(parsed.path).casefold()
        pieces=[x for x in path.split('/') if x]
        wiki=host.endswith('.wikipedia.org')
        title=unquote(parsed.path[6:]) if parsed.path.startswith('/wiki/') else parse_qs(parsed.query).get('title',[''])[0]
        namespace=canonical(title.split(':',1)[0].replace('_',' ')) if ':' in title else ''
        non_article=wiki and namespace in p['wiki_namespaces']
        hits=defaultdict(set)
        for end,(term,categories) in self.terms.iter(normal):
            begin=end-len(term)+1
            if (begin==0 or normal[begin-1]==' ') and (end+1==len(normal) or normal[end+1]==' '):
                for category in categories:hits[category].add(term)
        lines=[canonical(TAGS.sub(' ',LINK.sub(r'\1',line))) for line in raw.splitlines() if line.strip()]
        lines=[line for line in lines if line]
        counts=Counter(lines);paragraphs=[]
        for line,n in counts.items():
            if p['paragraph_min_chars']<=len(line)<=p['paragraph_max_chars']:
                key=hashlib.blake2b((host+'\0'+line).encode(),digest_size=12).hexdigest()
                paragraphs.append([key,len(line)*n])
        link_chars=sum(len(m.group(1)) for m in LINK.finditer(raw))
        alphabets=sum(c.isalpha() for c in normal)
        tatar=sum(normal.count(c) for c in 'әөүҗңһ')
        return dict(domain=host,site=site,length=len(normal),paragraphs=paragraphs,
            substantial_paragraphs=sum(len(line)>=p['substantial_paragraph_chars'] for line in lines),
            sentences=len(re.findall(r'[.!?]+(?:\s|$)',raw)),
            link_density=min(1,link_chars/max(1,len(normal))),
            repetition=1-len(counts)/max(1,len(lines)),
            short_line_fraction=sum(len(line)<p['paragraph_min_chars'] for line in lines)/max(1,len(lines)),
            educational_terms=sorted(hits['educational']),
            educational_terms_prefix=expanded_terms(normal,p),commercial_terms=sorted(hits['commercial']),
            administrative_terms=sorted(hits['administrative']),navigation_terms=sorted(hits['navigation']),
            suspicious_terms=sorted(hits['suspicious']),
            wikipedia=wiki,wiki_non_article=non_article,wiki_namespace=namespace,
            news_path=bool(set(pieces)&set(p['news_paths'])),
            administrative_path=bool(set(pieces)&set(p['administrative_paths'])),
            tt_subdomain=host.startswith('tt.') and not wiki,
            tatar_character_fraction=tatar/max(1,alphabets),language=record.get('language'),
            missing_url=not bool(record.get('url')),source=record.get('source') or '(missing)')


def expanded_terms(normal,p):
    if p.get('high_rule_expansion')!='definition_instruction':return []
    from exact_high_rules import prefix_matcher,prefix_terms
    return prefix_terms(normal,prefix_matcher(tuple(p['educational_terms'])))


def classify(features,boilerplate,quantiles,p):
    baseline=classify_baseline(features,boilerplate,quantiles,p)
    if p.get('high_rule_expansion')!='definition_instruction':return baseline
    from exact_high_rules import PRECISE_MARKERS
    if baseline['pool']=='high_candidates':
        return dict(baseline,high_candidate_tier='original')
    terms=features['educational_terms_prefix']
    result=classify_baseline(dict(features,educational_terms=terms),boilerplate,quantiles,
        dict(p,high_min_general_hits=p['expanded_min_educational_hits']))
    if result['pool']=='high_candidates':
        if len(terms)>=p['expanded_min_educational_hits'] and PRECISE_MARKERS.intersection(terms):
            result.update(high_candidate_tier='expanded',rule='definition_instruction_expansion',
                signals=result['signals']+['definition_instruction_expansion'])
        else:result.update(pool='uncertain',rule='missing_definition_instruction_marker')
    return result


def classify_baseline(features,boilerplate,quantiles,p):
    f=features;length=f['length'];unique=max(0,length-round(boilerplate*length))
    signals=[];high=none=0
    prose=(f['substantial_paragraphs']>=p['high_min_substantial_paragraphs'] or f['sentences']>=p['high_min_sentences'])
    substantial=unique>=quantiles[0]
    clean=boilerplate<p['heavy_boilerplate_fraction'] and f['link_density']<=p['high_max_link_density'] and f['repetition']<=p['high_max_repetition']
    edu=len(f['educational_terms']);commercial=len(f['commercial_terms']);admin=len(f['administrative_terms'])
    if f['domain'] in p['high_domains']:
        high+=4;signals.append('educational_domain')
    if f['domain'] in p['basic_domains']:
        high+=2;signals.append('basic_reference_domain')
    if f['wikipedia'] and not f['wiki_non_article']:
        high+=2;signals.append('wikipedia_article')
    if edu>=p['high_min_educational_hits']:
        high+=2;signals.append('educational_vocabulary')
    if substantial and prose and clean:
        high+=2;signals.append('substantial_unique_prose')
    if f['domain'] in p['exploratory_domains'] or f['domain'].endswith(('.narod.ru','.ucoz.ru')):
        signals.append('exploratory_domain')
        if edu>=p['high_min_educational_hits']:high+=1
    if commercial>=p['none_min_commercial_hits']:
        none+=3;signals.append('commercial_vocabulary')
    if admin>=p['none_min_administrative_hits'] and length<=p['none_max_prose_chars']:
        none+=3;signals.append('short_administrative_text')
    if f['news_path']:
        none+=1;signals.append('news_url_path')
        if f['domain'] in p['none_candidate_domains']:none+=1;signals.append('none_candidate_domain')
    if f['administrative_path']:
        none+=2;signals.append('administrative_url_path')
    if boilerplate>=p['heavy_boilerplate_fraction'] or f['repetition']>p['high_max_repetition']:
        none+=3;signals.append('heavy_boilerplate_or_repetition')
    if unique<=p['none_max_unique_chars'] and (f['link_density']>.2 or len(f['navigation_terms'])>=p['none_min_navigation_hits'] or f['short_line_fraction']>.6):
        none+=3;signals.append('little_unique_body_and_navigation')
    suspect=f['tt_subdomain'] or bool(f['suspicious_terms']) or (f['language'] not in [None,'tat','tt','tat_Cyrl'])
    if suspect:signals.append('possible_problematic_or_language_issue')
    high_source=(f['domain'] in p['high_domains'] or f['domain'] in p['basic_domains'] or
        (f['wikipedia'] and not f['wiki_non_article']) or edu>=p['high_min_general_hits'] or
        ('exploratory_domain' in signals and edu>=p['high_min_educational_hits']))
    strong_high=high>=4 and high_source and substantial and prose and clean and not f['wiki_non_article']
    strong_none=none>=3
    if suspect or (strong_high and strong_none):pool='uncertain';rule='conflicting_or_suspect'
    elif strong_high:
        pool='high_candidates'
        rule='educational_domain:'+f['domain'] if f['domain'] in p['high_domains'] else 'wikipedia' if f['wikipedia'] else 'reference_domain' if f['domain'] in p['basic_domains'] else 'educational_content'
    elif strong_none:
        pool='none_candidates'
        rule='commercial' if 'commercial_vocabulary' in signals else 'boilerplate' if 'heavy_boilerplate_or_repetition' in signals else 'administrative' if 'short_administrative_text' in signals or 'administrative_url_path' in signals else 'navigation_or_news'
    else:pool='uncertain';rule='weak_or_unresolved_signals'
    return dict(pool=pool,rule=rule,high_score=high,none_score=none,signals=signals,
        boilerplate_fraction=boilerplate,unique_body_chars=unique,
        length_bin='short' if length<=quantiles[0] else 'medium' if length<=quantiles[1] else 'long')
