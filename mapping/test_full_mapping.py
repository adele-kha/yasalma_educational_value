import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import hashlib

import pyarrow as pa
import pyarrow.parquet as pq

import full_mapping as fm
import publish_full_mapping as pub
from pipeline import packed
from text_utils import canonical,digest,url_key


class FakeUploadAPI:
    def __init__(self):self.files={};self.corrupt=False;self.commits=0
    def create_branch(self,*args,**kwargs):pass
    def upload_file(self,**kwargs):self.files[kwargs['path_in_repo']]=Path(kwargs['path_or_fileobj']).read_bytes()
    def preupload_lfs_files(self,*args,**kwargs):pass
    def create_commit(self,*args,**kwargs):
        self.commits+=1
        for operation in kwargs['operations']:
            self.files[operation.path_in_repo]=Path(operation.path_or_fileobj).read_bytes()
    def dataset_info(self,*args,**kwargs):
        return SimpleNamespace(sha='head',siblings=[SimpleNamespace(rfilename=key,size=len(blob),
            lfs=SimpleNamespace(sha256='wrong' if self.corrupt else hashlib.sha256(blob).hexdigest())) for key,blob in self.files.items()])


class FakeGuard:
    def reason(self,record,normal):return 'golden' if record['id']=='golden' else None


class FullMappingTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.root=Path(self.directory.name)
        (self.root/'data').mkdir();self.cache=self.root/'cache';self.cache.mkdir()
        self.policy=json.loads((fm.BASE/'full_mapping_policy.json').read_text())
        self.text=' '.join(f'fundamentalword{n:04d}' for n in range(120))
        self.records=[('one','https://example.org/article',self.text),
            ('two','https://example.org/article','Another entirely different archived page content.'),
            ('three','https://other.org/unmatched','Unrelated native FineWeb source record.'),
            ('golden','https://gold.org/test','Protected original reference article.')]
        db=sqlite3.connect(self.root/'data/fineweb.sqlite')
        db.execute('CREATE TABLE fw(key TEXT,id TEXT,url TEXT,url_key TEXT,partition TEXT,hash TEXT,payload BLOB)')
        for n,(id_,url,text) in enumerate(self.records):
            db.execute('INSERT INTO fw VALUES (?,?,?,?,?,?,?)',(str(n),id_,url,url_key(url),'retained',digest(canonical(text)),packed(dict(id=id_,url=url,text=text))))
        db.execute('CREATE INDEX fw_hash ON fw(hash)');db.commit();db.close()
        self.base_patch=patch.object(fm,'BASE',self.root);self.base_patch.start()
        with patch.object(fm,'guard_for',return_value=FakeGuard()):fm.index_fineweb(self.cache,dict(policy=self.policy))
        self.matcher=fm.Matcher(self.cache,dict(policy=self.policy))

    def tearDown(self):
        self.matcher.fw.close();self.matcher.idx.close();self.base_patch.stop();self.directory.cleanup()

    def test_all_same_url_versions_are_retained(self):
        pairs=self.matcher.retrieve(dict(url='https://example.org/article'),canonical(self.text))
        self.assertEqual([(p['fwrow'],p['label']) for p in pairs],[(1,'exact_match'),(2,'same_page')])

    def test_global_exact_text_recovered_on_different_url(self):
        pairs=self.matcher.retrieve(dict(url='https://mirror.org/article'),canonical(self.text))
        self.assertEqual([(p['fwrow'],p['label']) for p in pairs],[(1,'exact_match')])

    def test_global_near_text_retrieval(self):
        changed=self.text.replace('fundamentalword0060','replacementword')
        pairs=self.matcher.retrieve(dict(url='https://mirror.org/changed'),canonical(changed))
        self.assertEqual(pairs[0]['label'],'near_match')

    def test_broad_alias_only_keeps_weak_evidence(self):
        pairs=self.matcher.retrieve(dict(url='http://www.example.org/article?utm_source=a'),'unrelated words')
        self.assertEqual({p['label'] for p in pairs},{'weak_match'})
        self.assertIsNone(pairs[0]['similarity'])

    def test_golden_native_record_never_returned(self):
        self.assertEqual(self.matcher.retrieve(dict(url='https://gold.org/test'),canonical(self.records[3][2])),[])

    def test_unmatched_is_not_fabricated(self):
        self.assertEqual(self.matcher.retrieve(dict(url='https://missing.org'),canonical('A wholly independent document')),[])

    def make_golden(self):
        folder=self.root/'golden_crawlres_fineweb';folder.mkdir(exist_ok=True)
        schema=pa.schema([('reference_id',pa.string()),('fineweb_text',pa.string()),
            ('crawl_res_text',pa.string()),('upstream_fineweb_id',pa.string()),
            ('fineweb_source_matches',pa.list_(pa.struct([('id',pa.string()),('url',pa.string()),('locator',pa.string()),('raw_text_exact',pa.bool_())]))),
            ('human_educational_value',pa.string()),('qwen_educational_value',pa.string()),('muse_educational_value',pa.string()),('match_label',pa.string())])
        rows=[dict(reference_id=f'gold-{i}',fineweb_text=f'Original gold text {i}',crawl_res_text=f'# Gold {i}',
            upstream_fineweb_id='golden',fineweb_source_matches=[],human_educational_value='Good',
            qwen_educational_value='Basic',muse_educational_value='Excellent',match_label='same_page') for i in range(1557)]
        table=pa.Table.from_pylist(rows,schema=schema);pq.write_table(table,folder/'golden.parquet')
        return table

    def test_golden_values_preserved_and_train_labels_null(self):
        original=self.make_golden()
        with patch.object(pub,'ROOT',self.root):
            formatter=pub.Formatter(self.cache,dict(policy=self.policy))
            table=formatter.test_table()
            self.assertTrue(table.select(original.column_names).equals(original))
            pair=self.matcher.retrieve(dict(url='https://example.org/article'),canonical(self.text))[0]
            row=formatter.row(dict(id='crawl',url='https://example.org/article',text='# '+self.text),'data/a:0',pair, count=2)
            self.assertEqual(row['fineweb_text'],self.text)
            self.assertEqual(row['crawl_res_text'],'# '+self.text)
            self.assertIsNone(row['human_educational_value']);self.assertIsNone(row['qwen_educational_value'])
            self.assertIsNone(row['muse_educational_value']);self.assertFalse(row['labels_transferred_to_crawl_res'])
            native=formatter.row(fwrow=3)
            self.assertEqual(native['mapping_direction'],'fineweb_only');self.assertIsNone(native['crawl_res_text'])
            self.assertEqual(native['match_label'],'not_found')
            formatter.matcher.fw.close();formatter.matcher.idx.close()

    def test_cross_source_quarantine_includes_compact_copies(self):
        db=sqlite3.connect(self.root/'data/fineweb.sqlite')
        compact=self.text.replace(' ','')
        db.execute('UPDATE fw SET hash=?,payload=? WHERE rowid=3',(digest(canonical(compact)),packed(dict(id='three',url='https://other.org/unmatched',text=compact))))
        db.commit()
        index=sqlite3.connect(self.cache/'compact.sqlite')
        index.executescript('CREATE TABLE keys(key BLOB,fwrow INTEGER,PRIMARY KEY(key,fwrow)); CREATE TABLE progress(id INTEGER,complete INTEGER); INSERT INTO progress VALUES(1,1);')
        texts={}
        for rowid,payload in db.execute('SELECT rowid,payload FROM fw'):
            from pipeline import unpacked
            normal=canonical(unpacked(payload)['text']);texts[rowid]=normal
            index.execute('INSERT INTO keys VALUES (?,?)',(fm.key_hash(digest(normal.replace(' ',''))),rowid))
        index.commit();index.close();db.close()
        inv=[dict(rowno=i,protected='golden' if i==0 else None,candidates=[]) for i in range(3)]
        pq.write_table(pa.Table.from_pylist(inv,schema=fm.INV_SCHEMA),self.cache/'a_inventory.parquet')
        fm.write_json(self.cache/'a_summary.json',dict(rows=3))
        def meta(i,url,text):return (i,(f'crawl-{i}',fm.dedup_url(url),digest(text),digest(text.replace(' ',''))))
        metadata=[meta(0,'https://crawl.org/gold',texts[1]),meta(1,'https://example.org/article',texts[2]),meta(2,'https://mirror.org/other',texts[2])]
        manifest=dict(policy=self.policy,repositories=dict(crawl=dict(files=[dict(path='data/a.parquet')])))
        with patch.object(pub,'BASE',self.root),patch.object(pub,'metadata_rows',side_effect=lambda *a:iter(metadata)):
            result=pub.close_quarantine(self.cache,manifest)
        self.assertEqual(result['crawl_records'],3)
        self.assertEqual(result['fineweb_records'],4)

    def test_verified_shards_deleted_but_failed_verification_retains_file(self):
        api=FakeUploadAPI();policy=dict(self.policy,export_row_group_rows=2,export_rows_per_file=3)
        manifest=dict(policy=policy)
        fm.write_json(self.cache/'manifest.json',manifest)
        schema=pa.schema([('match_label',pa.string()),('mapping_direction',pa.string()),('text',pa.string())])
        with patch.object(pub,'HfApi',return_value=api):
            writer=pub.RemoteWriter(self.cache,manifest,schema)
            for n in range(5):writer.add(dict(match_label='not_found',mapping_direction='crawl_only',text=f'Complete text {n}'))
            writer.finish()
            self.assertEqual(sum(item['rows'] for item in writer.receipts.values()),5)
            self.assertEqual(api.commits,1)
            self.assertEqual(len(list(self.cache.glob('upload-part-*.parquet'))),0)
            path=self.cache/'unverified.parquet';path.write_bytes(b'unverified upload')
            api.corrupt=True
            with self.assertRaises(AssertionError):writer.upload(path,'data/train/fail.parquet',1)
            self.assertTrue(path.exists())

    def test_failed_batch_verification_retains_all_exports(self):
        api=FakeUploadAPI();api.corrupt=True
        manifest=dict(policy=dict(self.policy,export_row_group_rows=1,export_rows_per_file=1))
        fm.write_json(self.cache/'manifest.json',manifest)
        schema=pa.schema([('match_label',pa.string()),('mapping_direction',pa.string())])
        with patch.object(pub,'HfApi',return_value=api):
            writer=pub.RemoteWriter(self.cache,manifest,schema)
            for _ in range(3):writer.add(dict(match_label='not_found',mapping_direction='crawl_only'))
            with self.assertRaises(AssertionError):writer.finish()
            self.assertEqual(len(list(self.cache.glob('upload-part-*.parquet'))),3)
            self.assertFalse(writer.receipts)

    def test_commit_retry_honors_retry_after(self):
        now=[100.];calls=[];sleeps=[]
        def action():
            calls.append(now[0])
            if len(calls)==1:
                response=pub.httpx.Response(429,headers={'Retry-After':'65'},request=pub.httpx.Request('POST','https://example.org/commit'))
                raise pub.HfHubHTTPError('Commit quota',response=response)
            return 'committed'
        def sleep(seconds):sleeps.append(seconds);now[0]+=seconds
        wait=self.cache/'wait.json'
        with patch.object(pub.time,'time',side_effect=lambda:now[0]),patch.object(pub.time,'sleep',side_effect=sleep):
            self.assertEqual(pub.retry_hub(action,wait),'committed')
        self.assertEqual(calls,[100.,167.]);self.assertTrue(all(0<=seconds<=30 for seconds in sleeps))
        self.assertFalse(wait.exists())


if __name__=='__main__':unittest.main()
