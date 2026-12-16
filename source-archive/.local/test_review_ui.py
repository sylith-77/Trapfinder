import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from streamlit.testing.v1 import AppTest

main=AppTest.from_file(str(root/'streamlit_trapfinder.py')).run(timeout=30)
assert not main.exception
assert any('청킹 C' in caption.value for caption in main.caption)
code='''
import json
from pathlib import Path
from types import SimpleNamespace
from streamlit_trapfinder import load_engine,show_results
import streamlit as st
engine=load_engine()
data=json.loads(Path('evaluation/review_apply_20261112/after/display_evidence.json').read_text('utf-8'))
wanted={'renewal':['cuad-e4446160bf83c2b1f220','cuad-fba2c2aa69244b70d1eb','cuad-610c8c539f1daaff5457'],
        'law':['cuad-de06e6602d7780b711a9','cuad-d7aa4f7d04b77351294b']}
results={}
for question,ids in wanted.items():
    cases=[]
    for cid in ids:
        chosen=next((c for case_id,modes in data.items() if case_id.startswith(question)
                     for variant in ('C','B','A') for c in modes[variant]['displayed'] if c['contract_id']==cid),None)
        if chosen is None:continue
        cases.append({**chosen,'contract':SimpleNamespace(contract_id=cid,title=cid,
                         contract_type='services',source_ref='공개 CUAD · 회귀 화면 검증')})
    own_text=('If MBE notifies the Company of its intent to so renew, this Agreement shall automatically be extended.'
              if question=='renewal' else 'This Agreement is governed by English law.')
    status,own=engine.extract_evidence([engine.OCRPage(1,own_text,own_text)],question)
    results[question]={'status':status,'own':own,
        'search':{'cases':cases,'relaxed':False,'excluded':[],'rerank_error':None},
        'explanation':{'status':'미설정','claims':[],'checks':[],'rejected':0}}
show_results(st,engine,results)
'''
fixture=root/'.local/review_ui_fixture.py'
fixture.write_text(code,'utf-8')
screen=AppTest.from_file(str(fixture)).run(timeout=30)
assert not screen.exception,str(screen.exception)
text='\n'.join(item.value for item in screen.text)
warnings='\n'.join(item.value for item in screen.warning)
assert '조건부/선택 갱신' in text
assert '신청 통지 기한 문구' in text and 'thirty (30)' in text
assert '수치 기한 · 마스킹으로 미확인' in text
assert '적용 법 · 잉글랜드법' in text
assert '신청 기한은 미확인' in warnings
assert '우선순위' in warnings
assert any('복합 갱신' in item.value for item in screen.info)
result={'main_exception_count':len(main.exception),'default_C_caption':True,'result_exception_count':len(screen.exception),
 'conditional_mode_rendered':True,'application_deadline_rendered':True,'redacted_deadline_unknown_rendered':True,
 'english_law_translation_rendered':True,'missing_context_warning_rendered':True,'law_scope_conflict_warning_rendered':True,
 'composite_renewal_warning_rendered':True,'external_api_calls':0}
(root/'evaluation/review_apply_20261112/ui_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(result,ensure_ascii=False))
