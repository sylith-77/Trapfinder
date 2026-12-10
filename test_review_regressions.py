"""승인된 검토 수정의 로컬 회귀 검증. 임베딩·토큰 계수·LLM API를 호출하지 않습니다."""
import json
import os
from pathlib import Path
import sqlite3
import unittest
from types import SimpleNamespace

os.environ['TRAPFINDER_GEMINI_CACHE_ONLY'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
from gemini_backend import GeminiAPIEncoder, GeminiCacheMissError
from streamlit_trapfinder import load_engine

ROOT = Path(__file__).resolve().parent
engine = load_engine()


def extract(text, question):
    return engine.extract_evidence([engine.OCRPage(1, text, text)], question)


def source(contract_id):
    return (ROOT/'evaluation/gemini_run/sources'/f'{contract_id}.txt').read_text('utf-8')


def fields(rows, key):
    return [row['fields'][key] for row in rows if key in row['fields']]


class ReviewRegressions(unittest.TestCase):
    def test_six_law_constructions(self):
        cases = [
            ('This Agreement shall be interpreted and construed under the laws of New York.', 'New York'),
            ('This Agreement is governed by and will be construed under the laws of California.', 'California'),
            ('This Agreement shall be governed by and construed in accordance with English law.', '잉글랜드법'),
            ('This Agreement shall be construed according to and governed by the laws of Florida.', 'Florida'),
            ('This Agreement shall be construed and interpreted and its performance governed by the laws of California.', 'California'),
            ('The laws of the State of New York shall govern all issues arising under or relating to this Agreement.', 'the State of New York'),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual([expected], fields(extract(text, 'law')[1], '적용 법'))

    def test_law_subject_exclusions(self):
        for text in [
            'Any software governed by the laws of Germany is excluded from this Agreement.',
            'Any software shall be construed according to and governed by the laws of Germany.',
            'This Guarantee shall be governed by the laws of New York.',
            'The laws of Germany shall govern this Guarantee.',
            'The courts of New York shall have exclusive jurisdiction over this Agreement.',
            'The Company is incorporated under the laws of Germany.',
            'Patent disputes shall be governed by the laws of the United States.',
        ]:
            with self.subTest(text=text):
                self.assertEqual([], extract(text, 'law')[1])

    def test_actual_six_forms_in_retrieved_context_with_headings(self):
        expected = {'cuad-3c97a8fa10c319ede8aa':'New York',
                    'cuad-a042c0b4be2e5cd72f9b':'Florida', 'cuad-4dfa897255fc41d7708b':'잉글랜드법',
                    'cuad-7d4a4ef0cccd43c003e9':'DELAWARE', 'cuad-b14497c942cecea9e0d2':'New York',
                    'cuad-a45f70f7fbf3bfe28a21':'California'}
        approved = json.loads((ROOT/'evaluation/review_apply_20261112/approved_sources/ASSISTANT_REVIEW_DRAFT.json').read_text('utf-8-sig'))
        raw = json.loads((ROOT/'evaluation/gemini_run/dense_hits.json').read_text('utf-8'))
        exercised=set()
        for record in approved['draft_reviews']:
            cid=record['contract_id']
            if record['question']!='law' or cid not in expected:continue
            text=source(cid)
            contract=engine.Contract(cid,cid,'services',record['source_ref'],engine.digest(text),text,[],None,'')
            for visit in record['draft_visits']:
                if not visit['draft_complete_clause_comparison']:continue
                hits=raw[record['case_id']][visit['variant']]['hits']
                chunks={r['chunk_id']:r for r in hits if r['contract_id']==cid}
                index=SimpleNamespace(contracts={cid:contract},chunks=chunks)
                rows=engine.case_evidence(index,cid,list(chunks),'law',compress=False)
                with self.subTest(contract=cid,variant=visit['variant']):
                    self.assertTrue(any(expected[cid].casefold() in value.casefold() for value in fields(rows,'적용 법')))
                exercised.add(cid)
        self.assertEqual(set(expected),exercised)

    def test_negative_and_unless_are_different(self):
        self.assertEqual(['자동 갱신 없음'], fields(extract('This Agreement does not renew automatically.', 'renewal')[1], '갱신 방식'))
        text = ('This Agreement automatically renews for successive periods of one year unless either party gives '
                'written notice of non-renewal at least 30 days before the expiration of the current term.')
        status, rows = extract(text, 'renewal')
        self.assertEqual('근거 문구 확인', status)
        self.assertEqual(['자동 갱신 문구 확인'], fields(rows, '갱신 방식'))
        self.assertEqual(1, len(fields(rows, '거절 통지 기한 문구')))
        self.assertEqual(len(rows), len({row['id'] for row in rows}))

    def test_application_notice_is_not_rejection(self):
        status, rows = extract(source('cuad-fba2c2aa69244b70d1eb'), 'renewal')
        self.assertEqual([], fields(rows, '거절 통지 기한 문구'))
        self.assertTrue(any('thirty (30)' in value for value in fields(rows, '신청 통지 기한 문구')))
        self.assertEqual('복합 갱신 / 검토 필요', status)
        self.assertGreater(len(set(fields(rows, '갱신 방식'))), 1)

    def test_conditional_notice_and_missing_retrieved_context(self):
        text = source('cuad-e4446160bf83c2b1f220')
        status, rows = extract(text[57995:59245], 'renewal')
        self.assertEqual({'조건부/선택 갱신'}, set(fields(rows, '갱신 방식')))
        self.assertTrue(any('between two (2) and six (6) months' in value for value in fields(rows, '신청 통지 기한 문구')))
        self.assertEqual([], fields(rows, '거절 통지 기한 문구'))
        _, short = extract(text[58925:59245], 'renewal')
        presentation = engine.evidence_presentation('renewal', short)
        self.assertEqual([], fields(short, '신청 통지 기한 문구'))
        self.assertTrue(any('신청 기한은 미확인' in warning for warning in presentation['warnings']))

    def test_unrelated_termination_deadline_excluded(self):
        text = ('This Agreement automatically renews for successive periods of one year. '
                'Either party may terminate for breach by written notice at least 12 months before expiration. '
                'The option to purchase equipment expires on notice 90 days before expiration.')
        self.assertEqual([], fields(extract(text, 'renewal')[1], '거절 통지 기한 문구'))

    def test_followup_notice_uses_only_available_context(self):
        prior = ('This Agreement automatically renews for one year unless either party gives '
                 'notice of its intention not to renew. ')
        followup = 'Such notice must be given ninety (90) days prior to expiration of the original term.'
        self.assertEqual(1, len(fields(extract(prior+followup, 'renewal')[1], '거절 통지 기한 문구')))
        self.assertEqual([], fields(extract(followup, 'renewal')[1], '거절 통지 기한 문구'))

    def test_not_wishing_to_renew_is_not_application(self):
        text = ('This Agreement automatically renews for one year. '
                'In the event Shipper does not wish to renew, it shall notify the other party.')
        rows = extract(text, 'renewal')[1]
        self.assertEqual(['자동 갱신 문구 확인'], fields(rows, '갱신 방식'))

    def test_redacted_notice_stays_partial(self):
        for redaction in ('****', '[***]', '[* * *]'):
            text = ('This Agreement automatically renews for successive periods of one year unless a party gives '
                    f'written notice of non-renewal at least {redaction} days before expiration.')
            with self.subTest(redaction=redaction):
                status, rows = extract(text, 'renewal')
                self.assertEqual(['마스킹으로 미확인'], fields(rows, '수치 기한'))
                self.assertEqual([], fields(rows, '거절 통지 기한 문구'))
                self.assertNotEqual('근거 문구 확인', status)
                self.assertIn('부분 참고', engine.evidence_presentation('renewal', rows)['comparison_status'])

    def test_conflicting_body_schedule_laws_not_resolved(self):
        status, rows = extract(source('cuad-de06e6602d7780b711a9'), 'law')
        values = fields(rows, '적용 법')
        self.assertTrue(any('Florida' in value for value in values))
        self.assertTrue(any('New York' in value for value in values))
        self.assertFalse(any('Poland' in value for value in values))
        self.assertEqual('적용 범위 확인 필요', status)
        self.assertTrue(any('우선순위' in warning for warning in engine.evidence_presentation('law', rows)['warnings']))

    def test_state_rider_scope_not_a_single_final_law(self):
        status, rows = extract(source('cuad-d7aa4f7d04b77351294b'), 'law')
        self.assertTrue(any('Texas' in value for value in fields(rows, '적용 법')))
        self.assertTrue(any('Illinois' in value for value in fields(rows, '적용 법')))
        self.assertTrue(any('주별 수정' in value for value in fields(rows, '적용 범위')))
        self.assertEqual('적용 범위 확인 필요', status)

    def test_cached_query_and_fail_closed_missing_cache(self):
        encoder = GeminiAPIEncoder(state=engine.work_path(), cache_only=True)
        try:
            case = engine.read_evaluation_inputs(ROOT/'evaluation/inputs.json')[0]
            vectors, _ = encoder.encode_query([case['query']])
            self.assertEqual(768, len(vectors[0]))
            for call in (lambda: encoder.encode_query(['__review_missing_query_no_external_call__']),
                         lambda: encoder.count_text('__review_missing_count_no_external_call__'),
                         lambda: encoder.request('GET', ''),
                         lambda: encoder._request_once('GET', '')):
                with self.assertRaises(GeminiCacheMissError):
                    call()
            with self.assertRaises(sqlite3.OperationalError):
                encoder.db.execute("INSERT INTO token_counts VALUES ('__must_not_write__', 1)")
            self.assertIsNone(encoder.http)
            self.assertEqual(0, encoder.stats['external_http_attempts'])
            self.assertEqual(0, encoder.stats['embedding_api_calls'])
            self.assertEqual(0, encoder.stats['count_api_calls'])
        finally:
            encoder.db.close()

    def test_c_default_and_approved_ai_is_not_human_review(self):
        self.assertEqual('C', engine.DEFAULT_VARIANT)
        self.assertIn('C 384', engine.adoption({'A': 0, 'B': 0, 'C': 0}, 145))
        original = json.loads((ROOT/'evaluation/gemini_run/blind_review.json').read_text('utf-8'))
        self.assertEqual(145, len(original))
        self.assertTrue(all(row['status'] == 'pending' for row in original))


if __name__ == '__main__':
    unittest.main(verbosity=2)
