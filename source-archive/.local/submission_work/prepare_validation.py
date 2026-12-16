"""검증 자료는 작업 폴더에만 복사하며 제출 파일에는 넣지 않습니다."""
from pathlib import Path
import ast
import json
import shutil

ROOT=Path(__file__).resolve().parents[2]
WORK=Path(__file__).resolve().parent
V=WORK/'validation'
V.mkdir(exist_ok=True)
(V/'.local').mkdir(exist_ok=True)
shutil.copytree(ROOT/'evaluation',V/'evaluation',dirs_exist_ok=True,ignore=shutil.ignore_patterns('*.zip'))
for name in ['test_generation.py','test_ui_review.py','test_review_regressions.py']:
    code=(ROOT/name).read_text('utf-8')
    code=code.replace('from generation_backend import ', 'from src.generation import ')
    code=code.replace('from gemini_backend import ', 'from src.embedding import ')
    code=code.replace('from streamlit_trapfinder import ', 'from src.app import ')
    code=code.replace('import streamlit_trapfinder as app', 'import src.app as app')
    code=code.replace("patch.object(engine,'GENERATION_PROMPT_VERSION'", "patch.object(__import__('src.generation',fromlist=['']), 'GENERATION_PROMPT_VERSION'")
    if name=='test_ui_review.py':
        start=code.index('        old = SimpleNamespace(__file__=')
        end=code.index('        cls.before = before',start)
        code=code[:start]+'''        import legacy_ui_reference as before
        before.read_env(ROOT)
'''+code[end:]
    (V/name).write_text(code,'utf-8')
code=(ROOT/'evaluation/ui_review_20261116/runtime_before.py').read_text('utf-8')
code=code.replace('from gemini_backend import ', 'from src.embedding import ')
(V/'legacy_ui_reference.py').write_text(code,'utf-8')
code=(ROOT/'generation_demo.py').read_text('utf-8')
tree=ast.parse(code)
load_demo=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='load_demo')
(V/'generation_demo.py').write_text('''"""검증용 저장 근거 로더. 제출에는 포함하지 않습니다."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
'''+ast.unparse(load_demo)+'\n','utf-8')

# 기존 고정20 평가 기준/채점 함수 자체는 변경하지 않고 일반 모듈로 가져옵니다.
verify=ast.parse((ROOT/'verify.py').read_text('utf-8'))
selected=[n for n in verify.body if isinstance(n,ast.FunctionDef) and n.name in
          {'read_json','as_pages','deadline_matches','clause_score'}]
nb=json.loads((ROOT/'trapfinder.ipynb').read_text('utf-8'))
evaluation_nodes=[]
for c in nb['cells']:
    if c['cell_type']=='code' and c.get('id') in {'code-13','code-15'}:
        for n in ast.parse(''.join(c['source'])).body:
            if isinstance(n,ast.FunctionDef) and n.name in {'read_evaluation_inputs','adoption'}:evaluation_nodes.append(n)
(V/'evaluation_helpers.py').write_text('''"""기존 고정20 채점 함수와 기존 검토 상태 판정의 검증용 사본입니다."""
import json,re
from pathlib import Path
from collections import Counter
from src import pipeline as engine
from src.text_utils import digest
'''+ast.unparse(ast.Module(body=selected+evaluation_nodes,type_ignores=[]))+'\n','utf-8')
print('기존35개 테스트와 동일 채점 기준 준비 완료')
