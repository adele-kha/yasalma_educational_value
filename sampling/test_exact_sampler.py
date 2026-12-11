import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

import sample_exact_crawlres as exact
from crawlres_features import FeatureExtractor, classify, classify_baseline
from exact_high_rules import prefix_matcher, prefix_terms


class ExactSamplerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.p=exact.load_policy(Path(__file__).parent/'configs/crawlres_10k_exact.json')

    def tearDown(self):self.temp.cleanup()

    def row(self,index=0,label='exact_match',partition='retained'):
        url=f'https://example.org/article/{index}'
        original=dict(id=f'crawl-{index}',url=url,source='original-source',language='tat')
        text='Фән нәрсә ул? Мәсәлән, атом.'+str(index)
        markdown='# Фән нәрсә ул?\n\nМәсәлән, **атом**.'+str(index)
        return dict(fineweb_id=f'fw-{index}',fineweb_text=text,fineweb_urls=[url],
            upstream_fineweb_id=f'fw-{index}',upstream_fineweb_url=url,
            crawl_res_id=original['id'],crawl_res_url=url,crawl_res_text=markdown,
            crawl_res_locator=f'data/raw.parquet:{index}',crawl_res_metadata_json=json.dumps(original),
            fineweb_partition=partition,match_label=label,mapping_direction='paired')

    def test_exact_validation_preserves_both_full_texts_and_original_metadata(self):
        row=self.row();record,normal=exact.exact_record(row,'data/train/000000.parquet:0',self.p)
        self.assertEqual(record['text'],row['crawl_res_text'])
        self.assertEqual(record['fineweb_text'],row['fineweb_text'])
        self.assertEqual(record['source'],'original-source')
        self.assertEqual(normal,exact.canonical(row['fineweb_text']))
        for label in ['same_page','near_match','weak_match','not_found']:
            with self.assertRaises(ValueError):exact.exact_record(self.row(label=label),'bad',self.p)
        row['fineweb_text']='Different article'
        with self.assertRaises(ValueError):exact.exact_record(row,'bad',self.p)

    def test_profile_filters_nonexact_reserves_native_test_and_resumes(self):
        rows=[self.row(0),self.row(1,'same_page'),self.row(2,partition='test'),self.row(3,'weak_match')]
        source=self.root/'source.parquet';pq.write_table(pa.Table.from_pylist(rows),source)
        cache=self.root/'cache';(cache/'shards').mkdir(parents=True)
        (cache/'protected.json.zlib').write_bytes(exact.packed(dict(ids=[],aliases=[],variants=[],golden_ids=0)))
        class FS:
            calls=0
            def open(self,*args,**kwargs):FS.calls+=1;return source.open('rb')
        exact.init_profile(str(cache),self.p)
        manifest=dict(policy=self.p);file=dict(path='data/train/000000.parquet')
        with patch.object(exact,'HfFileSystem',FS):
            result=exact.profile_shard((file,str(cache),manifest))
            again=exact.profile_shard((file,str(cache),manifest))
        self.assertEqual(result,again);self.assertEqual(FS.calls,1)
        self.assertEqual(result['rows'],4);self.assertEqual(result['exact_pair_rows'],2)
        db=sqlite3.connect(cache/'shards/000000.sqlite')
        docs=db.execute('SELECT rowno,excluded,payload FROM docs ORDER BY rowno').fetchall();db.close()
        self.assertEqual([row[0] for row in docs],[0,2])
        self.assertIsNone(docs[0][1]);self.assertIsNotNone(docs[0][2])
        self.assertEqual(docs[1][1],'reserved_native_fineweb_test');self.assertIsNone(docs[1][2])

    def test_literal_suffix_boundaries(self):
        matcher=prefix_matcher(('формула','дип атала','ул'))
        self.assertEqual(prefix_terms('формулалар дип атала',matcher),['дип атала','формула'])
        self.assertEqual(prefix_terms('антиформула формула2 дип аталалар уллар',matcher),[])

    def test_expansion_preserves_core_and_quality_gates(self):
        f=FeatureExtractor(self.p).extract(dict(text='Фән.',url='https://example.org/lesson'), 'фән')
        f.update(length=2000,substantial_paragraphs=3,sentences=8,link_density=0,repetition=0,
            educational_terms=[],educational_terms_prefix=['формула','теорема'],commercial_terms=[],
            administrative_terms=[],navigation_terms=[],suspicious_terms=[],language='tat')
        self.assertEqual(classify_baseline(f,0,[579,1299],self.p)['pool'],'uncertain')
        result=classify(f,0,[579,1299],self.p)
        self.assertEqual((result['pool'],result['high_candidate_tier']),('high_candidates','expanded'))
        for change in [dict(tt_subdomain=True),dict(language='rus'),dict(link_density=.9),
                       dict(length=100),dict(repetition=.9),dict(educational_terms_prefix=['мәктәп','фән'])]:
            self.assertNotEqual(classify(dict(f,**change),0,[579,1299],self.p)['pool'],'high_candidates')
        core=dict(f,domain=self.p['high_domains'][0],educational_terms_prefix=[])
        self.assertEqual(classify(core,0,[579,1299],self.p)['high_candidate_tier'],'original')


if __name__=='__main__':unittest.main()
