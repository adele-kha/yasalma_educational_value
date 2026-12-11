"""Checkpoint-compatible parallel execution of the unchanged TF-IDF scorer."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sqlite3

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

import rebuild_tfidf_10k as rebuild
from sample_crawlres import catalog
from pipeline import unpacked

_MODEL=_POLICY=_FIXED=_LIMIT=None


def init(cache,p,fixed):
    global _MODEL,_POLICY,_FIXED,_LIMIT
    _LIMIT=threadpool_limits(limits=1)
    _MODEL=joblib.load(Path(cache)/'model.joblib');_POLICY=p;_FIXED=set(fixed)


def worker(task):
    path,needed,cache=task;batch=[];updates=[]
    source=sqlite3.connect(Path(cache)/'shards'/(Path(path).stem+'.sqlite'))
    def flush():
        if not batch:return
        values=rebuild.predict(_MODEL,[r['fineweb_text'] for loc,r in batch])
        for (loc,r),p in zip(batch,values):
            entropy=float(-np.sum(p*np.log(np.clip(p,1e-12,1))))
            updates.append((loc,*map(float,p),rebuild.LABELS[int(p.argmax())],entropy,int(r['id'] in _FIXED)))
        batch.clear()
    for loc,payload in source.execute('SELECT loc,payload FROM docs WHERE payload IS NOT NULL ORDER BY rowno'):
        if loc not in needed:continue
        batch.append((loc,unpacked(payload)))
        if len(batch)>=_POLICY['scoring_batch_size']:flush()
    flush();source.close()
    assert len(updates)==len(needed)
    return path,updates


def main():
    p=rebuild.policy();rebuild.exact.REPORT=rebuild.REPORT
    cache,manifest=rebuild.exact.prepare(p);rebuild.model_manifest(cache,p)
    execution=dict(code_sha256=rebuild.exact.file_hash(Path(__file__)),
        parent_code_sha256=rebuild.exact.file_hash(Path(rebuild.__file__)),
        model_sha256=rebuild.exact.file_hash(cache/'model.joblib'),workers=p['workers'],
        note='Execution-only parallelization; identical model, preprocessing, batches, class mapping and entropy. Existing scores retained.')
    report=rebuild.REPORT/'parallel_scoring.json'
    if report.exists():assert rebuild.exact.read_json(report)==execution
    else:rebuild.exact.save(report,execution)
    db=catalog(cache,manifest);fixed=[r['id'] for r in rebuild.pilot_rows()];tasks=[]
    for file in manifest['crawl']['files']:
        low=file['path']+':';high=file['path']+';'
        needed={loc for (loc,) in db.execute('SELECT loc FROM eligible WHERE loc>=? AND loc<? AND loc NOT IN (SELECT loc FROM scores)',(low,high)).fetchall()}
        if needed:tasks.append((file['path'],needed,str(cache)))
    total=db.execute('SELECT COUNT(*) FROM scores').fetchone()[0]
    with ProcessPoolExecutor(max_workers=p['workers'],initializer=init,initargs=(str(cache),p,fixed)) as executor:
        futures=[executor.submit(worker,task) for task in tasks]
        for future in as_completed(futures):
            path,rows=future.result();db.executemany('INSERT INTO scores VALUES (?,?,?,?,?,?,?,?)',rows);db.commit();total+=len(rows)
            print(f'Parallel scoring: {total:,}/140,617 ({path})',flush=True)
    # Original scorer performs its standard completeness checks, indices,
    # inventory and final checkpoint. There are no missing rows to infer here.
    rebuild.score(db,cache,manifest,p);db.close()


if __name__=='__main__':main()
