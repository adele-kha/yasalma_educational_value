"""Project published Parquet shards, verify retained values, publish atomically."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from functools import partial
import argparse
import hashlib
import json
from pathlib import Path
import shutil

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi, HfFileSystem, CommitOperationAdd

from publish_full_mapping import retry_hub
from published_schema import public_columns, make_card, golden_statistics

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'mapping/reports/column_projection'


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(path)


def sha(path):
    result = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(2**20), b''):
            result.update(block)
    return result.hexdigest()


def project_file(source, output, columns, batch_rows):
    """Compare every retained cell with the original after rewriting."""
    original = pq.ParquetFile(source)
    schema = pa.schema([original.schema_arrow.field(name) for name in columns])
    counts = Counter(); directions = Counter(); groups = 0
    with pq.ParquetWriter(output, schema, compression='zstd', write_page_index=True) as writer:
        for batch in original.iter_batches(batch_size=batch_rows, columns=columns):
            table = pa.Table.from_batches([batch], schema=schema)
            writer.write_table(table, row_group_size=len(table))
            counts.update(table['match_label'].to_pylist())
            directions.update(table['mapping_direction'].to_pylist())
            groups += 1
    projected = pq.ParquetFile(output)
    assert projected.schema_arrow.names == columns
    assert projected.metadata.num_rows == original.metadata.num_rows
    assert projected.num_row_groups == groups
    for group, batch in enumerate(original.iter_batches(batch_size=batch_rows, columns=columns)):
        assert projected.read_row_group(group).equals(pa.Table.from_batches([batch], schema=schema)), (source.name, group)
    return dict(rows=projected.metadata.num_rows, columns=columns,
                match_labels=dict(counts), directions=dict(directions),
                retained_values_equal=True)


def process_shard(file, state, cache, batch_rows):
    destination = file['path']; name = destination.replace('/', '__')
    output = cache / 'files' / name
    receipt_path = cache / 'receipts' / (name + '.json')
    split = destination.split('/')[1]
    columns = state['columns'][split]
    if receipt_path.exists():
        receipt = read(receipt_path)
        assert receipt['source_sha256'] == file['sha256']
        assert receipt['columns'] == columns
        assert output.exists() and sha(output) == receipt['sha256']
    else:
        source = output.with_suffix('.source.parquet')
        fs = HfFileSystem()
        uri = f'datasets/{state["repo"]}@{state["parent_revision"]}/{destination}'
        with fs.open(uri, 'rb') as remote, source.open('wb') as local:
            shutil.copyfileobj(remote, local, length=8*2**20)
        assert source.stat().st_size == file['bytes'] and sha(source) == file['sha256'], destination
        receipt = project_file(source, output, columns, batch_rows)
        receipt.update(path=destination, split=split, source_sha256=file['sha256'],
                       sha256=sha(output), bytes=output.stat().st_size)
        save(receipt_path, receipt)
        source.unlink()
    operation = CommitOperationAdd(path_in_repo=destination, path_or_fileobj=output)
    api = HfApi()
    retry_hub(lambda: api.preupload_lfs_files(state['repo'], repo_type='dataset',
                                             revision='main', additions=[operation], num_threads=1))
    print(f'Projected, value-checked and preuploaded {destination}: {receipt["rows"]:,} rows', flush=True)
    return receipt, operation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy', type=Path, default=ROOT/'mapping/full_mapping_policy.json')
    parser.add_argument('--cache-dir', type=Path, default=ROOT/'mapping/data/column_projection')
    parser.add_argument('--workers', type=int)
    parser.add_argument('--batch-rows', type=int, default=512)
    args = parser.parse_args()
    policy = read(args.policy); repo = policy['repo_id']; cache = args.cache_dir
    cache.mkdir(parents=True, exist_ok=True); (cache/'files').mkdir(exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    columns = {split: public_columns(policy, split) for split in ['train', 'test']}
    code_hashes = {name: sha(ROOT/'mapping'/name) for name in
                   ['project_dataset_columns.py', 'published_schema.py', 'publish_full_mapping.py']}
    api = HfApi(); head = retry_hub(lambda: api.dataset_info(repo, files_metadata=True))
    state_path = cache/'state.json'
    if state_path.exists():
        state = read(state_path)
        assert state['columns'] == columns and state['code_sha256'] == code_hashes
        assert state['parent_revision'] == head.sha, 'Main changed; inspect before resuming.'
    else:
        files = [dict(path=item.rfilename, bytes=item.size, sha256=item.lfs.sha256)
                 for item in head.siblings if item.rfilename.endswith('.parquet')]
        assert files and all(item['path'].startswith(('data/train/', 'data/test/')) for item in files)
        state = dict(repo=repo, parent_revision=head.sha, columns=columns, files=files,
                     policy=policy, code_sha256=code_hashes)
        save(state_path, state)
    receipts = {}; operations = []
    workers = args.workers or policy['workers']
    assert workers > 0 and args.batch_rows > 0
    assert shutil.disk_usage(cache).free > sum(item['bytes'] for item in state['files'])*2 + 2*2**30, 'Insufficient temporary disk space'
    with ThreadPoolExecutor(max_workers=workers) as executor:
        jobs = [executor.submit(retry_hub, partial(process_shard, file, state, cache, args.batch_rows)) for file in state['files']]
        try:
            for future in as_completed(jobs):
                receipt, operation = future.result()
                receipts[receipt['path']] = receipt; operations.append(operation)
                save(REPORT/'progress.json', dict(files_preuploaded=len(receipts), files_total=len(jobs),
                    rows_preuploaded=sum(item['rows'] for item in receipts.values()),
                    bytes_preuploaded=sum(item['bytes'] for item in receipts.values())))
        except BaseException:
            for job in jobs:
                job.cancel()
            raise
    split_counts = {}; split_rows = {}; direction_counts = {}
    for split in ['train', 'test']:
        counts = Counter(); directions = Counter()
        for item in receipts.values():
            if item['split'] == split:
                counts.update(item['match_labels']); directions.update(item['directions'])
        split_counts[split] = dict(counts); split_rows[split] = sum(counts.values())
        direction_counts[split] = dict(directions)
    baseline = read(ROOT/'mapping/reports/full_mapping/publication.json')
    assert split_rows == {split: baseline[split+'_rows'] for split in ['train', 'test']}
    assert split_counts['train'] == baseline['match_labels']
    summary = dict(baseline, match_labels=split_counts['train'], test_match_labels=split_counts['test'],
                   split_columns=columns, projection_source_revision=state['parent_revision'],
                   retained_column_values_preserved=True)
    summary.pop('golden_values_preserved', None)
    test_path = next(cache/'files'/name.replace('/', '__') for name, item in receipts.items() if item['split']=='test')
    summary['golden_label_statistics_markdown'] = golden_statistics(pq.read_table(test_path))
    manifest = dict(policy=policy, repositories=baseline['source_repositories'])
    card = make_card(summary, manifest, state['parent_revision'])
    card_path = REPORT/'dataset_card.md'; card_path.write_text(card)
    save(REPORT/'source_snapshot.json', state)
    save(REPORT/'upload_receipts.json', receipts)
    save(REPORT/'match_statistics.json', dict(rows=split_rows, labels=split_counts, directions=direction_counts))
    operations.append(CommitOperationAdd(path_in_repo='README.md', path_or_fileobj=card_path))
    operations.sort(key=lambda operation: operation.path_in_repo)
    commit = retry_hub(lambda: api.create_commit(repo, repo_type='dataset', revision='main',
        parent_commit=state['parent_revision'], operations=operations,
        commit_message='Keep 10 train columns, preserve golden labels in test, and add match statistics'),
        cache/'commit_wait.json')
    published = retry_hub(lambda: api.dataset_info(repo, revision=commit.oid, files_metadata=True))
    remote = {item.rfilename: item for item in published.siblings}
    assert {name for name in remote if name.endswith('.parquet')} == set(receipts)
    for name, receipt in receipts.items():
        item = remote[name]
        assert item.size == receipt['bytes'] and item.lfs.sha256 == receipt['sha256'], name
    actual_configs = published.card_data.to_dict()['configs']
    assert {item['config_name']: item['data_files'][0]['split'] for item in actual_configs} == {'train':'train', 'test':'test'}
    summary.update(revision=commit.oid, data_revision=commit.oid,
                   published_at=datetime.now(timezone.utc).isoformat(), all_remote_sha256_verified=True)
    save(REPORT/'publication.json', summary)
    total_bytes = sum(path.stat().st_size for path in cache.rglob('*') if path.is_file())
    shutil.rmtree(cache)
    save(REPORT/'cleanup.json', dict(generated_cache_removed=str(cache), bytes_removed=total_bytes))
    print(json.dumps(dict(revision=commit.oid, rows=split_rows,
        column_counts={split:len(fields) for split,fields in columns.items()},
        all_retained_values_verified=True, local_exports_removed=True), indent=2), flush=True)


if __name__ == '__main__':
    main()
