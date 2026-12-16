"""완료된 색인·계수·오류·검색을 요약합니다. 임베딩 API는 호출하지 않습니다."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import sys

root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from streamlit_trapfinder import load_engine
engine=load_engine();engine.read_env()
state=engine.work_path();out=engine.evaluation_output_directory()
def read(path):return json.loads(Path(path).read_text('utf-8'))
summary={'model':engine.embedding_metadata(),'variants':{},'actual_errors':[]}
signatures=[]
for mode in 'ABC':
    manifest=engine.active_manifest(mode)
    catalog=read(state/manifest['collection']/'catalog.json')
    assert len(catalog['chunks'])==manifest['chunks']
    signature=sorted((row['contract_id'],row['contract_group_id'],row['source_text_version']) for row in catalog['contracts'])
    signatures.append(signature)
    lengths=[row['gemini_input_tokens'] for row in catalog['chunks']]
    assert all(isinstance(n,int) and n<=1984 for n in lengths)
    summary['variants'][mode]={'chunks':len(lengths),'contracts':manifest['contracts'],
        'collection':manifest['collection'],'index_version':manifest['index_version'],
        'gemini_input_tokens_sum_including_reused_chunks':sum(lengths),'gemini_input_tokens_min':min(lengths),
        'gemini_input_tokens_median':statistics.median(lengths),'gemini_input_tokens_max':max(lengths),
        'bge_body_tokens_sum':sum(row['token_count'] for row in catalog['chunks']),
        'bge_body_tokens_max':max(row['token_count'] for row in catalog['chunks']),
        'mean_bge_overlap':statistics.mean(row['overlap_actual'] for row in catalog['chunks']),
        'snapshot':read(state/manifest['collection']/'qdrant_snapshot.json'),
        'last_build_run':read(state/f'progress_{mode}.json')}
assert all(signature==signatures[0] for signature in signatures)
summary['same_candidate_sources_and_groups']=True
summary['fixed_inputs_sha256']=hashlib.file_digest((engine.evaluation_directory()/'inputs.json').open('rb'),'sha256').hexdigest()
assert summary['fixed_inputs_sha256']=='dcb5eaa370ed45524b94d0a685e3a22f5a05bb7659dc5a9f8cbf60c970b58dc0'
with sqlite3.connect(state/'gemini_cache.sqlite3') as db:
    summary['cached_unique_token_counts']=db.execute('SELECT count(*) FROM token_counts').fetchone()[0]
    summary['cached_successful_vectors']=db.execute('SELECT count(*) FROM vectors').fetchone()[0]
    summary['cached_token_count_sum_including_probes']=db.execute('SELECT sum(tokens) FROM token_counts').fetchone()[0]
calls=[json.loads(line) for line in (state/'api_calls.jsonl').read_text('utf-8').splitlines()]
summary['successful_embedding_http_responses']=dict(Counter(row['task_type'] for row in calls))
summary['successful_embedding_response_vectors_including_reverse_order_probe']=sum(row['returned_vectors'] for row in calls)
summary['successful_embedding_http_seconds']=sum(row['seconds'] for row in calls)
for name in ['interruption_001.json','interruption_002.json']:
    record=read(out/name)
    summary['actual_errors'].append(record['status_before_resume']['last_api_error'])
if (state/'api_errors.jsonl').exists():
    summary['actual_errors'] += [json.loads(line) for line in (state/'api_errors.jsonl').read_text('utf-8').splitlines()]
summary['observed_429_count']=sum(row.get('http_status')==429 for row in summary['actual_errors'])
run_stats=[read(out/'interruption_001.json')['progress_before_resume']['encoder_stats'],
           read(out/'interruption_002.json')['progress_before_resume']['encoder_stats'],
           summary['variants']['C']['last_build_run']['encoder_stats'],
           read(out/'vector_probe.json')['stats'],read(out/'benchmark.json')['encoder_stats']]
summary['observed_count_api_counter_sum_including_errors_and_probes']=sum(row['count_api_calls'] for row in run_stats)+1
probe_query_calls=read(out/'vector_probe.json')['query_vector_count']
small=read(out/'benchmark.json')
small_query_calls=small['encoder_stats']['embedding_api_calls']-sum(row['embedding_api_calls'] for row in small['variants'].values())
evaluation_query_calls=sum(row['task_type']=='RETRIEVAL_QUERY' for row in calls)-probe_query_calls-small_query_calls
summary['evaluation_new_unique_query_requests']=evaluation_query_calls
summary['observed_count_api_counter_sum_including_errors_and_probes']+=evaluation_query_calls
summary['observed_count_api_service_seconds_sum']=sum(row['count_api_seconds'] for row in run_stats)+read(out/'access_probe.json')['token_count_probe']['seconds']
summary['counter_caution']='초기 ReadTimeout은 계측 보완 전이므로 호출 메서드·서버 수신 여부를 확정할 수 없습니다. 평가 질의는 성공 응답·기존 캐시 기준 신규 고유 질의 수를 더했습니다. 서비스 응답시간 합계에는 평가 질의 계수 시간이 빠져 있습니다. HTTP 카운터는 관측값입니다.'
logs=[root/'.local'/name for name in ['gemini-build-all.log','gemini-build-resume-001.log','gemini-build-resume-002.log']]
timings=[]
for path in logs:
    stat=path.stat();start=getattr(stat,'st_birthtime',stat.st_ctime);end=stat.st_mtime
    timings.append({'log':str(path.relative_to(root)),'start':start,'end':end,'seconds':end-start})
summary['cli_run_timings_from_log_files']=timings
summary['cli_wall_seconds_including_recovery_gaps']=max(row['end'] for row in timings)-min(row['start'] for row in timings)
summary['active_cli_run_seconds_sum']=sum(row['seconds'] for row in timings)
summary['started_at_kst']=datetime.fromtimestamp(min(row['start'] for row in timings),timezone(timedelta(hours=9))).isoformat()
summary['finished_at_kst']=datetime.fromtimestamp(max(row['end'] for row in timings),timezone(timedelta(hours=9))).isoformat()
engine.atomic_json(out/'run_summary.json',summary)

if (out/'dense_results.json').exists():
    cases=engine.read_evaluation_inputs(engine.evaluation_directory()/'inputs.json')
    results=read(out/'dense_results.json');gold=read(state/'candidate_gold_drafts.json')
    contracts={row['contract_id']:engine.Contract(**row) for row in read(state/engine.active_manifest('B')['collection']/'catalog.json')['contracts']}
    draft_rows=[];matrix=[]
    for case in cases:
        modes={}
        for mode,groups in results[case['id']].items():
            levels=[];candidates=[]
            for rank,group in enumerate(groups,1):
                for cid,ranges in group['contracts'].items():
                    source=gold['records'][cid];proposal=source['questions'][case['question']]
                    assert source['source_text_version']==contracts[cid].source_text_version
                    record={'review_id':engine.digest(f"{case['id']}:{cid}")[:20],'case_id':case['id'],
                        'contract_id':cid,'source_text_version':source['source_text_version'],'source_char_count':source['source_char_count'],
                        'status':'draft','relevance':'direct','evidence':proposal['proposed_evidence']}
                    level=engine.capture_level(case,record,ranges,contract=contracts[cid])
                    candidates.append({'contract_id':cid,'group_rank':rank,'conditional_capture':engine.CAPTURE[level],
                        'conditional_capture_level':level,'missing_official_fields':proposal['missing_fields']})
                    levels.append(level)
                    draft_rows.append({**record,'variant':mode,'source_group':group['group'],
                        'relevance':'pending_human_review','conditional_capture_assuming_direct':engine.CAPTURE[level],
                        'evidence_source':'full candidate source official-label sentence context, fixed before retrieval',
                        'gold_prepared_at_utc':gold['prepared_at_utc'],'official_candidate_labels':proposal['official_labels']})
            best=max(levels,default=0)
            modes[mode]={'conditional_capture':engine.CAPTURE[best],'conditional_capture_level':best,
                         'direct_comparison':'사람 검토 대기','candidates':candidates}
        matrix.append({'case_id':case['id'],'question':case['question'],'variants':modes})
    engine.atomic_json(out/'codex_draft_review.json',{'status':'draft','human_reviewed':False,
        'caution':'직접 비교로 확인될 경우의 공식 라벨 문맥 포함 수준입니다. 확정 검색 성공률이나 사람 판정이 아닙니다.',
        'gold_fixed_before_retrieval':True,'matrix':matrix,'candidate_visits':draft_rows})
    lines=['# 고정 20건 A·B·C 근거 확보 초안','','직접 비교 가능 여부와 충분한 정답 범위는 모두 사람 검토 대기입니다. 표는 실검색 전 전체 후보 원문에서 고정한 공식 라벨·문장 문맥 좌표를 기준으로 한 포함 수준입니다. 확정 성공률이 아닙니다.','','번호 | 고정 사례 | A | B | C | 직접 비교 판정','---: | --- | --- | --- | --- | ---']
    for number,row in enumerate(matrix,1):
        lines.append(f"{number} | {row['case_id']} | "+' | '.join(row['variants'][mode]['conditional_capture']+' (초안)' for mode in 'ABC')+' | 사람 검토 대기')
    (out/'DRAFT_MATRIX.md').write_text('\n'.join(lines)+'\n','utf-8')
print(json.dumps({'variants':{mode:{key:row[key] for key in ['chunks','gemini_input_tokens_sum_including_reused_chunks','gemini_input_tokens_max']} for mode,row in summary['variants'].items()},
    'cached_token_counts':summary['cached_unique_token_counts'],'cached_vectors':summary['cached_successful_vectors'],
    'wall_minutes':summary['cli_wall_seconds_including_recovery_gaps']/60,'observed_429':summary['observed_429_count']},ensure_ascii=False,indent=2))
