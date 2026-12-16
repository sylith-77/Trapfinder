"""새 import 경로를 검증하며 실제 HTTP와 소켓 연결을 차단합니다."""
import ast
from datetime import datetime,timezone,timedelta
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
WORK=Path(__file__).resolve().parent
V=WORK/'validation'
SUB=ROOT/'submission/Trapfinder_Submission'
sys.dont_write_bytecode=True
sys.path.insert(0,str(SUB));sys.path.insert(0,str(V))
os.environ.update({'TRAPFINDER_GEMINI_CACHE_ONLY':'1','HF_HUB_OFFLINE':'1',
 'TRAPFINDER_GEMINI_STATE':str(ROOT/'.local/trapfinder-gemini'),
 'CUAD_ROOT':str(ROOT/'.local/cuad-dist/CUAD_v1'),
 'TRAPFINDER_LLM_URL':'https://generativelanguage.googleapis.com/v1beta/openai/',
 'TRAPFINDER_LLM_MODEL':'gemini-3.5-flash-lite','TRAPFINDER_LLM_USER_EVIDENCE':'1',
 'GEMINI_API_KEY':'OFFLINE_VALIDATION_NOT_A_REAL_KEY'})
calls={'socket_attempts':0,'unmocked_http_attempts':0}
def blocked(*a,**k):
    calls['socket_attempts']+=1
    raise AssertionError('실제 네트워크 연결 금지')
socket.socket.connect=blocked
socket.create_connection=blocked
import httpx
original_send=httpx.Client.send
def guarded(self,*a,**k):
    if not isinstance(self._transport,httpx.MockTransport):
        calls['unmocked_http_attempts']+=1
        raise AssertionError('모의 HTTP 외 전송 금지')
    return original_send(self,*a,**k)
httpx.Client.send=guarded
for p in (SUB/'src').glob('*.py'):
    tree=ast.parse(p.read_text('utf-8'))
    assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'exec','eval','compile'}
                   for n in ast.walk(tree)),p.name
    importlib.import_module('src.'+p.stem)
from src import pipeline as engine
from urllib.request import urlopen
engine.urlopen=urlopen  # 이전 테스트의 네트워크 금지 sentinel만 작업용으로 연결합니다.
import evaluation_helpers as scoring
engine.read_evaluation_inputs=scoring.read_evaluation_inputs
engine.adoption=scoring.adoption
cases=scoring.read_evaluation_inputs(V/'evaluation/inputs.json')
contracts=[]
for c in cases:
    text=(V/'evaluation/gemini_run/sources'/f'{c["contract_id"]}.txt').read_text('utf-8')
    assert engine.digest(text)==c['source_text_version']
    contracts.append(engine.Contract(c['contract_id'],c['contract_id'],c['contract_type'],c['source_ref'],
       c['source_text_version'],text,c['official_labels'],None,'',contract_group_id=c['contract_group_id']))
score=scoring.clause_score(contracts,V/'evaluation/inputs.json')
expected=json.loads((V/'evaluation/mvp_finish_20261117/clause_score.json').read_text('utf-8'))
assert score==expected,'기존 고정20 전체 결과와 불일치'
(WORK/'fixed20_new_structure.json').write_text(json.dumps(score,ensure_ascii=False,indent=2),'utf-8')

# 새 구조와 기존 UI 보강 전 추출기의 전체20건 근거ID·좌표·필드를 비교합니다.
import legacy_ui_reference as before
for c,contract in zip(cases,contracts):
    pages=[engine.OCRPage(1,contract.text,contract.text)]
    assert engine.extract_evidence(pages,c['question'])==before.extract_evidence(pages,c['question']),c['id']

# 실제 응답은 다시 생성하지 않고 기록된 input/response와 새 검증기를 대조합니다.
actual=[]
for filename in ['actual_law.json','actual_renewal.json']:
    r=json.loads((V/'evaluation/mvp_finish_20261117'/filename).read_text('utf-8'))
    refs={e['id']:e for s in r['input']['sources'] for e in s['evidence']}
    value=engine.validate_natural_explanation(r['response'],r['question'],r['input'],refs)
    assert value['summary']==r['response']['summary_ko']
    assert value['warnings']==r['result']['warnings']
    actual.append({'question':r['question'],'summary_unchanged':True,'warnings_unchanged':True})

suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in
                         ['test_generation','test_ui_review','test_review_regressions'])
with (WORK/'regression_tests.log').open('w',encoding='utf-8') as log:
    result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
summary={'checked_at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
 'syntax_and_import_modules':12,'no_exec_eval_compile_in_src':True,'fixed20_identical_to_original':True,
 'fixed20_correct':score['totals']['계약·질문 단위 · 값 모두 정답'],
 'fixed20_evidence_ids_coordinates_fields_identical':True,'stored_actual_final_responses':actual,
 'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
 'network_guard':calls,'new_actual_api_calls':0,'new_embeddings':0,'new_abc_searches':0,
 'new_ocr_inference':0}
(WORK/'VALIDATION_SUMMARY.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(summary,ensure_ascii=False))
if not result.wasSuccessful():
    print((WORK/'regression_tests.log').read_text('utf-8')[-13000:])
    raise SystemExit(1)
