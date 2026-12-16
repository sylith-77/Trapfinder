"""기존 고정20 채점 함수와 기존 검토 상태 판정의 검증용 사본입니다."""
import json,re
from pathlib import Path
from collections import Counter
from src import pipeline as engine
from src.text_utils import digest
def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def as_pages(texts):
    return [engine.OCRPage(number, text, text) for number, text in enumerate(texts, 1)]

def clause_score(contracts, inputs):
    rubric = read_json(inputs.with_name('clause_rubric.json'))
    if engine.digest(inputs.read_text(encoding='utf-8')) != rubric['inputs_sha256']:
        raise ValueError('평가 입력이 고정한 채점 기준과 일치하지 않습니다.')
    cases = engine.read_evaluation_inputs(inputs)
    by_id = {contract.contract_id: contract for contract in contracts}
    details, totals = ([], Counter())
    for case in cases:
        contract = by_id[case['contract_id']]
        if contract.source_text_version != case['source_text_version']:
            raise ValueError(f'원문 버전 불일치: {case['id']}')
        gold = rubric['cases'][case['id']]
        status, rows = engine.extract_evidence(as_pages([contract.text]), case['question'])
        if any((row['quote'] != contract.text[row['start']:row['end']] for row in rows)):
            raise ValueError(f'원문 인용 불일치: {case['id']}')
        if case['question'] == 'law':
            fields = {'적용 법': 'Governing Law'}
        else:
            fields = {'갱신 방식': 'Renewal Term', '거절 통지 기한 문구': 'Notice Period To Terminate Renewal'}
        values, overlap = ({}, {})
        for field, label in fields.items():
            selected = [row for row in rows if field in row['fields']]
            values[field] = list(dict.fromkeys((row['fields'][field] for row in selected)))
            overlap[field] = any((engine.overlaps((row['start'], row['end']), (start, end)) for row in selected for name, start, end in case['official_labels'] if name == label))
        if 'law' in gold:
            places = {re.sub('^(?:the )?(?:(?:state|commonwealth|province) of )?', '', value.casefold()) for value in values['적용 법']}
            correct = {'적용 법': places == {gold['law'].casefold()}}
        else:
            deadline = gold['deadline']
            printed = values['거절 통지 기한 문구']
            correct = {'갱신 방식': values['갱신 방식'] == [gold['mode']], '거절 통지 기한 문구': bool(printed) and all((deadline_matches(value, deadline) for value in printed))}
        for field in fields:
            totals[f'{field} · 평가'] += 1
            totals[f'{field} · 근거 겹침'] += overlap[field]
            totals[f'{field} · 값 정답'] += correct[field]
        totals['계약·질문 단위 · 값 모두 정답'] += all(correct.values())
        details.append({'case_id': case['id'], 'status': status, 'values': values, 'overlap': overlap, 'correct': correct, 'unique_evidence_ids': len({row['id'] for row in rows}) == len(rows)})
    return {'inputs_sha256': rubric['inputs_sha256'], 'totals': dict(totals), 'details': details}

def deadline_matches(value, gold):
    text = engine.normalize(value)[0].casefold()
    quantity = re.search('\\((\\d+)\\)|\\b(\\d+)\\b', text)
    if not quantity or int(quantity.group(1) or quantity.group(2)) != gold['quantity']:
        return False
    unit = re.match('\\s+((?:(?:calendar|business|working)\\s+)?(?:day|week|month|year))s?\\b', text[quantity.end():])
    return bool(unit and unit.group(1) == gold['unit'] and text.startswith(gold['qualifier']) and all((anchor in text for anchor in gold['anchors'])))

def read_evaluation_inputs(path):
    path = Path(path)
    raw = path.read_text(encoding='utf-8')
    rubric_path = path.with_name('clause_rubric.json')
    if rubric_path.exists():
        rubric = json.loads(rubric_path.read_text(encoding='utf-8'))
        if digest(raw) != rubric['inputs_sha256']:
            raise ValueError('평가 입력이 고정한 채점 기준과 일치하지 않습니다.')
    cases = json.loads(raw)
    if len({row['id'] for row in cases}) != len(cases):
        raise ValueError('평가 사례 ID가 중복되었습니다.')
    return cases

def adoption(totals, pending, repeat_totals=None):
    if pending:
        return '사람 검토 대기 · 현재 MVP C 384 (사용자 승인 AI 검토 기준)'
    first = max(totals.values())
    winners = [mode for mode, total in totals.items() if total == first]
    if len(winners) > 1:
        return 'B 256 채택' if 'B' in winners else 'A·C 우열 보류 · 현재 MVP C 384'
    winner = winners[0]
    size = VARIANTS[winner]
    if first - sorted(totals.values())[-2] >= 2:
        return f'{winner} {size} 채택'
    if repeat_totals is None:
        return '새 계약으로 추가 평가 필요 · 현재 MVP C 384'
    repeated = [mode for mode, total in repeat_totals.items() if total == max(repeat_totals.values())]
    return f'{winner} {size} 채택' if repeated == [winner] else '추가 평가에서 우열 보류 · 현재 MVP C 384'
