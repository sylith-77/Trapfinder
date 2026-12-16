"""실검색 전에 후보 전체 원문에서 근거 좌표 초안을 고정합니다. 사람 검토를 대체하지 않습니다."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys

root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from streamlit_trapfinder import load_engine
engine=load_engine();engine.read_env()
contracts,mapping=engine.load_cuad(os.environ['CUAD_ROOT'])
cases=engine.read_evaluation_inputs(engine.evaluation_directory()/'inputs.json')
excluded={case['contract_group_id'] for case in cases}
records={}
for contract in contracts:
    if contract.contract_group_id in excluded:continue
    units=list(engine.sentences(contract.text))
    def expand(left,right):
        nearby=[(a,b) for a,b in units if left<b and a<right]
        return [min(left,nearby[0][0]),max(right,nearby[-1][1])] if nearby else [left,right]
    question_rows={}
    for question in ['law','renewal']:
        relevant=[(label,left,right) for label,left,right in contract.labels if label in engine.LABELS[question]]
        by_label={name:engine.union_ranges(expand(left,right) for label,left,right in relevant if label==name)
                  for name in engine.LABELS[question]}
        if question=='law':
            evidence={'applicable_law':by_label['Governing Law']}
        else:
            evidence={'renewal':by_label['Renewal Term'],
                      'deadline':by_label['Notice Period To Terminate Renewal'],
                      'conditions_and_exceptions':engine.union_ranges(span for spans in by_label.values() for span in spans)}
        status,extracted=engine.extract_evidence([engine.OCRPage(1,contract.text,contract.text)],question)
        question_rows[question]={'status':'draft','official_labels':relevant,
            'proposed_evidence':evidence,'missing_fields':[field for field,spans in evidence.items() if not spans],
            'relevance':'pending_human_review','full_source_rule_status':status,
            'full_source_rule_evidence':extracted,
            'caution':'공식 라벨과 전체 문장 문맥의 좌표 초안입니다. 직접 비교 가능 여부·충분한 조건과 예외는 사람 검토가 필요합니다.'}
    records[contract.contract_id]={'title':contract.title,'contract_type':contract.contract_type,
        'source_text_version':contract.source_text_version,'source_char_count':len(contract.text),
        'questions':question_rows}
report={'prepared_at_utc':datetime.now(timezone.utc).isoformat(),'scope':'490 candidate full sources; generated before full retrieval',
        'status':'draft_only','model_search_results_used':False,'fixed_inputs_modified':False,'records':records}
engine.atomic_json(engine.work_path()/'candidate_gold_drafts.json',report)
print('실검색 전 전체 원문 근거 좌표 초안 고정:',len(records),'계약 · 사람 판정은 모두 대기')
