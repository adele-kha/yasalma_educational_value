"""Literal definition/instruction expansion approved for exact-pair sampling."""
from functools import lru_cache
import ahocorasick

PRECISE_MARKERS = {'нәрсә ул','дип атала','билгеләмә','күнегү','бирем','исәплә','исбатла',
    'теорема','формула','определение','упражнение','доказательство'}

@lru_cache(maxsize=8)
def prefix_matcher(terms):
    matcher=ahocorasick.Automaton()
    for term in set(terms):matcher.add_word(term,term)
    matcher.make_automaton()
    return matcher

def prefix_terms(normal,matcher):
    found=set()
    for end,term in matcher.iter(normal):
        start=end-len(term)+1
        if start and normal[start-1]!=' ':continue
        if end+1==len(normal) or normal[end+1]==' ':found.add(term);continue
        if ' ' not in term and len(term)>=4:
            stop=normal.find(' ',end+1)
            tail=normal[end+1:stop if stop>=0 else len(normal)]
            if tail.isalpha():found.add(term)
    return sorted(found)
