import os
os.environ['HF_HOME'] = os.path.abspath('.local/huggingface')
import hashlib
import importlib.metadata
import json
import pathlib
import time
from huggingface_hub import HfApi, snapshot_download

started = time.perf_counter()
info = HfApi().model_info('BAAI/bge-small-en-v1.5')
revision = '5c38ec7c405ec4b44b94cc5a9bb96e735b38267a'
assert info.sha == revision, info.sha
folder = pathlib.Path(snapshot_download(info.id, revision=revision, allow_patterns=[
    'config.json', 'tokenizer.json', 'tokenizer_config.json', 'vocab.txt',
    'special_tokens_map.json', 'model.safetensors', 'README.md',
    '1_Pooling/config.json', 'sentence_bert_config.json', 'modules.json',
]))
record = {'model': info.id, 'revision': revision, 'download_seconds': time.perf_counter()-started,
          'snapshot_path': str(folder), 'files': {}, 'libraries': {}}
for p in folder.rglob('*'):
    if p.is_file():
        record['files'][str(p.relative_to(folder))] = {
            'bytes': p.stat().st_size, 'sha256': hashlib.file_digest(p.open('rb'), 'sha256').hexdigest()}
for name in ['transformers','torch','tokenizers','qdrant-client','numpy','huggingface-hub']:
    record['libraries'][name] = importlib.metadata.version(name)
out = pathlib.Path('evaluation/bge_small_run'); out.mkdir(parents=True, exist_ok=True)
(out/'model_download.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record, indent=2))
