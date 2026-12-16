"""실검색 완료 후 원문 전체를 보존한 검토 자료를 생성합니다. 사람 판정은 쓰지 않습니다."""
import json
import os
from pathlib import Path
from streamlit_trapfinder import load_engine

engine = load_engine()
engine.read_env()
folder = engine.evaluation_directory()
out = engine.evaluation_output_directory()
out.mkdir(exist_ok=True)
cases = engine.read_evaluation_inputs(folder / 'inputs.json')
reviews = json.loads((out/'blind_review.json').read_text('utf-8'))
results = json.loads((out/'dense_results.json').read_text('utf-8'))
hits = json.loads((out/'dense_hits.json').read_text('utf-8'))
display = json.loads((out/'display_checks.json').read_text('utf-8'))
contracts, mapping = engine.load_cuad(os.environ['CUAD_ROOT'])
by_id = {row.contract_id: row for row in contracts}
case_by_id = {row['id']: row for row in cases}
sources = out/'sources'
sources.mkdir(exist_ok=True)
contexts = []
for cid in sorted({row['contract_id'] for row in reviews} | {row['contract_id'] for row in cases}):
    contract = by_id[cid]
    assert engine.digest(contract.text) == contract.source_text_version
    (sources/f'{cid}.txt').write_text(contract.text, 'utf-8')

def expanded(contract, left, right):
    overlapping = [(start, end) for start, end in engine.sentences(contract.text)
                   if left < end and start < right]
    if overlapping:
        left = min(left, overlapping[0][0])
        right = max(right, overlapping[-1][1])
    return {'start': left, 'end': right, 'quote': contract.text[left:right]}

for record in reviews:
    case = case_by_id[record['case_id']]
    contract = by_id[record['contract_id']]
    assert record['source_text_version'] == contract.source_text_version
    assert record['source_char_count'] == len(contract.text)
    status, evidence = engine.extract_evidence([engine.OCRPage(1, contract.text, contract.text)], case['question'])
    labels = [{'label': label, **expanded(contract, left, right),
               'official_start': left, 'official_end': right}
              for label, left, right in contract.labels if label in engine.LABELS[case['question']]]
    visits = {}
    for mode, groups in results[case['id']].items():
        for rank, group in enumerate(groups, 1):
            if contract.contract_id not in group['contracts']:
                continue
            ranges = group['contracts'][contract.contract_id]
            visits[mode] = {'group_rank': rank, 'ranges': ranges,
                            'chunks': [hit for hit in hits[case['id']][mode]['hits']
                                       if hit['contract_id'] == contract.contract_id],
                            'displayed': contract.contract_id in display[case['id']][mode]['displayed_contract_ids']}
    contexts.append({'review_id': record['review_id'], 'case_id': case['id'],
                     'question': case['question'], 'contract_id': contract.contract_id,
                     'title': contract.title, 'contract_type': contract.contract_type,
                     'source_text_version': contract.source_text_version,
                     'source_char_count': len(contract.text),
                     'full_source_file': f'sources/{contract.contract_id}.txt',
                     'official_label_sentence_contexts': labels,
                     'full_source_rule_status': status, 'full_source_rule_evidence': evidence,
                     'visits': visits})
engine.atomic_json(out/'candidate_contexts.json', contexts)
text = ['# 고정 20건 실검색 검토 자료', '',
        '사람 판정 전 원문 확인 자료입니다. 공식 라벨 위치, 전체 원문의 규칙 추출값, 실제 검색 청크와 화면 표시 여부는 서로 다른 기록입니다.', '',
        '모든 인용 좌표는 후보 자신의 전체 원문에 대한 시작 포함·끝 제외 문자 범위입니다. `sources/`에는 전체 정본을 보존했습니다. 이 생성기는 `blind_review.json`의 사람 상태를 변경하지 않습니다.', '']
for case in cases:
    own = by_id[case['contract_id']]
    text += [f"## {case['id']}", '', f"질의: `{case['query']}`", '',
             f"내 계약: {own.title} · 유형 {own.contract_type} · 원문 `{own.source_text_version}`", '',
             f"[내 계약 전체 원문](sources/{own.contract_id}.txt)", '']
    for name, spans in case['required'].items():
        text += [f'**내 계약 정답: {name}**', '']
        for span in spans:
            text += [f"문자 {span['start']}–{span['end']}", '', '> '+span['quote'].replace('\n','\n> '), '']
    for row in [item for item in contexts if item['case_id'] == case['id']]:
        text += [f"### 후보 {row['contract_id']} · 검토 {row['review_id']}", '', row['title'], '',
                 f"유형 {row['contract_type']} · 전체 {row['source_char_count']}자 · 원문 `{row['source_text_version']}`", '',
                 f"[후보 전체 원문]({row['full_source_file']})", '',
                 '사람 판정: 대기. 직접 비교 가능 여부와 충분한 정답 범위를 확인해 주세요.', '',
                 '방식 | 상위 그룹 순위 | 실제 검색 청크 수 | 화면 표시',
                 '--- | ---: | ---: | ---']
        for mode, visit in row['visits'].items():
            text += [f"{mode} | {visit['group_rank']} | {len(visit['ranges'])} | {'표시' if visit['displayed'] else '표시 단계에서 제외'}"]
        text += ['', '**후보 전체 원문의 공식 라벨 문맥**', '']
        for span in row['official_label_sentence_contexts']:
            text += [f"{span['label']} · 공식 {span['official_start']}–{span['official_end']} · 문맥 {span['start']}–{span['end']}", '',
                     '> '+span['quote'].replace('\n','\n> '), '']
        text += ['**전체 원문의 규칙 추출값**', '', '```json',
                 json.dumps([{'start': e['start'], 'end': e['end'], 'fields': e['fields']}
                             for e in row['full_source_rule_evidence']],ensure_ascii=False,indent=2), '```', '',
                 '**실제 검색 청크**', '']
        seen = set()
        for mode, visit in row['visits'].items():
            for hit in visit['chunks']:
                if hit['chunk_id'] in seen: continue
                seen.add(hit['chunk_id'])
                text += [f"{mode} · 순위 {hit['rank']} · {hit['chunk_id']} · 문자 {hit['char_start']}–{hit['char_end']}", '',
                         '> '+by_id[hit['contract_id']].text[hit['char_start']:hit['char_end']].replace('\n','\n> '), '']
(out/'CANDIDATE_REVIEW.md').write_text('\n'.join(text), 'utf-8')
print('검토 후보', len(contexts), '원문', len(list(sources.glob('*.txt'))))
