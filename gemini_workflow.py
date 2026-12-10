"""기존 청킹 조건을 보존하는 Gemini 전환·소량 검증 단계."""
from collections import Counter
import json
from pathlib import Path
import random
import time
from types import SimpleNamespace
import uuid

from gemini_backend import CHUNK_MODEL,CHUNK_REVISION


def reference_chunks(engine,eligible,excluded,folder):
    """원본 캐시가 없는 PC에서는 고정 토크나이저로 같은 기준을 재생성합니다. BGE 모델 추론은 하지 않습니다."""
    tokenizer=engine.bge_tokenizer();folder=Path(folder);stats={}
    for mode in engine.VARIANTS:
        path=folder/'preflight'/f'chunks_{mode}.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
        counts=Counter();overlaps=Counter();lengths=Counter()
        with path.open('w',encoding='utf-8') as output:
            for row in engine.build_chunks(eligible,tokenizer,mode,'reference-chunking-only'):
                counts.update(chunks=1,tokens=row['token_count'],overlap=row['overlap_actual'])
                overlaps[row['overlap_actual']]+=1;lengths[row['token_count']]+=1
                output.write(json.dumps(row,ensure_ascii=False)+'\n')
        stats[mode]={**counts,'max_body_tokens':max(lengths),'max_input_tokens':max(lengths)+tokenizer.num_special_tokens_to_add(pair=False),
            'overlap_histogram':dict(overlaps),'body_token_histogram':dict(lengths),'truncated':0,
            'coverage_missing_nonwhitespace':None,'cache_sha256':engine.digest(path.read_text('utf-8'))}
    report={'model':{'name':CHUNK_MODEL,'revision':CHUNK_REVISION},'variants':stats,
        'excluded_groups':sorted(excluded),'sources':{row.contract_id:row.source_text_version for row in eligible},
        'reference_recomputed':True,'local_embedding_inference':False}
    engine.atomic_json(folder/'preflight.json',report)
    return report


def status(engine):
    """API 임베딩을 호출하지 않고 Qdrant·진행 파일·성공 캐시만 조회합니다."""
    import sqlite3
    from datetime import datetime,timezone
    state=engine.work_path();flight=json.loads((state/'preflight.json').read_text('utf-8'))
    client=engine.qdrant_client();collections={row.name for row in client.get_collections().collections}
    report={'state':'running','observed_active_project_quota':'unknown','embedding_api_calls_by_status_command':0,'variants':{}}
    for mode,info in flight['variants'].items():
        collection=f"trapfinder_gemini_768_{mode.lower()}_{info['index_version']}"
        path=state/f'progress_{mode}.json'
        progress=json.loads(path.read_text('utf-8')) if path.exists() else {}
        report['variants'][mode]={'collection':collection,'stored_points':client.count(collection,exact=True).count if collection in collections else 0,
                                 'total_chunks':info['chunks'],'latest_progress':progress}
    report['preserved_bge_points']=client.count('trapfinder_a_f9029c238c7108b4912e9250',exact=True).count
    with sqlite3.connect(state/'gemini_cache.sqlite3') as db:
        report['cached_token_counts_including_probes']=db.execute('SELECT count(*) FROM token_counts').fetchone()[0]
        report['cached_vectors_including_probes']=db.execute('SELECT count(*) FROM vectors').fetchone()[0]
    rate=state/'rate_limit_state.json';error=state/'last_api_error.json'
    report['rate_limit_state']=json.loads(rate.read_text('utf-8')) if rate.exists() else {'status':'no_observed_rate_error','http_error_code':None,'retry_wait_seconds':0}
    rate_state=report['rate_limit_state']
    retry_at=rate_state.get('retry_at_utc')
    rate_state['retry_wait_remaining_seconds']=max(0,(datetime.fromisoformat(retry_at)-datetime.now(timezone.utc)).total_seconds()) if retry_at and rate_state.get('status')=='waiting_to_retry' else 0
    report['state']='retry_wait' if rate_state.get('status')=='waiting_to_retry' else 'stopped_after_error' if rate_state.get('status')=='stopped' else 'processing'
    if all(row['stored_points']==row['total_chunks'] for row in report['variants'].values()):report['state']='vectors_complete'
    report['last_api_error']=json.loads(error.read_text('utf-8')) if error.exists() else None
    engine.atomic_json(engine.evaluation_output_directory()/'status.json',report)
    print(json.dumps({'variants':{mode:{key:row[key] for key in ['stored_points','total_chunks']} for mode,row in report['variants'].items()},
        'cached_token_counts':report['cached_token_counts_including_probes'],'cached_vectors':report['cached_vectors_including_probes'],
        'rate_limit_state':report['rate_limit_state'],'last_api_error':report['last_api_error'],
        'preserved_bge_points':report['preserved_bge_points']},ensure_ascii=False),flush=True)
    return report


def prepare(engine,contracts,inputs):
    cases=engine.read_evaluation_inputs(inputs)
    excluded={row['contract_group_id'] for row in cases}
    eligible=sorted((row for row in contracts if row.contract_group_id not in excluded),key=lambda row:row.contract_id)
    originals={row.contract_id:row for row in eligible}
    old=Path('.local/trapfinder-bge-small')
    if (old/'preflight.json').exists() and all((old/'preflight'/f'chunks_{mode}.jsonl').exists() for mode in engine.VARIANTS):
        previous=json.loads((old/'preflight.json').read_text('utf-8'))
    else:
        old=engine.work_path()/'reference_chunking'
        previous=reference_chunks(engine,eligible,excluded,old)
    if previous['model']['name']!=CHUNK_MODEL or previous['model']['revision']!=CHUNK_REVISION:
        raise ValueError('재사용할 청크의 토크나이저 버전이 다릅니다.')
    if set(previous['excluded_groups'])!=excluded or previous['sources']!={row.contract_id:row.source_text_version for row in eligible}:
        raise ValueError('기존 청크의 계약·원문 버전·제외 그룹이 현재 고정 입력과 다릅니다.')
    by_id={row.contract_id:row for row in contracts}
    for case in cases:
        source=by_id[case['contract_id']]
        if source.source_text_version!=case['source_text_version']:raise ValueError('고정 원문 버전 불일치')
        for spans in case['required'].values():
            for span in spans:
                if source.text[span['start']:span['end']]!=span['quote']:raise ValueError('고정 정답 좌표 불일치')
    results={}
    for mode in engine.VARIANTS:
        raw=(old/'preflight'/f'chunks_{mode}.jsonl').read_text('utf-8')
        if engine.digest(raw)!=previous['variants'][mode]['cache_sha256']:raise ValueError('기존 청크 해시 불일치')
        index_version=engine.index_identity(eligible,mode,excluded,engine.embedding_metadata())
        cache=engine.work_path()/'preflight'/f'chunks_{mode}.jsonl';cache.parent.mkdir(parents=True,exist_ok=True)
        ranges={};n=0
        with cache.open('w',encoding='utf-8') as file:
            for line in raw.splitlines():
                row=json.loads(line);source=originals[row['contract_id']]
                if row['source_text_version']!=source.source_text_version or row['token_count']>engine.VARIANTS[mode]:raise ValueError('청크 버전·본문 상한 불일치')
                if engine.normalize(source.text[row['char_start']:row['char_end']])[0]!=row['body']:raise ValueError('청크 원문 복원 실패')
                ranges.setdefault(source.contract_id,[]).append((row['char_start'],row['char_end']))
                row['original_bge_chunk_id']=None if previous.get('reference_recomputed') else row['chunk_id']
                row['chunk_id']=str(uuid.uuid5(uuid.NAMESPACE_URL,f"{index_version}:{source.contract_id}:{row['char_start']}:{row['char_end']}"))
                row['index_version']=index_version
                row['chunk_token_basis']='BGE WordPiece body tokens; NOT Gemini tokens'
                row['gemini_input_tokens']=None
                file.write(json.dumps(row,ensure_ascii=False)+'\n');n+=1
        for key,source in originals.items():
            previous_end=0
            for left,right in [*engine.union_ranges(ranges[key]),(len(source.text),len(source.text))]:
                if source.text[previous_end:left].strip():raise ValueError('청킹 원문 누락')
                previous_end=right
        results[mode]={**previous['variants'][mode],'index_version':index_version,'chunks':n,
                       'cache_sha256':engine.digest(cache.read_text('utf-8')),
                       'max_input_tokens_basis':'previous BGE input tokens; Gemini counted before API embedding'}
        results[mode]['bge_body_tokens_total']=results[mode].pop('tokens')
        results[mode]['max_bge_input_tokens']=results[mode].pop('max_input_tokens')
        results[mode]['bge_truncated_chunks']=results[mode].pop('truncated')
        results[mode]['gemini_input_token_max']=None
        results[mode]['chunk_token_basis']='BGE WordPiece body tokens; NOT Gemini tokens'
        results[mode]['coverage_missing_nonwhitespace']=0
        print(f'{mode} · 기존 경계 재사용 {n}개 · 본문 토큰 기준 BGE WordPiece · Gemini 토큰 별도 계수',flush=True)
    report={'contracts':len(eligible),'sources':previous['sources'],'excluded_groups':sorted(excluded),
            'model':engine.embedding_metadata(),'variants':results,
            'fixed_inputs_sha256':engine.digest(inputs.read_text('utf-8')),
            'gemini_count_status':'unique text countTokens before each first embedding; persistent reuse',
            'source_preflight':str(old/'preflight.json')}
    engine.atomic_json(engine.work_path()/'preflight.json',report)
    engine.atomic_json(engine.evaluation_output_directory()/'preflight.json',report)
    return report


def benchmark(engine,args,contracts,inputs):
    from qdrant_client import models
    flight=json.loads((engine.work_path()/'preflight.json').read_text('utf-8'))
    encoder=engine.GeminiDense();client=engine.qdrant_client()
    excluded=set(flight['excluded_groups']);by_id={row.contract_id:row for row in contracts if row.contract_group_id not in excluded}
    report={'model':engine.embedding_metadata(),'seed':args.seed,'sample_count':args.sample_count,
            'requested_project_tier':'paid; user explicitly authorized','actual_active_quota':'not exposed by API key',
            'variants':{}}
    before_bge=client.count('trapfinder_a_f9029c238c7108b4912e9250',exact=True).count
    assert before_bge==17652
    # 세 방식 모두 별도 768차원 cosine 컬렉션입니다.
    for mode,info in flight['variants'].items():
        engine.prepare_collection(client,f"trapfinder_gemini_768_{mode.lower()}_{info['index_version']}")
    for mode,info in flight['variants'].items():
        raw=(engine.work_path()/'preflight'/f'chunks_{mode}.jsonl').read_text('utf-8')
        assert engine.digest(raw)==info['cache_sha256']
        rows=[json.loads(line) for line in raw.splitlines()]
        ordered=sorted(rows,key=lambda row:(-row['token_count'],row['chunk_id']))
        longest=ordered[:min(8,args.sample_count)]
        sample=longest+random.Random(args.seed).sample(ordered[len(longest):],args.sample_count-len(longest))
        before=dict(encoder.stats);start=time.perf_counter()
        vectors,lengths=encoder.encode([row['body'] for row in sample]);wall=time.perf_counter()-start
        after=dict(encoder.stats)
        collection=f"trapfinder_gemini_768_{mode.lower()}_{info['index_version']}"
        points=[models.PointStruct(id=row['chunk_id'],vector=vector,payload={
            'contract_id':row['contract_id'],'contract_group_id':row['contract_group_id'],'contract_type':row['contract_type'],
            'model':engine.EMBED_MODEL,'revision':engine.EMBED_REVISION,'dimension':768,'normalization':'L2',
            'task_type':'RETRIEVAL_DOCUMENT','index_version':info['index_version'],
            'source_text_version':row['source_text_version'],'embedding_input_tokens':length})
            for row,vector,length in zip(sample,vectors,lengths,strict=True)]
        start=time.perf_counter();client.upsert(collection,points=points,wait=True);store=time.perf_counter()-start
        previous_calls=encoder.stats['embedding_api_calls']
        repeated,_=encoder.encode([row['body'] for row in sample])
        assert encoder.stats['embedding_api_calls']==previous_calls and repeated==vectors
        index=SimpleNamespace(contracts=by_id,chunks={row['chunk_id']:row for row in sample})
        searches={}
        cases=engine.read_evaluation_inputs(inputs)
        for question in ['law','renewal']:
            case=next(case for case in cases if case['question']==question)
            start=time.perf_counter();query,_=encoder.encode_query([case['query']]);query_wall=time.perf_counter()-start
            start=time.perf_counter();response=client.query_points(collection,query=query[0],limit=20,
                search_params=models.SearchParams(exact=True),with_payload=True);search_seconds=time.perf_counter()-start
            ranked=[(str(point.id),float(point.score)) for point in response.points]
            checks=[];shown=engine.select_cases(index,ranked,question,hybrid=False,checks=checks)
            searches[question]={'query':case['query'],'task_type':'RETRIEVAL_QUERY','query_embedding_wall_seconds':query_wall,
                'search_seconds':search_seconds,'top_chunk_ids':[key for key,_ in ranked],
                'top_3_groups':[group for group,_ in engine.ranked_groups(index,ranked)[:3]],
                'display_checks':checks,'displayed_contract_ids':[row['contract'].contract_id for row in shown]}
        report['variants'][mode]={'collection':collection,'sample':[{
            **{key:row[key] for key in ['chunk_id','original_bge_chunk_id','contract_id','source_text_version','token_count','char_start','char_end']},
            'chunk_token_basis':'BGE WordPiece','gemini_input_tokens':length}
            for row,length in zip(sample,lengths,strict=True)],'embedding_and_count_wall_seconds':wall,
            'count_api_calls':after['count_api_calls']-before['count_api_calls'],
            'count_api_service_seconds':after['count_api_seconds']-before['count_api_seconds'],
            'embedding_api_calls':after['embedding_api_calls']-before['embedding_api_calls'],
            'embedding_api_seconds':after['embedding_api_seconds']-before['embedding_api_seconds'],
            'upsert_seconds':store,'cache_recall_api_calls':0,'searches':searches,
            'chunks_per_second_including_count':len(sample)/wall,
            'linear_wall_estimate_seconds_excluding_project_quota':wall/len(sample)*len(rows)}
        engine.atomic_json(args.results_dir/'benchmark.json',report)
        print(f"{mode} · 실제 CUAD {len(sample)}개 · 계수+임베딩 {wall:.3f}초 · API 임베딩 {report['variants'][mode]['embedding_api_seconds']:.3f}초 · 저장 {store:.3f}초",flush=True)
    report['encoder_stats']=encoder.stats
    report['bge_before_points']=before_bge;report['bge_after_points']=client.count('trapfinder_a_f9029c238c7108b4912e9250',exact=True).count
    assert report['bge_after_points']==17652
    engine.atomic_json(args.results_dir/'benchmark.json',report)
    return report
