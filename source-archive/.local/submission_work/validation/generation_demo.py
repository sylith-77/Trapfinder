"""검증용 저장 근거 로더. 제출에는 포함하지 않습니다."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load_demo(engine):
    stored = json.loads((ROOT / 'evaluation/ui_review_20261116/ui_comparison.json').read_text('utf-8'))
    manifest = engine.active_manifest('C')
    catalog = json.loads((engine.work_path() / manifest['collection'] / 'catalog.json').read_text('utf-8'))
    wanted = {'law': 'cuad-0092a005473605dc3628', 'renewal': 'cuad-e4446160bf83c2b1f220'}
    contracts = {c['contract_id']: engine.Contract(**c) for c in catalog['contracts'] if c['contract_id'] in wanted.values()}
    texas = 'This Agreement shall be governed by and construed in accordance with the laws of the State of Texas.'
    own_law = engine.extract_evidence([engine.OCRPage(2, texas, texas)], 'law')
    result = {}
    for question, cid in wanted.items():
        rows = stored['palmer']['after'] if question == 'law' else stored['stamps']['evidence']
        contract = contracts[cid]
        assert engine.digest(contract.text) == contract.source_text_version
        for row in rows:
            assert row['quote'] == contract.text[row['start']:row['end']]
        case = {'contract': contract, 'evidence': rows, 'summary': '', **engine.evidence_presentation(question, rows)}
        status, own = own_law if question == 'law' else (stored['renewal']['status'], stored['renewal']['rows'])
        result[question] = {'status': status, 'own': own, 'search': {'cases': [case], 'relaxed': False, 'excluded': [], 'rerank_error': None}, 'search_error': None, 'explanation': engine.pending_explanation(question)}
    return result
