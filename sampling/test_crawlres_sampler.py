import json
from pathlib import Path
import tempfile
import unittest
import sqlite3
import random

from crawlres_features import ROOT, LiteralGuard, FeatureExtractor, classify, stable_priority
from sample_crawlres import NearDuplicates, catalog, paragraph_profile, classify_corpus, select, eligible_features, database
from pipeline import packed, write_json
from text_utils import digest
from search_remaining import url_aliases
from text_utils import canonical, visible_markdown


class CrawlresSamplerTests(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((ROOT/'sampling/configs/crawlres_10k.json').read_text())

    def guard(self,text='',url=None):
        return LiteralGuard(dict(ids=['protected-id'],aliases=sorted(url_aliases(url)),
            variants=[('gold',canonical(text))] if text else []),self.p)

    def test_golden_url_and_exact_compact_aliases(self):
        guard=self.guard('An educational reference document.', 'https://belem.ru/node/42')
        self.assertEqual(guard.reason({'url':'http://www.belem.ru/node/42?utm_source=x'},'unrelated'),'protected_url_alias')
        self.assertEqual(guard.reason({},canonical('Aneducational reference document')),'protected_exact_text')
        self.assertEqual(guard.reason({'id':'protected-id'},'other'),'protected_id')

    def test_literal_partial_copy_rejected(self):
        text=' '.join(f'longword{n} lessoncontent{n}' for n in range(200))
        guard=self.guard(text)
        self.assertIn(guard.reason({},canonical('new header '+text+' new footer')),['protected_partial_copy','protected_literal_passages'])
        self.assertIsNone(guard.reason({},canonical('Completely unrelated example with other vocabulary')))

    def test_tt_prefix_routes_to_uncertain_not_none(self):
        record={'text':'Заказ цена доставка товар. '*60,'url':'https://tt.example.com/product/1','language':'tat'}
        f=FeatureExtractor(self.p).extract(record,visible_markdown(record['text']))
        c=classify(f,0,[100,2000],self.p)
        self.assertEqual(c['pool'],'uncertain')
        self.assertIn('possible_problematic_or_language_issue',c['signals'])

    def test_domain_name_does_not_suffice_for_high(self):
        record={'text':'Котлыйбыз! Бәйрәм бүген.','url':'https://giylem.tatar/archives/7'}
        f=FeatureExtractor(self.p).extract(record,visible_markdown(record['text']))
        self.assertNotEqual(classify(f,0,[500,2000],self.p)['pool'],'high_candidates')

    def test_distinct_commercial_signals_do_not_count_repetitions(self):
        record={'text':'Цена цена цена.','url':'https://example.com/1'}
        f=FeatureExtractor(self.p).extract(record,visible_markdown(record['text']))
        self.assertEqual(f['commercial_terms'],['цена'])

    def test_wikipedia_namespace_not_high(self):
        record={'text':('Мәсәлән тәҗрибә нәтиҗәдә формула. '*20)+'\n\n'+('Билгеләмә аңлата сәбәбе. '*20),
            'url':'https://tt.wikipedia.org/wiki/Калып:Тест'}
        f=FeatureExtractor(self.p).extract(record,visible_markdown(record['text']))
        self.assertTrue(f['wiki_non_article'])
        self.assertNotEqual(classify(f,0,[100,2000],self.p)['pool'],'high_candidates')

    def test_near_duplicate_copy_rejected(self):
        near=NearDuplicates(self.p)
        normal=canonical(' '.join(f'word{n}' for n in range(300)))
        index,item=near.check(normal);self.assertIsNone(index);near.add(item)
        index,_=near.check(normal+' extra ending words')
        self.assertEqual(index,0)
        index,_=near.check(canonical(' '.join(f'other{n}' for n in range(300))))
        self.assertIsNone(index)

    def test_random_priority_is_stable_and_seeded(self):
        self.assertEqual(stable_priority(42,'x'),stable_priority(42,'x'))
        self.assertNotEqual(stable_priority(42,'x'),stable_priority(43,'x'))

    def test_local_end_to_end_quarantine_and_sampling(self):
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory);(cache/'shards').mkdir();p=dict(self.p)
            p.update(output_dir=str(cache/'output'),domain_cap_fraction=.5,
                pools=dict(high_candidates=4,none_candidates=4,uncertain=3,random_control=1))
            p['high_domains']=[*p['high_domains'],'high.example']
            (cache/'protected.json.zlib').write_bytes(packed(dict(ids=[],aliases=[],variants=[])))
            manifest=dict(policy=p,crawl=dict(files=[dict(path='data/test.parquet')]))
            db=sqlite3.connect(cache/'shards/test.sqlite')
            db.executescript('''CREATE TABLE docs(rowno INTEGER PRIMARY KEY,loc TEXT,id TEXT,urlkey TEXT,
                domain TEXT,site TEXT,source TEXT,hash TEXT,compact_hash TEXT,length INTEGER,
                priority INTEGER,excluded TEXT,features BLOB,payload BLOB);
                CREATE TABLE checkpoint(id INTEGER,next_row INTEGER,complete INTEGER,summary TEXT);''')
            extractor=FeatureExtractor(p);rng=random.Random(5)
            for index in range(45):
                kind=['high','none','uncertain'][index%3]
                body=' '.join(''.join(rng.choices('abcdefghijklmnopqrstuv',k=12)) for n in range(120))
                text=('Мәсәлән формула билгеләмә тәҗрибә. '+body+'.\n\n'+body+'.') if kind=='high' else ('Цена доставка купить товар. '+body) if kind=='none' else body
                if kind=='high':text+='\n\nShared repeated footer information for all educational example pages.'
                host='high.example' if kind=='high' else f'none{index%5}.example' if kind=='none' else f'tt.unknown{index}.example'
                record=dict(id=str(index),url='https://'+host+'/'+str(index),text=text,source='fixture',language='tat')
                normal=visible_markdown(text);f=extractor.extract(record,normal);loc=f'data/test.parquet:{index}'
                blocked='fixture_protected' if index==0 else None
                key='shared-protected-page' if index in [0,1] else str(index)
                db.execute('INSERT INTO docs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (index,loc,str(index),key,f['domain'],f['site'],'fixture',digest(normal),digest(normal.replace(' ','')),
                    len(normal),stable_priority(p['seed'],loc),blocked,packed(f),packed(record)))
            db.execute('INSERT INTO checkpoint VALUES (1,45,1,?)',(json.dumps({'rows':45}),));db.commit();db.close()
            db=catalog(cache,manifest)
            for hash_,priority in db.execute('SELECT hash,priority FROM eligible'):
                self.assertEqual(priority,stable_priority(p['seed'],'deduplicated:'+hash_))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM documents WHERE excluded IS NOT NULL').fetchone()[0],2)
            paragraph_profile(db,cache,manifest);classify_corpus(db,cache,manifest)
            self.assertGreater(db.execute("SELECT boilerplate FROM eligible WHERE loc='data/test.parquet:3'").fetchone()[0],0)
            select(db,cache,manifest)
            rows=json.loads((cache/'output/sample.json').read_text())
            self.assertEqual(len(rows),12)
            self.assertFalse({'0','1'} & {r['id'] for r in rows})
            self.assertTrue(all(len(r['text'])>100 for r in rows))
            self.assertEqual(len({r['normalized_text_sha256'] for r in rows}),12)
            db.close()

    def test_feature_iteration_does_not_pin_global_write_log(self):
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory);(cache/'shards').mkdir()
            source=sqlite3.connect(cache/'shards/test.sqlite')
            source.execute('CREATE TABLE docs(rowno INTEGER,loc TEXT,features BLOB)')
            source.executemany('INSERT INTO docs VALUES (?,?,?)',[(n,f'data/test.parquet:{n}',packed({'n':n})) for n in range(5)])
            source.commit();source.close()
            db=database(cache/'global.sqlite')
            db.executescript('CREATE TABLE eligible(loc TEXT PRIMARY KEY); CREATE TABLE writes(n INTEGER);')
            db.executemany('INSERT INTO eligible VALUES (?)',[(f'data/test.parquet:{n}',) for n in range(5)]);db.commit()
            for loc,f in eligible_features(db,cache,dict(crawl=dict(files=[dict(path='data/test.parquet')]))):
                db.execute('INSERT INTO writes VALUES (?)',(f['n'],));db.commit()
                result=db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
                self.assertEqual(result[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM writes').fetchone()[0],5)
            db.close()


if __name__=='__main__':unittest.main()
