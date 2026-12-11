"""Publish only the validated main sample and its Hugging Face dataset card."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from huggingface_hub import DatasetCard, HfApi, hf_hub_download

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-id',default='yasalma/crawl-res-llm-annotation-10k-subset')
    args=parser.parse_args()
    folder=ROOT/'crawlres_sample_10k'
    source=folder/'sample.parquet'
    validation=json.loads((folder/'validation.json').read_text())
    expected=validation['sample_sha256']['sample.parquet']
    assert hashlib.sha256(source.read_bytes()).hexdigest()==expected
    assert validation['validated_rows']==10000
    assert not validation['stronger_near_duplicate_retrieval_pairs']
    card=ROOT/'sampling/crawlres_10k_dataset_card.md'
    DatasetCard.load(card)
    with tempfile.TemporaryDirectory(prefix='crawlres-10k-upload-') as directory:
        staged=Path(directory)
        shutil.copy2(source,staged/'sample.parquet');shutil.copy2(card,staged/'README.md')
        api=HfApi()
        api.create_repo(args.repo_id,repo_type='dataset',private=False,exist_ok=True)
        commit=api.upload_folder(repo_id=args.repo_id,repo_type='dataset',folder_path=staged,
            allow_patterns=['sample.parquet','README.md'],
            commit_message='Publish golden-excluded 10k crawl-res subset for educational-value annotation')
        info=api.dataset_info(args.repo_id,revision=commit.oid,files_metadata=True)
        files={item.rfilename:item for item in info.siblings}
        assert files['sample.parquet'].lfs.sha256==expected
        downloaded=hf_hub_download(args.repo_id,'README.md',repo_type='dataset',revision=commit.oid)
        assert Path(downloaded).read_bytes()==card.read_bytes()
        assert set(files)<={'sample.parquet','README.md','.gitattributes'}
        result=dict(repo_id=args.repo_id,url=f'https://huggingface.co/datasets/{args.repo_id}',
            revision=commit.oid,rows=10000,private=info.private,verified_files=['sample.parquet','README.md'])
        (folder/'publication.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':main()
