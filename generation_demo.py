"""Two approved public CUAD generation cases; stored evidence only, no embedding/OCR/search."""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path

from generation_backend import GenerationError, GenerationReply, redact
from streamlit_trapfinder import load_engine

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'evaluation/mvp_finish_20261117'


def now_kst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(redact(data), ensure_ascii=False, indent=2), 'utf-8')
    temporary.replace(path)


def load_demo(engine):
    stored = json.loads((ROOT/'evaluation/ui_review_20261116/ui_comparison.json').read_text('utf-8'))
    manifest = engine.active_manifest('C')
    catalog = json.loads((engine.work_path()/manifest['collection']/'catalog.json').read_text('utf-8'))
    wanted = {'law': 'cuad-0092a005473605dc3628', 'renewal': 'cuad-e4446160bf83c2b1f220'}
    contracts = {c['contract_id']:engine.Contract(**c) for c in catalog['contracts'] if c['contract_id'] in wanted.values()}
    # This is the exact source-identified user excerpt, not a new OCR execution.
    texas = 'This Agreement shall be governed by and construed in accordance with the laws of the State of Texas.'
    own_law = engine.extract_evidence([engine.OCRPage(2, texas, texas)], 'law')
    result = {}
    for question, cid in wanted.items():
        rows = stored['palmer']['after'] if question == 'law' else stored['stamps']['evidence']
        contract = contracts[cid]
        assert engine.digest(contract.text) == contract.source_text_version
        for row in rows:
            assert row['quote'] == contract.text[row['start']:row['end']]
        case = {'contract': contract, 'evidence': rows, 'summary': '',
                **engine.evidence_presentation(question, rows)}
        status, own = own_law if question == 'law' else (stored['renewal']['status'], stored['renewal']['rows'])
        result[question] = {'status': status, 'own': own,
            'search': {'cases': [case], 'relaxed': False, 'excluded': [], 'rerank_error': None},
            'search_error': None, 'explanation': engine.pending_explanation(question)}
    return result


def execute(question, retry=False, revalidate=False):
    engine = load_engine()
    engine.read_env(ROOT)
    item = load_demo(engine)[question]
    key = engine.explanation_cache_key(question, item['own'], item['search']['cases'], True)
    ledger_path = OUT/'request_ledger.json'
    ledger = json.loads(ledger_path.read_text('utf-8')) if ledger_path.exists() else {'limit_total': 4, 'limit_per_question': 2, 'attempts': []}
    path = OUT/f'actual_{question}.json'
    previous = json.loads(path.read_text('utf-8')) if path.exists() else None
    if previous and previous.get('result', {}).get('summary') and previous.get('manual_review', {}).get('pass') is not False:
        # A successful approved case is completion evidence for its recorded prompt; do not regenerate it.
        current_input, _ = engine.generation_input(question, item['own'], item['search']['cases'])
        without_version = lambda value:{k:v for k,v in value.items() if k != 'prompt_version'}
        if (without_version(current_input) != without_version(previous.get('input', {}))
                or previous.get('metadata', {}).get('requested_model') != engine.llm_endpoint()[1]):
            raise SystemExit('입력 또는 모델이 기존 성공 기록과 다릅니다. 성공 응답을 덮어쓰거나 새 호출하지 않습니다.')
        print(json.dumps({'question': question, 'reused_success': True, 'new_requests': 0}, ensure_ascii=False))
        return previous
    if any(a.get('hard_stop') for a in ledger['attempts']):
        raise SystemExit('결제·권한·모델 접근 오류 기록이 있어 더 호출하지 않습니다.')
    attempts = [a for a in ledger['attempts'] if a['question'] == question]
    if not revalidate and (len(ledger['attempts']) >= 4 or len(attempts) >= 2):
        raise SystemExit('승인된 생성 요청 상한에 도달했습니다.')
    if attempts and not (retry or revalidate):
        raise SystemExit('기존 시도가 있습니다. 원인 확인 후 명시적 --retry 또는 --revalidate만 허용합니다.')
    captured = {}

    def counted_chat(endpoint, system, data, schema):
        captured['input'] = data
        captured['schema'] = schema
        if revalidate:
            if not previous or 'response' not in previous:
                raise ValueError('재검증할 성공 HTTP 응답이 없습니다.')
            captured.update({k: previous[k] for k in ('response', 'metadata')})
            return GenerationReply(previous['response'], previous['metadata'])
        entry = {'question': question, 'attempt': len(attempts)+1, 'started_at_kst': now_kst(),
                 'cache_key': key, 'state': 'reserved_before_http', 'model': endpoint[1]}
        ledger['attempts'].append(entry)
        save(ledger_path, ledger)  # Reserve durably before any outbound model request.
        try:
            reply = engine.structured_chat(endpoint, system, data, schema)
            captured['response'], captured['metadata'] = reply.data, reply.metadata
            entry.update({'state': 'http_success', 'metadata': reply.metadata})
            # Preserve a successful paid response before semantic validation or rendering.
            save(path, {'question': question, 'cache_key': key, **captured, 'result': {}, 'attempt': entry['attempt']})
            return reply
        except GenerationError as exc:
            captured['error'] = exc.info
            status = exc.info.get('http_status')
            entry.update({'state': 'http_failed', 'error': exc.info,
                          'hard_stop': status in (401, 402, 403, 404)})
            raise
        finally:
            entry['ended_at_kst'] = now_kst()
            save(ledger_path, ledger)

    result = engine.explain(question, item['own'], item['search']['cases'], True, chat=counted_chat)
    record = {'question': question, 'cache_key': key, 'checked_at_kst': now_kst(), **captured,
              'result': result, 'attempts_for_question': len([a for a in ledger['attempts'] if a['question'] == question]),
              'total_generation_requests': len(ledger['attempts']), 'new_ocr': False,
              'new_search': False, 'new_embeddings': False}
    save(path, record)
    print(json.dumps({'question': question, 'status': result['status'], 'summary': result.get('summary'),
        'error': record.get('error') or result.get('error'), 'metadata': record.get('metadata'),
        'total_generation_requests': len(ledger['attempts'])}, ensure_ascii=False, indent=2))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question', required=True, choices=['law', 'renewal'])
    parser.add_argument('--retry', action='store_true')
    parser.add_argument('--revalidate', action='store_true', help='저장 HTTP 응답만 재검증. 추가 API 호출 없음')
    args = parser.parse_args()
    record = execute(args.question, args.retry, args.revalidate)
    if not record.get('result', {}).get('summary'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
