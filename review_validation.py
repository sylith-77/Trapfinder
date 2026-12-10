import hashlib
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
os.environ['TRAPFINDER_GEMINI_CACHE_ONLY']='1'
os.environ['HF_HUB_OFFLINE']='1'
from streamlit_trapfinder import load_engine
import verify
engine=load_engine()
OUT=ROOT/'evaluation/review_apply_20261112'
def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def save(path,value):engine.atomic_json(path,value)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
cases=engine.read_evaluation_inputs(ROOT/'evaluation/inputs.json')
before=read(ROOT/'evaluation/gemini_run/dense_hits.json')
after=read(OUT/'after/dense_hits.json')
assert before.keys()==after.keys()
ranked_checks=[]
for case in cases:
 for variant in engine.VARIANTS:
  left,right=before[case['id']][variant],after[case['id']][variant]
  assert left['query']==right['query']==case['query']
  assert len(left['hits'])==len(right['hits'])==20
  assert left['hits']==right['hits'],(case['id'],variant,'retrieval changed')
  assert all(row['contract_group_id']!=case['contract_group_id'] for row in right['hits'])
  ranked_checks.append({'case_id':case['id'],'variant':variant,'rank_id_score_payload_identical':True})
assert read(ROOT/'evaluation/gemini_run/dense_results.json')==read(OUT/'after/dense_results.json')

old=ModuleType('_review_before_runtime');old.__file__=str(ROOT/'trapfinder.ipynb');sys.modules[old.__name__]=old
exec(compile((OUT/'runtime_before.py').read_text('utf-8'),'runtime_before.py','exec'),vars(old))
assert old.embedding_metadata()==engine.embedding_metadata()
approved=read(OUT/'approved_sources/ASSISTANT_REVIEW_DRAFT.json')
original_reviews=read(ROOT/'evaluation/gemini_run/blind_review.json')
assert len(original_reviews)==145 and all(r['status']=='pending' for r in original_reviews)
contracts={};chunks={};manifests={}
for variant in engine.VARIANTS:
 m=engine.active_manifest(variant);manifests[variant]=m
 catalog=read(engine.work_path()/m['collection']/'catalog.json')
 assert catalog['manifest']==m
 contracts.update({r['contract_id']:engine.Contract(**r) for r in catalog['contracts']})
 chunks[variant]={r['chunk_id']:r for r in catalog['chunks']}
assert len(contracts)==490
assert all(engine.digest(c.text)==c.source_text_version for c in contracts.values())
assert len({tuple(m['excluded_groups']) for m in manifests.values()})==1
assert len(manifests['C']['excluded_groups'])==20

displays={'before':{},'after':{}};transitions=[];selected_before=Counter();selected_after=Counter()
def serialize(case):
 contract=case['contract']
 return {'contract_id':contract.contract_id,'source_text_version':contract.source_text_version,
         **{k:v for k,v in case.items() if k!='contract'}}
for variant in engine.VARIANTS:
 index=SimpleNamespace(contracts=contracts,chunks=chunks[variant])
 for case in cases:
  hits=[(r['chunk_id'],r['score']) for r in after[case['id']][variant]['hits']]
  pair={}
  for phase,mod in [('before',old),('after',engine)]:
   checks=[];selected=mod.select_cases(index,hits,case['question'],False,checks=checks)
   pair[phase]={'checks':checks,'displayed':[serialize(r) for r in selected]}
   displays[phase].setdefault(case['id'],{})[variant]=pair[phase]
   for selected_case in selected:
    rows=selected_case['evidence'];assert len(rows)==len({r['id'] for r in rows})
    for r in rows:
     assert r['quote']==selected_case['contract'].text[r['start']:r['end']]
     raw_ranges=engine.union_ranges((index.chunks[k]['char_start'],index.chunks[k]['char_end']) for k,_ in hits
                    if index.chunks[k]['contract_id']==selected_case['contract'].contract_id)
     assert any(start<=r['start']<=r['end']<=end for start,end in raw_ranges)
  l=pair['before']['displayed'];r=pair['after']['displayed']
  current_display=read(OUT/'after/display_checks.json')[case['id']][variant]
  assert [row['contract_id'] for row in r]==current_display['displayed_contract_ids']
  assert pair['after']['checks']==current_display['checks']
  original_display=read(ROOT/'evaluation/gemini_run/display_checks.json')[case['id']][variant]
  assert [row['contract_id'] for row in l]==original_display['displayed_contract_ids']
  before_ids={x['contract_id'] for x in l};after_ids={x['contract_id'] for x in r}
  selected_before[variant]+=len(l);selected_after[variant]+=len(r)
  transitions.append({'case_id':case['id'],'question':case['question'],'variant':variant,
    'before_contracts':[x['contract_id'] for x in l],'after_contracts':[x['contract_id'] for x in r],
    'newly_displayed':sorted(after_ids-before_ids),'no_longer_selected':sorted(before_ids-after_ids),
    'after_states':{x['contract_id']:{k:x[k] for k in ('display_status','comparison_status','warnings')} for x in r}})
save(OUT/'before_display.json',displays['before']);save(OUT/'after/display_evidence.json',displays['after'])
save(OUT/'display_delta.json',transitions)

# Re-evaluate all 180 raw top-three candidate visits, including those hidden by UI selection.
# Regex field availability and the approved semantic AI judgement remain separate.
raw_presentation=[]
for record in read(OUT/'approved_sources/ASSISTANT_REVIEW_DRAFT.json')['draft_reviews']:
 for visit in record['draft_visits']:
  variant=visit['variant'];index=SimpleNamespace(contracts=contracts,chunks=chunks[variant])
  keys=[r['chunk_id'] for r in after[record['case_id']][variant]['hits'] if r['contract_id']==record['contract_id']]
  states={}
  for phase,mod in [('before',old),('after',engine)]:
   evidence=mod.case_evidence(index,record['contract_id'],keys,record['question'],compress=False)
   available=any(row['kind']==record['question'] for row in evidence)
   displayed=any(r['contract_id']==record['contract_id'] for r in displays[phase][record['case_id']][variant]['displayed'])
   states[phase]={'primary_evidence_available':available,'displayed':displayed,'evidence':evidence}
   if phase=='after':states[phase].update(engine.evidence_presentation(record['question'],evidence))
  raw_presentation.append({'review_id':record['review_id'],'case_id':record['case_id'],'variant':variant,
   'contract_id':record['contract_id'],'approved_ai_category':record['draft_category'],
   'approved_ai_complete':visit['draft_complete_clause_comparison'],**states})
assert len(raw_presentation)==180
save(OUT/'raw_top3_presentation.json',raw_presentation)

by_case=defaultdict(set);complete=Counter();visits=Counter();categories=defaultdict(Counter)
reviewed_records=[];quote_checks=0
for record in approved['draft_reviews']:
 contract=contracts[record['contract_id']]
 assert record['source_text_version']==contract.source_text_version
 assert record['source_char_count']==len(contract.text)
 for spans in [record['candidate_ranges'], *record['draft_source_evidence'].values()]:
  for span in spans:
   assert 0<=span['start']<span['end']<=len(contract.text)
   assert span['quote']==contract.text[span['start']:span['end']],(record['review_id'],span['start'])
   quote_checks+=1
 for visit in record['draft_visits']:
  v=visit['variant'];visits[v]+=1;categories[v][record['draft_category']]+=1
  top_groups=read(OUT/'after/dense_results.json')[record['case_id']][v]
  group_contracts={cid for g in top_groups for cid in g['contracts']}
  assert record['contract_id'] in group_contracts
  for ch in visit['retrieved_chunks']:
   stored=chunks[v][ch['chunk_id']]
   assert (ch['start'],ch['end'])==(stored['char_start'],stored['char_end'])
  if visit['draft_complete_clause_comparison']:
   complete[v]+=1;by_case[v].add(record['case_id'])
 reviewed_records.append({**record,'reviewer_type':'AI','user_approved':True,
   'independent_human_review':False,'assistant_review_status':'ai_review_user_approved_for_implementation',
   'status':'pending'})
summary={v:{'questions_with_complete_candidate':len(by_case[v]),'question_count':len(cases),
    'complete_candidate_visits':complete[v],'candidate_visits':visits[v],'categories':dict(categories[v])} for v in engine.VARIANTS}
for v,s in summary.items():
 for k in ('questions_with_complete_candidate','complete_candidate_visits','candidate_visits','categories'):
  assert s[k]==approved['draft_summary'][v][k],(v,k)
save(OUT/'approved_ai_review.json',{'reviewer_type':'AI','user_approved':True,'independent_human_review':False,
 'approval_scope':'사용자가 검토 결과 및 수정 방침 승인. 독립적인 사람 재채점으로 바꾸지 않음.',
 'source_sha256':sha(OUT/'approved_sources/ASSISTANT_REVIEW_DRAFT.json'),'records':reviewed_records})
save(OUT/'approved_ai_score.json',{'reviewer_type':'AI','user_approved':True,'independent_human_review':False,
 'decision':'C384 · 고정 20건 MVP 기본값','primary_metric':'질문별 완전 비교 후보가 한 개 이상 있는 건수 (승인 AI 판정)',
 'secondary_metric':'상위 3그룹의 완전 비교 후보 방문 수 (동일 질문의 후보 방문 포함)',
 'summary':summary,'pending_human_review_records':145,
 'limitations':['20건의 고유 검색 질의는 12개입니다.','C는 A/B보다 주 지표가 1건 높습니다. 통계적 우월성·일반 정확도·사람 독립 검토 성공률로 해석하지 않습니다.',
 'AI direct_clause를 사람 검토 direct로 변환하지 않았습니다.','갱신 질문 개선·MiniLM은 이번 범위 밖입니다.']})

all_contracts=[]
for case in cases:
 text=(ROOT/'evaluation/gemini_run/sources'/f"{case['contract_id']}.txt").read_text('utf-8')
 assert engine.digest(text)==case['source_text_version']
 all_contracts.append(SimpleNamespace(contract_id=case['contract_id'],text=text,source_text_version=engine.digest(text)))
clause_report=verify.clause_score(all_contracts,ROOT/'evaluation/inputs.json')
save(OUT/'clause_score.json',clause_report)
assert clause_report['totals']['계약·질문 단위 · 값 모두 정답']==20

fingerprints=read(OUT/'before_fingerprints.json');preserved={}
for rel,digest in fingerprints['files'].items():
 preserved[rel]=sha(ROOT/rel)==digest
assert all(preserved.values()),[name for name,ok in preserved.items() if not ok]
api=read(OUT/'after/api_usage.json')
assert api['cache_only'] and api['external_http_attempts']==api['count_api_calls']==api['embedding_api_calls']==api['new_vectors']==0
client=engine.qdrant_client()
counts={v:client.count(m['collection'],exact=True).count for v,m in manifests.items()}
assert counts=={'A':55810,'B':25540,'C':16249}
assert client.count('trapfinder_a_f9029c238c7108b4912e9250',exact=True).count==17652
native=ROOT/'.local/qdrant-win/storage';assert native.exists()
status_counts=Counter(x['comparison_status'] for modes in displays['after'].values() for mode in modes.values() for x in mode['displayed'])
report={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'fixed_cases':20,'unique_queries':len({c['query'] for c in cases}),
 'searches':len(ranked_checks),'top20_rank_score_payload_identical':True,'top3_group_results_identical':True,
 'embedding_identity_unchanged':True,'protected_fingerprints_unchanged':preserved,
 'approved_ai_quote_checks':quote_checks,'approved_ai_records':len(reviewed_records),'approved_ai_summary':summary,
 'displayed_before':dict(selected_before),'displayed_after':dict(selected_after),
 'display_lists_changed':sum(t['before_contracts']!=t['after_contracts'] for t in transitions),
 'new_display_visits':sum(len(t['newly_displayed']) for t in transitions),'after_presentation_counts':dict(status_counts),
 'raw_top3_regex_newly_available':sum(not x['before']['primary_evidence_available'] and x['after']['primary_evidence_available'] for x in raw_presentation),
 'clause_regression_correct':20,'api_usage':api,'llm_api_calls':0,'qdrant_counts':counts,'bge_preserved_vectors':17652,
 'native_m3_storage_present':True,'zip_created':False,'pending_independent_human_reviews':145}
save(OUT/'validation_summary.json',report)
print(json.dumps({k:v for k,v in report.items() if k not in ('protected_fingerprints_unchanged','approved_ai_summary')},ensure_ascii=False,indent=2))
