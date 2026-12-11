"""Remove generated local datasets/caches only after verifying publication."""
import json
from pathlib import Path
import shutil
import subprocess

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'mapping/reports/full_mapping'


def main():
    published = json.loads((REPORT / 'publication.json').read_text())
    cache = ROOT / 'mapping/data/full_mapping'
    receipt_path = cache / 'upload_receipts.json'
    if not receipt_path.exists():
        receipt_path = REPORT / 'upload_receipts.json'
    receipts = json.loads(receipt_path.read_text())
    api = HfApi()
    info = api.dataset_info('yasalma/mapped-crawlres-fineweb', files_metadata=True)
    if info.sha != published['revision']:
        raise ValueError('Remote main changed; verify that revision before cleanup.')
    files = {item.rfilename: item for item in info.siblings}
    assert len(receipts) == published['verified_train_files'] + 1
    for name, receipt in receipts.items():
        remote = files[name]
        assert remote.lfs and remote.lfs.sha256 == receipt['sha256'], name
        assert remote.size == receipt['bytes'], name
    targets = ['mapping/data', 'sampling/cache', 'golden_crawlres_fineweb',
               'crawlres_sample_10k']
    # All targets are explicitly generated, ignored data directories. Refuse to
    # remove tracked files or follow a directory symlink outside the workspace.
    for name in targets:
        path = ROOT / name
        if path.is_symlink():
            raise ValueError('Refusing symlink cleanup: ' + name)
        tracked = subprocess.run(['git', 'ls-files', '--', name], cwd=ROOT,
                                 capture_output=True, text=True, check=True)
        if tracked.stdout.strip():
            raise ValueError('Refusing to remove tracked data: ' + name)
    retain = {
        cache / 'manifest.json': REPORT / 'manifest.json',
        cache / 'upload_receipts.json': REPORT / 'upload_receipts.json',
        cache / 'export_state.json': REPORT / 'export_state.json',
        cache / 'quarantine.json': REPORT / 'quarantine.json',
        ROOT / 'golden_crawlres_fineweb/manifest.json':
            REPORT / 'golden_input_manifest.json',
        ROOT / 'crawlres_sample_10k/manifest.json':
            REPORT / 'annotation_sample_manifest.json',
        ROOT / 'sampling/cache/crawlres_10k/manifest.json':
            REPORT / 'annotation_sampling_manifest.json',
        ROOT / 'crawlres_sample_10k/fineweb_check/summary.json':
            REPORT / 'previous_10k_fineweb_check.json',
    }
    for source, destination in retain.items():
        if source.exists():
            shutil.copy2(source, destination)
    result = {'verified_revision': info.sha, 'removed': [], 'bytes_removed': 0}
    for name in targets:
        path = ROOT / name
        if not path.exists():
            continue
        size = sum(p.stat().st_size for p in path.rglob('*') if p.is_file())
        shutil.rmtree(path)
        result['removed'].append(name)
        result['bytes_removed'] += size
        print('Removed generated data:', name, flush=True)
    (REPORT / 'cleanup.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
