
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
