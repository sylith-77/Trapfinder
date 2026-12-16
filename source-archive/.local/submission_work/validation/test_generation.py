"""Natural explanation, provenance, security and cache tests. HTTP responses are mocked."""
import copy
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from src.generation import GenerationError, generate, request_target
from generation_demo import load_demo
from src.app import load_engine, generate_comparison_explanations, reset_upload_state

ROOT = Path(__file__).resolve().parent
engine = load_engine()


def mock_answer(data):
    # Test-only responses. Production never selects or fills a canned natural-language answer.
    summary = ('사용자 계약의 준거법은 Texas이고, 별도의 CUAD 비교 계약은 New York입니다. 서로 다른 계약의 조건 차이입니다.'
               if data['question_id'] == 'law' else
               '사용자 계약은 1년씩 자동 갱신되며 최초 또는 갱신 기간 만료 30일 전 상대방에게 서면으로 갱신 거절을 통지합니다. '
               'CUAD 사례는 적극적인 갱신 신청 통지가 필요한 조건부 갱신이며 구체적 신청 기한은 검색 문맥에서 미확인입니다.')
    return {'summary_ko': summary, 'comparison_scope': 'different_contracts',
        'fact_ids': [f['id'] for f in data['facts']],
        'user_refs': [r['id'] for s in data['sources'] if s['role']=='user' for r in s['evidence']],
        'case_refs': [r['id'] for s in data['sources'] if s['role']=='cuad' for r in s['evidence']],
        'warning_codes': [w['code'] for w in data['warnings']]}


class GenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine.read_env(ROOT)
        cls.demo = load_demo(engine)

    def context(self, q):
        item = self.demo[q]
        return engine.generation_input(q, item['own'], item['search']['cases'])

    def test_original_model_written_summary_is_preserved(self):
        for q in ('law', 'renewal'):
            data, refs = self.context(q)
            answer = mock_answer(data)
            result = engine.validate_natural_explanation(answer, q, data, refs)
            self.assertEqual(answer['summary_ko'], result['summary'])
            self.assertTrue(any(r['role']=='user' for r in result['references']))
            self.assertTrue(any(r['role']=='cuad' for r in result['references']))

    def test_unknown_refs_missing_facts_and_warnings_rejected(self):
        data, refs = self.context('renewal')
        for key, value in [('case_refs',['U1']), ('fact_ids',[]), ('warning_codes',[])]:
            with self.subTest(key=key):
                bad=mock_answer(data);bad[key]=value
                with self.assertRaises(ValueError):engine.validate_natural_explanation(bad,'renewal',data,refs)

    def test_canonical_uncertainty_warning_survives_short_model_prose(self):
        data,refs=self.context('renewal');answer=mock_answer(data)
        answer['summary_ko']='사용자 계약은 1년씩 자동 갱신되며 최초 기간 또는 갱신 기간 만료 30일 전 상대방에게 서면 거절 통지합니다. 비교 계약은 적극적 갱신 신청 통지가 필요한 조건부 갱신입니다.'
        result=engine.validate_natural_explanation(answer,'renewal',data,refs)
        self.assertEqual(answer['summary_ko'],result['summary'])
        self.assertTrue(any('신청 기한은 미확인' in w['message'] for w in result['warnings']))

    def test_metadata_identifier_digits_are_not_deadline_values(self):
        data,refs=self.context('law');answer=mock_answer(data)
        label=data['sources'][1]['label'];answer['summary_ko']+=' '+label+' F1과 U1 및 F2와 C1E1을 참조합니다.'
        self.assertTrue(engine.validate_natural_explanation(answer,'law',data,refs)['summary'])
        answer['summary_ko']+=' 45일'
        with self.assertRaises(ValueError):engine.validate_natural_explanation(answer,'law',data,refs)

    def test_deadline_anchors_and_recipient_are_required(self):
        data,refs=self.context('renewal');answer=mock_answer(data)
        for omitted in ('최초 또는 갱신 기간','상대방'):
            bad=copy.deepcopy(answer);bad['summary_ko']=bad['summary_ko'].replace(omitted,'')
            with self.assertRaises(ValueError):engine.validate_natural_explanation(bad,'renewal',data,refs)

    def test_rejection_paraphrase_keeps_notice_purpose(self):
        data,refs=self.context('renewal');answer=mock_answer(data)
        answer['summary_ko']=answer['summary_ko'].replace('서면으로 갱신 거절을 통지합니다','갱신을 막기 위해 서면 통지합니다')
        self.assertTrue(engine.validate_natural_explanation(answer,'renewal',data,refs)['summary'])

    def test_unsupported_qualifier_delivery_number_and_jurisdiction_rejected(self):
        for q, extra in [('renewal','최소'), ('renewal','이메일'), ('renewal','45일'), ('law','법원 관할')]:
            with self.subTest(extra=extra):
                data,refs=self.context(q);bad=mock_answer(data);bad['summary_ko']+=' '+extra
                with self.assertRaises(ValueError):engine.validate_natural_explanation(bad,q,data,refs)

    def test_quotes_are_limited_to_existing_input_and_do_not_mutate_facts(self):
        data,refs=self.context('renewal')
        original=self.demo['renewal']['search']['cases'][0]['evidence'][0]['quote']
        self.assertTrue(all(r['quote'] in original for r in refs.values() if r['role']=='cuad'))
        self.assertFalse(any('45' in r['quote'] for r in refs.values() if r['role']=='cuad'))
        self.assertIn('적용 법',engine.user_fields(self.demo['law']['own'])[0]['fields'])

    def test_same_input_model_prompt_reuses_result_and_file_change_clears_cache(self):
        calls=[]
        def callback(endpoint,system,data,schema):calls.append(data);return mock_answer(data)
        proxy=type('EngineProxy',(),{})()
        proxy.pending_explanation=engine.pending_explanation
        proxy.explanation_cache_key=engine.explanation_cache_key
        proxy.explain=lambda q,own,cases,allow:engine.explain(q,own,cases,allow,chat=callback)
        with patch.dict(os.environ,{'TRAPFINDER_LLM_URL':'https://generativelanguage.googleapis.com/v1beta/openai/',
                'TRAPFINDER_LLM_MODEL':'gemini-3.5-flash-lite','TRAPFINDER_LLM_USER_EVIDENCE':'1'}):
            cache={};results=copy.deepcopy(self.demo)
            generate_comparison_explanations(proxy,results,True,cache)
            self.assertEqual(2,len(calls));self.assertTrue(all(v['explanation'].get('summary') for v in results.values()))
            generate_comparison_explanations(proxy,results,True,cache)
            self.assertEqual(2,len(calls))
            first=engine.explanation_cache_key('law',results['law']['own'],results['law']['search']['cases'],True)
            with patch.object(__import__('src.generation',fromlist=['']), 'GENERATION_PROMPT_VERSION','changed'):
                self.assertNotEqual(first,engine.explanation_cache_key('law',results['law']['own'],results['law']['search']['cases'],True))
        state={'upload_identity':('old',),'explanation_cache':cache,'comparison':results}
        reset_upload_state(state,('new',));self.assertNotIn('explanation_cache',state);self.assertNotIn('comparison',state)

    def test_http_body_auth_usage_and_no_redirect_retry(self):
        requests=[]
        def transport(request):
            requests.append(request);body=json.loads(request.content)
            self.assertNotIn('temperature',body);self.assertNotIn('tools',body)
            self.assertEqual(4096,body['max_tokens'])
            return httpx.Response(200,json={'model':'gemini-3.5-flash-lite','usage':{'prompt_tokens':100,
                'completion_tokens':50,'completion_tokens_details':{'reasoning_tokens':20}},
                'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'ok':True})}}]})
        with patch.dict(os.environ,{'GEMINI_API_KEY':'TEST_KEY_NEVER_NETWORK','TRAPFINDER_LLM_MAX_TOKENS':'4096'}):
            reply=generate(('https://generativelanguage.googleapis.com/v1beta/openai/','gemini-3.5-flash-lite'),
                'test',{}, {},transport=httpx.MockTransport(transport))
            self.assertEqual(1,len(requests));self.assertEqual('/v1beta/openai/chat/completions',requests[0].url.path)
            self.assertEqual(50,reply.metadata['output_tokens_including_reasoning']);self.assertEqual(30,reply.metadata['visible_output_tokens'])
            redirects=[]
            def redirect(request):redirects.append(request);return httpx.Response(307,headers={'location':'https://example.com'})
            with self.assertRaises(GenerationError):
                generate(('https://generativelanguage.googleapis.com/v1beta/openai/','gemini-3.5-flash-lite'),
                    'test',{}, {},transport=httpx.MockTransport(redirect))
            self.assertEqual(1,len(redirects))

    def test_google_key_never_used_for_other_hosts_or_insecure_urls(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'TEST_KEY','TRAPFINDER_LLM_KEY':''}):
            for url in ('http://generativelanguage.googleapis.com/v1beta/openai','https://generativelanguage.googleapis.com.evil.test/v1beta/openai',
                        'https://example.com/v1beta/openai','https://generativelanguage.googleapis.com/v1beta/openai?x=1'):
                with self.subTest(url=url), self.assertRaises(ValueError):request_target(url,'gemini-3.5-flash-lite')
            self.assertEqual('',request_target('http://127.0.0.1:11434/v1','legacy-local')[1])

    def test_truncated_response_is_not_shown_as_success(self):
        def short(request):return httpx.Response(200,json={'choices':[{'finish_reason':'length','message':{'content':'{"x"'}}], 'usage':{}})
        with patch.dict(os.environ,{'GEMINI_API_KEY':'TEST_KEY'}), self.assertRaises(GenerationError) as raised:
            generate(('https://generativelanguage.googleapis.com/v1beta/openai/','gemini-3.5-flash-lite'),'test',{}, {},transport=httpx.MockTransport(short))
        self.assertEqual('length',raised.exception.info['finish_reason'])

    def test_no_consent_never_calls_model_and_failures_keep_original_results(self):
        item=self.demo['law']
        def forbidden(*args):raise AssertionError('Must not send without consent')
        self.assertEqual('근거 전송 동의 필요',engine.explain('law',item['own'],item['search']['cases'],False,chat=forbidden)['status'])
        def fail(*args):raise ValueError('mock failure')
        result=engine.explain('law',item['own'],item['search']['cases'],True,chat=fail)
        self.assertFalse(result.get('summary'));self.assertTrue(item['own']);self.assertTrue(item['search']['cases'])


if __name__=='__main__':
    unittest.main(verbosity=2)
