import hashlib
import json
from pathlib import Path
from streamlit_trapfinder import load_engine

root = Path.cwd()
engine = load_engine()
engine.read_env()
source = root / '.local/checkpoint-source/trapfinder'
assert (root/'evaluation/inputs.json').read_bytes() == (source/'evaluation/inputs.json').read_bytes()
assert (root/'evaluation/clause_rubric.json').read_bytes() == (source/'evaluation/clause_rubric.json').read_bytes()
notebook = json.loads((root/'trapfinder.ipynb').read_text('utf-8'))
for cell in notebook['cells']:
    if cell['cell_type'] == 'code':
        compile(''.join(cell['source']), f"notebook#{cell['id']}", 'exec')
for filename in ['streamlit_trapfinder.py', 'verify.py']:
    compile((root/filename).read_text('utf-8'), filename, 'exec')
old_state = root/'.local/trapfinder'
blocked = []
for variant in engine.VARIANTS:
    if (old_state/f'active_{variant}.json').exists():
        try:
            engine.active_manifest(variant, state=old_state)
        except ValueError:
            blocked.append(variant)
        else:
            raise AssertionError('M3 manifest accepted')
record = {'fixed_inputs_unchanged': True, 'rubric_unchanged': True, 'all_cells_compile': True,
          'old_m3_active_blocked': blocked,
          'files': {name: hashlib.file_digest((root/name).open('rb'), 'sha256').hexdigest()
                    for name in ['trapfinder.ipynb','verify.py','streamlit_trapfinder.py','README.md','.env.example','compose.yaml']}}
(root/'evaluation/bge_small_run/source_validation.json').write_text(json.dumps(record, indent=2), 'utf-8')
print(json.dumps(record, indent=2))
