"""Stage, audit and atomically publish the full train/golden-test alignment."""
from collections import Counter
from datetime import datetime,timezone
from concurrent.futures import ProcessPoolExecutor
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi,CommitOperationAdd,CommitOperationCopy,CommitOperationDelete
from huggingface_hub.errors import HfHubHTTPError

from full_mapping import BASE,ROOT,prepare,read_json,write_json,unpacked,digest_bytes,Matcher,source_records,key_hash,db_open
from text_utils import canonical,digest
from crawlres_features import dedup_url


def retry_hub(action,wait_path=None):
    """Honor commit Retry-After without retrying failed whole export runs."""
    failures=0
    while True:
        if wait_path and wait_path.exists():
            deadline=read_json(wait_path)['retry_at_unix']
            while time.time()<deadline:time.sleep(max(0,min(30,deadline-time.time())))
        try:
            result=action()
            if wait_path:wait_path.unlink(missing_ok=True)
            return result
        except (HfHubHTTPError,httpx.TransportError) as error:
            response=getattr(error,'response',None)
            status=response.status_code if response is not None else None
            if status is not None and status!=429 and status<500:raise
            failures+=1
            header=response.headers.get('Retry-After') if response is not None else None
            delay=float(header)+2 if header and header.isdigit() else 300 if status==429 else min(300,30*2**min(failures-1,4))
            deadline=time.time()+delay
            state=dict(status=status,retry_at_unix=deadline,
                retry_at_utc=datetime.fromtimestamp(deadline,timezone.utc).isoformat(),
                message=str(error)[:600])
            print(f'Hub request delayed until {state["retry_at_utc"]}: HTTP {status or "transport error"}',flush=True)
            if wait_path:write_json(wait_path,state)
            else:
                while time.time()<deadline:time.sleep(max(0,min(30,deadline-time.time())))


def inventories(cache,m):
    for file in m['repositories']['crawl']['files']:
        stem=Path(file['path']).stem;path=cache/(stem+'_inventory.parquet')
        if not path.exists():raise ValueError('Incomplete alignment: '+file['path'])
        summary=read_json(cache/(stem+'_summary.json'))
        if pq.ParquetFile(path).metadata.num_rows!=summary['rows']:raise ValueError('Inventory count mismatch')
        yield file,summary['rows'],path


def metadata_rows(cache,file,n):
    stem=Path(file['path']).stem
    db=sqlite3.connect(ROOT/'sampling/cache/crawlres_10k/shards'/(stem+'.sqlite'))
    rows=iter(db.execute('SELECT rowno,id,urlkey,hash,compact_hash FROM docs ORDER BY rowno'));current=next(rows,None)
    restored=sqlite3.connect(cache/(stem+'_restored.sqlite'))
    for rowno in range(n):
        if current and current[0]==rowno:
            yield rowno,current[1:];current=next(rows,None)
        else:
            record=unpacked(restored.execute('SELECT payload FROM records WHERE rowno=?',(rowno,)).fetchone()[0])
            # Empty visible text must not connect every empty extraction into
            # one quarantine component merely through the empty-string hash.
            yield rowno,(record.get('id'),dedup_url(record.get('url')),None,None)
    db.close();restored.close()


def compact_part(task):
    cache,start,end=task;cache=Path(cache);path=cache/f'compact-{start}.parquet'
    if path.exists():return str(path)
    db=sqlite3.connect(f'file:{BASE}/data/fineweb.sqlite?mode=ro',uri=True)
    schema=pa.schema([('key',pa.binary(12)),('fwrow',pa.int64())]);temp=path.with_suffix('.tmp')
    writer=pq.ParquetWriter(temp,schema,compression='zstd');rows=[]
    for rowid,payload in db.execute('SELECT rowid,payload FROM fw WHERE rowid>=? AND rowid<?',(start,end)):
        record=unpacked(payload);text=canonical(record['text']).replace(' ','')
        rows.append(dict(key=key_hash(digest(text)),fwrow=rowid))
        if record.get('id'):rows.append(dict(key=key_hash('id:'+record['id']),fwrow=rowid))
        if len(rows)>=5000:writer.write_table(pa.Table.from_pylist(rows,schema=schema));rows.clear()
    if rows:writer.write_table(pa.Table.from_pylist(rows,schema=schema))
    writer.close();temp.replace(path);db.close();return str(path)


def compact_index(cache,m):
    db=db_open(cache/'compact.sqlite')
    db.executescript('CREATE TABLE IF NOT EXISTS keys(key BLOB,fwrow INTEGER,PRIMARY KEY(key,fwrow)) WITHOUT ROWID; CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY,complete INTEGER);')
    if db.execute('SELECT 1 FROM progress WHERE id=1 AND complete=1').fetchone():db.close();return
    fw=sqlite3.connect(f'file:{BASE}/data/fineweb.sqlite?mode=ro',uri=True)
    maximum=fw.execute('SELECT MAX(rowid) FROM fw').fetchone()[0];fw.close()
    workers=m['policy']['workers'];width=(maximum+workers-1)//workers
    tasks=[(str(cache),start,min(maximum+1,start+width)) for start in range(1,maximum+1,width)]
    with ProcessPoolExecutor(max_workers=workers) as executor:parts=list(executor.map(compact_part,tasks))
    ordered=pq.read_table(parts).sort_by([('key','ascending'),('fwrow','ascending')])
    for batch in ordered.to_batches(max_chunksize=10000):
        db.executemany('INSERT OR IGNORE INTO keys VALUES (?,?)',[(row['key'],row['fwrow']) for row in batch.to_pylist()]);db.commit()
    db.execute('INSERT OR REPLACE INTO progress VALUES(1,1)');db.commit();db.close()
    for path in parts:Path(path).unlink()


def close_quarantine(cache,m):
    summary_path=cache/'quarantine.json'
    if summary_path.exists():return read_json(summary_path)
    compact_index(cache,m)
    compact_db=sqlite3.connect(f'file:{cache}/compact.sqlite?mode=ro',uri=True)
    fw=sqlite3.connect(f'file:{BASE}/data/fineweb.sqlite?mode=ro',uri=True)
    index=sqlite3.connect(f'file:{cache}/retrieval.sqlite?mode=ro',uri=True)
    maximum=fw.execute('SELECT MAX(rowid) FROM fw').fetchone()[0]
    blocked_fw=bytearray(maximum+1);blocked={};ids=set();urls=set();hashes=set();compacts=set()
    layout=list(inventories(cache,m))
    def protect(values):
        id_,url,hashed,compact=values
        if id_:ids.add(id_)
        if url:urls.add(url)
        if hashed:hashes.add(hashed)
        if compact:compacts.add(compact)
    for file,n,path in layout:
        stem=Path(file['path']).stem;bits=bytearray(n)
        for batch in pq.ParquetFile(path).iter_batches(columns=['rowno','protected']):
            for row in batch.to_pylist():
                if row['protected']:bits[row['rowno']]=1
        blocked[stem]=bits
        for rowno,values in metadata_rows(cache,file,n):
            if bits[rowno]:protect(values)
    fw_pending={r[0] for r in index.execute('SELECT fwrow FROM blocked')}
    processed_hash=set();processed_url=set();processed_compact=set();processed_ids=set();iteration=0
    while True:
        iteration+=1;changed_crawl=changed_fw=0
        for rowid in sorted(fw_pending):
            if blocked_fw[rowid]:continue
            blocked_fw[rowid]=1;changed_fw+=1
            id_,url,hashed,payload=fw.execute('SELECT id,url,hash,payload FROM fw WHERE rowid=?',(rowid,)).fetchone()
            normal=canonical(unpacked(payload)['text'])
            protect((id_,dedup_url(url),hashed,digest(normal.replace(' ',''))))
        for file,n,path in layout:
            bits=blocked[Path(file['path']).stem]
            for rowno,values in metadata_rows(cache,file,n):
                if bits[rowno]:continue
                id_,url,hashed,compact=values
                if (id_ and id_ in ids) or (url and url in urls) or (hashed and hashed in hashes) or (compact and compact in compacts):
                    bits[rowno]=1;changed_crawl+=1;protect(values)
        fw_pending=set()
        for hashed in hashes-processed_hash:
            fw_pending.update(r[0] for r in fw.execute('SELECT rowid FROM fw WHERE hash=?',(hashed,)))
        processed_hash.update(hashes)
        for hashed in compacts-processed_compact:
            fw_pending.update(r[0] for r in compact_db.execute('SELECT fwrow FROM keys WHERE key=?',(key_hash(hashed),)))
        processed_compact.update(compacts)
        for id_ in ids-processed_ids:
            fw_pending.update(r[0] for r in compact_db.execute('SELECT fwrow FROM keys WHERE key=?',(key_hash('id:'+id_),)))
        processed_ids.update(ids)
        for url in urls-processed_url:
            fw_pending.update(r[0] for r in index.execute('SELECT fwrow FROM aliases WHERE key=?',(key_hash('dedup:'+url),)))
        processed_url.update(urls)
        fw_pending={rowid for rowid in fw_pending if not blocked_fw[rowid]}
        print(f'Cross-source quarantine {iteration}: {changed_crawl:,} crawl, {changed_fw:,} FineWeb',flush=True)
        if not changed_crawl and not changed_fw and not fw_pending:break
    for stem,bits in blocked.items():(cache/(stem+'_quarantine.bin')).write_bytes(bits)
    (cache/'fineweb_quarantine.bin').write_bytes(blocked_fw)
    result=dict(crawl_records=sum(sum(bits) for bits in blocked.values()),fineweb_records=sum(blocked_fw),
        iterations=iteration,source_crawl_records=sum(n for file,n,path in layout),
        source_fineweb_records=fw.execute('SELECT COUNT(*) FROM fw').fetchone()[0])
    write_json(summary_path,result);fw.close();index.close();compact_db.close()
    return result


def output_schema():
    old=pq.read_schema(ROOT/'golden_crawlres_fineweb/golden.parquet')
    front=[pa.field('pair_id',pa.string()),pa.field('fineweb_id',pa.string())]
    extra=[pa.field(name,pa.string()) for name in ['mapping_direction','fineweb_partition','crawl_res_source',
        'fineweb_metadata_json','crawl_res_metadata_json']]+[pa.field('similarity_censored_below',pa.float64())]
    return pa.schema(front+list(old)+extra),old


class Formatter:
    def __init__(self,cache,m):
        self.matcher=Matcher(cache,m);self.schema,self.old_schema=output_schema()

    def row(self,record=None,loc=None,pair=None,fwrow=None,count=0):
        native=self.matcher.record(pair['fwrow'] if pair else fwrow) if pair or fwrow is not None else None
        result={name:None for name in self.schema.names}
        direction='paired' if record is not None and native else 'crawl_only' if record is not None else 'fineweb_only'
        label=pair['label'] if pair else 'not_found'
        result.update(pair_id=digest(direction+'|'+(loc or '')+'|'+(native['key'] if native else '')),
            fineweb_id=native['id'] if native else None,reference_id=None,
            fineweb_text=native['text'] if native else None,fineweb_urls=[native['url']] if native and native['url'] else [],
            fineweb_source_matches=[dict(id=native['id'],url=native['url'],locator=native['key'],raw_text_exact=True)] if native else [],
            upstream_fineweb_id=native['id'] if native else None,upstream_fineweb_url=native['url'] if native else None,
            crawl_res_id=record.get('id') if record is not None else None,
            crawl_res_url=record.get('url') if record is not None else None,
            crawl_res_text=record.get('text') if record is not None else None,crawl_res_locator=loc,
            match_label=label,match_method='global_text_or_url_or_rare_literal_tokens' if pair else None,
            character_similarity=pair.get('similarity') if pair else None,
            compact_similarity=pair.get('compact_similarity') if pair else None,token_dice=pair.get('token_dice') if pair else None,
            similarity_censored_below=pair.get('censored_below') if pair else None,
            candidate_count=count,exact_text_match=label=='exact_match',
            label_transfer_allowed=False,labels_transferred_to_crawl_res=False,review_required=label!='exact_match',
            mapping_direction=direction,fineweb_partition=native['partition'] if native else None,
            crawl_res_source=record.get('source') if record is not None else None,
            crawl_res_metadata_json=json.dumps({key:value for key,value in record.items() if key!='text'},ensure_ascii=False) if record is not None else None)
        if native:
            payload=self.matcher.fw.execute('SELECT payload FROM fw WHERE rowid=?',(native['rowid'],)).fetchone()[0]
            result['fineweb_metadata_json']=json.dumps({k:v for k,v in unpacked(payload).items() if k!='text'},ensure_ascii=False)
        return result

    def test_table(self):
        original=pq.read_table(ROOT/'golden_crawlres_fineweb/golden.parquet')
        rows=[]
        for row in original.to_pylist():
            out={name:None for name in self.schema.names};out.update(row)
            out.update(pair_id='golden:'+row['reference_id'],mapping_direction='golden',
                fineweb_id=row['upstream_fineweb_id'] or next((match['id'] for match in row['fineweb_source_matches']),None))
            rows.append(out)
        table=pa.Table.from_pylist(rows,schema=self.schema)
        assert table.select(original.column_names).equals(original)
        assert len(rows)==1557
        return table


class RemoteWriter:
    def __init__(self,cache,m,schema):
        self.cache=cache;self.m=m;self.p=m['policy'];self.schema=schema;self.api=HfApi()
        self.repo=self.p['repo_id'];self.branch=self.p['build_branch'];self.receipt_path=cache/'upload_receipts.json'
        self.receipts=read_json(self.receipt_path) if self.receipt_path.exists() else {}
        state_path=cache/'export_state.json'
        signature=digest_bytes(cache/'manifest.json')
        if state_path.exists():
            self.state=read_json(state_path)
            if self.state['manifest_sha256']!=signature:raise ValueError('Export run signature changed')
            if self.state['exporter_sha256']!=digest_bytes(Path(__file__)):raise ValueError('Exporter code changed during staging')
        else:
            head=self.api.dataset_info(self.repo).sha
            self.api.create_branch(self.repo,repo_type='dataset',branch=self.branch,revision=head,exist_ok=True)
            self.state=dict(parent_main=head,manifest_sha256=signature,exporter_sha256=digest_bytes(Path(__file__)))
            write_json(state_path,self.state)
        self.buffer=[];self.buffer_bytes=0;self.writer=None;self.part=0;self.part_rows=0
        self.part_labels=Counter();self.labels=Counter();self.directions=Counter();self.total=0
        self.pending=[];self.pending_bytes=0
        self.pending_path=cache/'pending_uploads.json';self.wait_path=cache/'upload_wait.json'
        self.max_pending_bytes=float(os.environ.get('MAPPING_PENDING_UPLOAD_GB','8'))*2**30

    def upload(self,path,destination,rows):
        hashed=digest_bytes(path);size=path.stat().st_size
        old=self.receipts.get(destination)
        if old:
            assert old['sha256']==hashed and old['rows']==rows,destination
        else:
            retry_hub(lambda:self.api.upload_file(repo_id=self.repo,repo_type='dataset',revision=self.branch,
                path_or_fileobj=path,path_in_repo=destination,commit_message=f'Stage {destination}: {rows:,} rows'),self.wait_path)
            info=retry_hub(lambda:self.api.dataset_info(self.repo,revision=self.branch,files_metadata=True))
            remote=next(item for item in info.siblings if item.rfilename==destination)
            assert remote.size==size and remote.lfs and remote.lfs.sha256==hashed,destination
            self.receipts[destination]=dict(sha256=hashed,bytes=size,rows=rows)
            write_json(self.receipt_path,self.receipts)
        if self.p['delete_verified_local_export_shards']:path.unlink()
        print(f'Uploaded and verified {destination}: {rows:,} rows; local export removed',flush=True)

    def queue_upload(self,path,destination,rows):
        if destination in self.receipts:
            self.upload(path,destination,rows)
            return
        entry=dict(path=str(path),destination=destination,rows=rows,
            sha256=digest_bytes(path),bytes=path.stat().st_size,preuploaded=False)
        operation=CommitOperationAdd(path_in_repo=destination,path_or_fileobj=path)
        self.pending.append((entry,operation));self.pending_bytes+=entry['bytes']
        write_json(self.pending_path,[item for item,op in self.pending])
        # Upload immutable LFS content while the commit quota cools down. Keep
        # the local file until a repository commit and remote SHA verification.
        retry_hub(lambda:self.api.preupload_lfs_files(self.repo,repo_type='dataset',revision=self.branch,additions=[operation]))
        entry['preuploaded']=True
        write_json(self.pending_path,[item for item,op in self.pending])
        print(f'Preuploaded {destination}: {rows:,} rows; awaiting batched commit',flush=True)
        if self.pending_bytes>=self.max_pending_bytes or shutil.disk_usage(self.cache).free<2*2**30:self.flush_pending()

    def flush_pending(self):
        if not self.pending:return
        retry_hub(lambda:self.api.create_commit(self.repo,repo_type='dataset',revision=self.branch,
            operations=[operation for entry,operation in self.pending],
            commit_message=f'Stage {len(self.pending)} full-mapping train shards together'),self.wait_path)
        info=retry_hub(lambda:self.api.dataset_info(self.repo,revision=self.branch,files_metadata=True))
        remote={item.rfilename:item for item in info.siblings}
        # Check the entire batch before removing any local files.
        for entry,operation in self.pending:
            item=remote[entry['destination']]
            assert item.size==entry['bytes'] and item.lfs and item.lfs.sha256==entry['sha256'],entry['destination']
        for entry,operation in self.pending:
            self.receipts[entry['destination']]={key:entry[key] for key in ['sha256','bytes','rows']}
        write_json(self.receipt_path,self.receipts)
        for entry,operation in self.pending:
            if self.p['delete_verified_local_export_shards']:Path(entry['path']).unlink()
        print(f'Committed and verified {len(self.pending)} shards; local exports removed',flush=True)
        self.pending.clear();self.pending_bytes=0;self.pending_path.unlink(missing_ok=True)

    def add(self,row):
        self.buffer.append(row);self.total+=1;self.labels[row['match_label']]+=1
        self.directions[row['mapping_direction']]+=1
        self.buffer_bytes+=sum(len(value) for value in row.values() if isinstance(value,str))
        if len(self.buffer)>=self.p['export_row_group_rows'] or self.buffer_bytes>=8*2**20:self.flush_group()

    def flush_group(self):
        if not self.buffer:return
        if self.writer is None:
            self.local=self.cache/f'upload-part-{self.part:06}.parquet'
            self.writer=pq.ParquetWriter(self.local,self.schema,compression='zstd',write_page_index=True)
        table=pa.Table.from_pylist(self.buffer,schema=self.schema)
        self.writer.write_table(table);self.part_rows+=len(table);self.buffer.clear();self.buffer_bytes=0
        if self.part_rows>=self.p['export_rows_per_file'] or self.local.stat().st_size>=self.p['export_megabytes_per_file']*2**20:self.finish_part()

    def finish_part(self):
        if self.writer is None:return
        self.writer.close();self.writer=None
        metadata=pq.ParquetFile(self.local)
        assert metadata.metadata.num_rows==self.part_rows
        assert metadata.schema_arrow.equals(self.schema)
        self.queue_upload(self.local,f'data/train/{self.part:06}.parquet',self.part_rows)
        self.part+=1;self.part_rows=0

    def finish(self):self.flush_group();self.finish_part();self.flush_pending()


def export(cache,m):
    quarantine=close_quarantine(cache,m);formatter=Formatter(cache,m)
    from published_schema import public_columns,golden_statistics
    train_schema=pa.schema([formatter.schema.field(name) for name in public_columns(m['policy'],'train')])
    writer=RemoteWriter(cache,m,train_schema)
    test=formatter.test_table().select(public_columns(m['policy'],'test'));test_path=cache/'upload-test.parquet'
    pq.write_table(test,test_path,compression='zstd',row_group_size=1000,write_page_index=True)
    writer.upload(test_path,'data/test/golden.parquet',len(test))
    blocked_fw=(cache/'fineweb_quarantine.bin').read_bytes();seen=bytearray(len(blocked_fw))
    crawl_seen=paired_crawl=0
    for file,n,path in inventories(cache,m):
        stem=Path(file['path']).stem;blocked=(cache/(stem+'_quarantine.bin')).read_bytes()
        source=source_records(cache,file,n)
        for batch in pq.ParquetFile(path).iter_batches(batch_size=1000):
            for status in batch.to_pylist():
                rowno,record=next(source);assert rowno==status['rowno']
                if blocked[rowno]:continue
                crawl_seen+=1;loc=file['path']+':'+str(rowno)
                pairs=[pair for pair in status['candidates'] if not blocked_fw[pair['fwrow']]]
                if not pairs:writer.add(formatter.row(record,loc))
                else:
                    paired_crawl+=1
                    for pair in pairs:
                        seen[pair['fwrow']]=1
                        writer.add(formatter.row(record,loc,pair,count=len(pairs)))
        print(f'Exported source shard {file["path"]}',flush=True)
    fw_only=0
    for (rowid,) in formatter.matcher.fw.execute('SELECT rowid FROM fw ORDER BY rowid'):
        if not blocked_fw[rowid] and not seen[rowid]:
            writer.add(formatter.row(fwrow=rowid));fw_only+=1
    writer.finish()
    assert crawl_seen+quarantine['crawl_records']==quarantine['source_crawl_records']
    assert sum(seen)+fw_only+quarantine['fineweb_records']==quarantine['source_fineweb_records']
    assert not any(a and b for a,b in zip(seen,blocked_fw))
    summary=dict(train_rows=writer.total,test_rows=len(test),match_labels=dict(writer.labels),
        directions=dict(writer.directions),train_crawl_records=crawl_seen,train_paired_crawl_records=paired_crawl,
        train_fineweb_records=sum(seen)+fw_only,train_paired_fineweb_records=sum(seen),
        quarantine=quarantine,verified_train_files=writer.part,source_repositories=m['repositories'],
        retained_golden_values_preserved=True,no_new_educational_annotations=True,
        test_match_labels=dict(Counter(test['match_label'].to_pylist())),
        golden_label_statistics_markdown=golden_statistics(test),
        split_columns={split:public_columns(m['policy'],split) for split in ['train','test']})
    write_json(cache/'publication_summary.json',summary)
    report_dir=BASE/'reports/full_mapping';report_dir.mkdir(parents=True,exist_ok=True)
    write_json(report_dir/'summary.json',summary)
    card=make_card(summary,m)
    card_path=report_dir/'dataset_card.md';card_path.write_text(card)
    # All content is staged and independently byte-hash verified before the
    # atomic main-branch commit; the existing public dataset remains intact if
    # mapping/export fails or another author changes main in the meantime.
    info=retry_hub(lambda:writer.api.dataset_info(writer.repo,revision=writer.branch,files_metadata=True))
    remote={item.rfilename:item for item in info.siblings}
    for path,receipt in writer.receipts.items():
        assert remote[path].lfs and remote[path].lfs.sha256==receipt['sha256'],path
    operations=[CommitOperationCopy(src_path_in_repo=path,path_in_repo=path,src_revision=writer.branch)
        for path in sorted(writer.receipts)]
    operations.append(CommitOperationAdd(path_in_repo='README.md',path_or_fileobj=card_path))
    operations.append(CommitOperationDelete(path_in_repo='golden.parquet'))
    commit=retry_hub(lambda:writer.api.create_commit(writer.repo,repo_type='dataset',revision='main',parent_commit=writer.state['parent_main'],
        operations=operations,commit_message='Publish full Tatar FineWeb/crawl-res train mapping and preserve golden test split'),writer.wait_path)
    published=retry_hub(lambda:writer.api.dataset_info(writer.repo,revision=commit.oid,files_metadata=True))
    published_files={item.rfilename:item for item in published.siblings}
    for path,receipt in writer.receipts.items():assert published_files[path].lfs.sha256==receipt['sha256']
    assert 'golden.parquet' not in published_files
    summary.update(revision=commit.oid,url=f'https://huggingface.co/datasets/{writer.repo}',published_at=datetime.now(timezone.utc).isoformat())
    write_json(report_dir/'publication.json',summary)
    writer.api.delete_branch(writer.repo,repo_type='dataset',branch=writer.branch)
    print(json.dumps(summary,indent=2),flush=True)
    # The user requested that uploaded data and working caches not remain on
    # disk. This rechecks main, retains small audit receipts, then removes only
    # the explicitly generated, untracked data directories.
    from cleanup_published_mapping import main as cleanup
    cleanup()


def make_card(s,m):
    from published_schema import make_card as selected_card
    return selected_card(s,m)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy',type=Path,default=BASE/'full_mapping_policy.json')
    parser.add_argument('--compact-index-only',action='store_true')
    args=parser.parse_args();cache,m=prepare(read_json(args.policy))
    if args.compact_index_only:compact_index(cache,m)
    else:export(cache,m)


if __name__=='__main__':main()
