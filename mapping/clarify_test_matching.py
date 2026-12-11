"""Clarify preserved golden Wikipedia links without changing dataset files."""
from datetime import datetime, timezone
import json
from pathlib import Path

from huggingface_hub import CommitOperationAdd, HfApi, HfFileSystem

from publish_full_mapping import retry_hub

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'mapping/reports/full_mapping'
REPO = 'yasalma/mapped-crawlres-fineweb'
OLD = '| `same_page` | Same conservative normalized URL, or the same Belem numeric node/print identity.'
NEW = '| `same_page` | Same conservative normalized URL, the same Belem numeric node/print identity, or a verified Wikipedia page ID in the preserved golden test split.'
HEADER = '## Matching procedure and limits\n\n'
NOTE = ('The procedure below describes **train**. **Test** preserves the historical '
        'golden matching results, including 24 `same_page` links established using '
        'frozen Wikipedia page-ID evidence. Those page-ID lookups are not rerun '
        'for train. Existing test texts, match labels and annotations remain unchanged.\n\n')


def verify_files(info, receipts):
    files = {item.rfilename: item for item in info.siblings}
    assert {name for name in files if name.endswith('.parquet')} == set(receipts)
    for name, receipt in receipts.items():
        item = files[name]
        assert item.lfs and item.lfs.sha256 == receipt['sha256'], name
        assert item.size == receipt['bytes'], name
    configs = info.card_data.to_dict()['configs']
    default = next(config for config in configs if config['config_name'] == 'default')
    assert {item['split']: item['path'] for item in default['data_files']} == {
        'train': 'data/train/*.parquet', 'test': 'data/test/*.parquet'}


def main():
    published = json.loads((REPORT / 'publication.json').read_text())
    receipts = json.loads((REPORT / 'upload_receipts.json').read_text())
    api = HfApi()
    before = retry_hub(lambda: api.dataset_info(REPO, files_metadata=True))
    verify_files(before, receipts)
    fs = HfFileSystem()
    with fs.open(f'datasets/{REPO}@{before.sha}/README.md', 'r') as handle:
        card = handle.read()
    updated = card
    if OLD in updated:
        updated = updated.replace(OLD, NEW, 1)
    else:
        assert NEW in updated
    if NOTE not in updated:
        assert HEADER in updated
        updated = updated.replace(HEADER, HEADER + NOTE, 1)
    if updated != card:
        commit = retry_hub(lambda: api.create_commit(
            REPO, repo_type='dataset', revision='main', parent_commit=before.sha,
            operations=[CommitOperationAdd(path_in_repo='README.md',
                                           path_or_fileobj=updated.encode())],
            commit_message='Clarify historical Wikipedia page-ID links in golden test'),
            REPORT / 'description_upload_wait.json')
        revision = commit.oid
    else:
        revision = before.sha
    after = retry_hub(lambda: api.dataset_info(REPO, revision=revision, files_metadata=True))
    verify_files(after, receipts)
    (REPORT / 'dataset_card.md').write_text(updated)
    published.setdefault('data_revision', published['revision'])
    published['revision'] = revision
    published['description_updated_at'] = datetime.now(timezone.utc).isoformat()
    (REPORT / 'publication.json').write_text(json.dumps(published, indent=2) + '\n')
    result = dict(before=before.sha, after=revision,
                  dataset_file_checksums_unchanged=True,
                  splits_confirmed=['train', 'test'],
                  historical_wikipedia_same_page_rows=24)
    (REPORT / 'description_update.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
