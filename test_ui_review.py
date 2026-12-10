"""UI review regressions using source text, stored chunks, and mocked generation only."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from contextlib import nullcontext

os.environ['TRAPFINDER_GEMINI_CACHE_ONLY'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
import streamlit_trapfinder as app

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'evaluation/ui_review_20261116'
engine = app.load_engine()


def text_rows(text, question):
    return engine.extract_evidence([engine.OCRPage(1, text, text)], question)


def field_values(rows, name):
    return [row['fields'][name] for row in rows if name in row['fields']]


def stored_index():
    manifest = engine.active_manifest('C')
    catalog = json.loads((engine.work_path()/manifest['collection']/'catalog.json').read_text('utf-8'))
    wanted = {'cuad-0092a005473605dc3628', 'cuad-e4446160bf83c2b1f220', 'cuad-a831a52ab4c5fe063a64'}
    return SimpleNamespace(
        contracts={c['contract_id']:engine.Contract(**c) for c in catalog['contracts'] if c['contract_id'] in wanted},
        chunks={c['chunk_id']:c for c in catalog['chunks'] if c['contract_id'] in wanted},
    )


class State(dict):
    def __getattr__(self, key): return self[key]
    def __setattr__(self, key, value): self[key] = value


class FakeStreamlit:
    def __init__(self, pages):
        self.upload = SimpleNamespace(name='quoted_text_fixture.png', getvalue=lambda:b'text-stage-fixture')
        self.session_state = State(ocr_pages=pages, upload_identity=app.upload_identity([self.upload]))
        self.rendered = []
    def file_uploader(self, *args, **kwargs): return [self.upload]
    def cache_resource(self, **kwargs): return lambda function:function
    def button(self, label, **kwargs):
        return label in ('자동 갱신·준거법 비교', '한국어 비교 설명 생성') and not kwargs.get('disabled', False)
    def expander(self, *args, **kwargs): return nullcontext()
    def popover(self, *args, **kwargs): return nullcontext()
    def spinner(self, *args, **kwargs): return nullcontext()
    def tabs(self, labels): return [nullcontext() for _ in labels]
    def number_input(self, *args, **kwargs): return 0
    def text_area(self, label, value, **kwargs): return value
    def text_input(self, *args, **kwargs): return ''
    def checkbox(self, *args, **kwargs): return True
    def __getattr__(self, kind):
        return lambda *args, **kwargs:self.rendered.append((kind, args[0] if args else None))


class UIReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine.read_env()
        cls.index = stored_index()
        cls.martin = cls.index.contracts['cuad-a831a52ab4c5fe063a64']
        # The upload lives in Streamlit session memory, not a persisted OCR artifact.
        # Use the user's exact renewal/Texas excerpts, as authorized in the review document.
        instructions=(OUT/'CODEX_UI_REVIEW.md').read_text('utf-8-sig')
        excerpts=[line[2:] for line in instructions.splitlines() if line.startswith('> ')]
        assert len(excerpts)==2
        cls.pages=[engine.OCRPage(number,text,text) for number,text in enumerate(excerpts,1)]
        cls.own = {q:engine.extract_evidence(cls.pages,q) for q in ('renewal','law')}
        cls.palmer_key = next(k for k,r in cls.index.chunks.items() if r['contract_id']=='cuad-0092a005473605dc3628'
                              and (r['char_start'],r['char_end'])==(11578,13501))
        cls.stamps_key = next(k for k,r in cls.index.chunks.items() if r['contract_id']=='cuad-e4446160bf83c2b1f220'
                              and (r['char_start'],r['char_end'])==(58925,60352))
        old = SimpleNamespace(__file__=str(ROOT/'trapfinder.ipynb'))
        before = importlib.util.module_from_spec(importlib.util.spec_from_loader('_ui_review_before',loader=None))
        before.__file__ = old.__file__
        sys.modules[before.__name__] = before
        exec(compile((OUT/'runtime_before.py').read_text('utf-8'),'ui_review_before','exec'),vars(before))
        before.read_env()
        cls.before = before
        cls.palmer_before = before.case_evidence(cls.index,'cuad-0092a005473605dc3628',[cls.palmer_key],'law',compress=False)
        cls.palmer_after = engine.case_evidence(cls.index,'cuad-0092a005473605dc3628',[cls.palmer_key],'law',compress=False)
        cls.stamps = engine.case_evidence(cls.index,'cuad-e4446160bf83c2b1f220',[cls.stamps_key],'renewal',compress=False)

    def cases(self, question, legacy=False):
        cid = 'cuad-0092a005473605dc3628' if question=='law' else 'cuad-e4446160bf83c2b1f220'
        rows = (self.palmer_before if legacy else self.palmer_after) if question=='law' else self.stamps
        return [{'contract':self.index.contracts[cid], 'evidence':copy.deepcopy(rows), 'summary':'',
                 **engine.evidence_presentation(question,rows)}]

    def test_passive_renewal_hides_irrelevant_application_field(self):
        status, rows = self.own['renewal']
        self.assertNotIn('신청 통지 기한 문구',app.missing_renewal_fields(rows))
        self.assertEqual(['자동 갱신 문구 확인'],field_values(rows,'갱신 방식'))
        self.assertEqual(['successive one year'],field_values(rows,'갱신 기간 문구'))
        self.assertEqual(['30 days prior to the expiration of the Initial Term or Renewal Term'],field_values(rows,'거절 통지 기한 문구'))
        self.assertEqual(['written notice'],field_values(rows,'통지 방법 문구'))
        self.assertEqual('근거 문구 확인',status)
        self.assertEqual(len(rows),len({r['id'] for r in rows}))
        for q in ('renewal','law'):
            self.assertEqual(self.before.extract_evidence(self.pages,q),self.own[q])

    def test_conditional_and_mixed_keep_application_context(self):
        self.assertEqual(['조건부/선택 갱신'],field_values(self.stamps,'갱신 방식'))
        self.assertIn('신청 통지 기한 문구',app.missing_renewal_fields(self.stamps))
        self.assertEqual([],field_values(self.stamps,'거절 통지 기한 문구'))
        self.assertTrue(any('신청 기한은 미확인' in x for x in engine.evidence_presentation('renewal',self.stamps)['warnings']))
        source=(ROOT/'evaluation/gemini_run/sources/cuad-fba2c2aa69244b70d1eb.txt').read_text('utf-8')
        status,rows=text_rows(source,'renewal')
        self.assertEqual('복합 갱신 / 검토 필요',status)
        self.assertTrue(field_values(rows,'신청 통지 기한 문구'))
        self.assertTrue(engine.evidence_presentation('renewal',rows)['warnings'])

    def test_palmer_heading_changes_only_title_metadata(self):
        self.assertEqual(1,len(self.palmer_before))
        before,after=self.palmer_before[0],self.palmer_after[0]
        self.assertEqual('4.2. Upon Termination.',before['section'])
        self.assertEqual('Governing Law',after['section'])
        self.assertEqual('Governing Law',engine.evidence_display_title(before))
        for key in ('id','start','end','quote','kind','fields','pdf_page','chunk_ids'):
            self.assertEqual(before[key],after[key],key)
        self.assertEqual('C:cuad-0092a005473605dc3628:11578-13501:law:11617',after['id'])
        self.assertEqual(5,after['pdf_page'])
        self.assertEqual(['the State of New York'],field_values([after],'적용 법'))
        self.assertEqual(['4.2. Upon Termination.'],after['chunk_section_titles'])

    def test_unknown_title_omitted_and_contract_laws_kept_separate(self):
        quote='4.2. Upon Termination. This Agreement is governed by the laws of New York.'
        row={'id':f"C:x:0-{len(quote)}:law:{quote.index('governed')}",'start':0,'quote':quote,'kind':'law','section':'4.2. Upon Termination.'}
        self.assertIsNone(engine.evidence_display_title(row))
        self.assertEqual(['the State of Texas'],field_values(self.own['law'][1],'적용 법'))
        for rows in (self.own['law'][1],self.palmer_after):
            self.assertEqual([],engine.evidence_presentation('law',rows)['warnings'])

    def test_unconfigured_generation_skips_chat_and_error_is_reported(self):
        with patch.dict(os.environ,{'TRAPFINDER_LLM_URL':'','TRAPFINDER_LLM_MODEL':''}):
            def forbidden(*args):raise AssertionError('Unconfigured chat must not run')
            answer=engine.explain('law',self.own['law'][1],self.cases('law'),chat=forbidden)
            self.assertEqual('미설정',answer['status'])
            self.assertEqual([],answer['claims'])
        with patch.dict(os.environ,{'TRAPFINDER_LLM_URL':'http://mock.invalid/v1','TRAPFINDER_LLM_MODEL':'mock','TRAPFINDER_LLM_USER_EVIDENCE':'1'}):
            def fail(*args):raise ValueError('mock invalid JSON')
            self.assertEqual('LLM 설명 실패 (ValueError)',engine.explain('law',self.own['law'][1],self.cases('law'),True,chat=fail)['status'])

    def test_compare_button_to_mocked_generation_to_visible_claims(self):
        fake=FakeStreamlit(self.pages)
        proxy=SimpleNamespace(**vars(engine))
        proxy.read_env=lambda *args:None
        proxy.SearchIndex=lambda *args,**kwargs:self.index
        searches=[];chat_calls=[]
        def search(index,pages,question,**kwargs):
            searches.append(question)
            return {'cases':self.cases(question),'relaxed':False,'excluded':[],'rerank_error':None}
        def chat(endpoint,system,data,schema):
            from test_generation import mock_answer
            chat_calls.append(data)
            return mock_answer(data)
        proxy.search_cases=search
        proxy.explain=lambda q,own,cases,allow_user:engine.explain(q,own,cases,allow_user,chat=chat)
        with patch.dict(os.environ,{'TRAPFINDER_LLM_URL':'http://mock.invalid/v1','TRAPFINDER_LLM_MODEL':'mock','TRAPFINDER_LLM_USER_EVIDENCE':'1'}), \
             patch.dict(sys.modules,{'streamlit':fake}), patch.object(app,'load_engine',return_value=proxy), \
             patch.object(engine,'urlopen',side_effect=AssertionError('External model calls prohibited')):
            app.main()
        self.assertEqual(['renewal','law'],searches)
        self.assertEqual(2,len(chat_calls))
        self.assertEqual(2,sum(kind=='subheader' and value=='한국어 비교 설명' for kind,value in fake.rendered))
        self.assertTrue(any(kind=='text' and str(value).startswith('사용자 계약은 1년씩') for kind,value in fake.rendered))
        self.assertTrue(any(kind=='text' and 'the State of New York' in str(value) for kind,value in fake.rendered))
        # Governing-law facts now use the same explicit-consent path as renewal facts.
        law_data=next(data for data in chat_calls if data['question']==engine.QUESTIONS['law'])
        self.assertTrue(any(f['source_id']=='USER' and f['field']=='적용 법' for f in law_data['facts']))

    def test_compare_without_generation_button_does_not_call_model(self):
        fake=FakeStreamlit(self.pages)
        fake.button=lambda label,**kwargs:label=='자동 갱신·준거법 비교'
        proxy=SimpleNamespace(**vars(engine));proxy.read_env=lambda *args:None
        proxy.SearchIndex=lambda *args,**kwargs:self.index
        proxy.search_cases=lambda index,pages,q,**kwargs:{'cases':self.cases(q),'relaxed':False,'excluded':[],'rerank_error':None}
        def forbidden(*args,**kwargs):raise AssertionError('Comparison/rerun must not generate')
        proxy.explain=forbidden
        with patch.dict(os.environ,{'TRAPFINDER_LLM_URL':'http://mock.invalid/v1','TRAPFINDER_LLM_MODEL':'mock','TRAPFINDER_LLM_USER_EVIDENCE':'1'}), \
             patch.dict(sys.modules,{'streamlit':fake}),patch.object(app,'load_engine',return_value=proxy):
            app.main()
        self.assertTrue(fake.session_state['comparison'])
        self.assertTrue(all(not r['explanation'].get('summary') for r in fake.session_state['comparison'][1].values()))

    def test_streamlit_renders_titles_and_relevant_missing_fields(self):
        from streamlit.testing.v1 import AppTest
        results={}
        for q in ('renewal','law'):
            cases=self.cases(q,legacy=True)
            for case in cases:
                contract=case['contract']
                case['contract']={name:getattr(contract,name) for name in ('title','contract_id','contract_type','source_ref')}
            status,own=self.own[q]
            results[q]={'status':status,'own':own,'search':{'cases':cases,'relaxed':False,'excluded':[],'rerank_error':None},
                'explanation':{'status':'미설정','claims':[],'checks':[],'rejected':0}}
        data=ROOT/'.local/ui_review_render_data.json';data.write_text(json.dumps(results,ensure_ascii=False),'utf-8')
        fixture=ROOT/'.local/ui_review_render_probe.py'
        fixture.write_text('''import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import streamlit as st
from streamlit_trapfinder import load_engine,show_results
engine=load_engine()
results=json.loads(Path(__file__).with_name('ui_review_render_data.json').read_text('utf-8'))
for item in results.values():
    for case in item['search']['cases']:case['contract']=SimpleNamespace(**case['contract'])
show_results(st,engine,results)
''','utf-8')
        view=AppTest.from_file(str(fixture)).run(timeout=30)
        self.assertFalse(view.exception)
        captions='\n'.join(x.value for x in view.caption)
        self.assertNotIn('신청 통지 기한 문구 · 제공 사진에서 미확인',captions)
        self.assertIn('근거 제목: Governing Law',captions)
        self.assertNotIn('4.2. Upon Termination.',captions)
        self.assertIn('PDF 5페이지',captions)
        self.assertTrue(any('신청 기한은 미확인' in x.value for x in view.warning))
        # Render conditional renewal as the uploaded text as well.
        row=self.stamps[0]
        condition=row['quote']
        results['renewal']['status'],results['renewal']['own']=text_rows(condition,'renewal')
        data.write_text(json.dumps(results,ensure_ascii=False),'utf-8')
        conditional=AppTest.from_file(str(fixture)).run(timeout=30)
        self.assertFalse(conditional.exception)
        self.assertTrue(any('신청 통지 기한 문구 · 제공 사진에서 미확인' in x.value for x in conditional.caption))


if __name__=='__main__':
    unittest.main(verbosity=2)
