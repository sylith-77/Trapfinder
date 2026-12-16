from datetime import datetime,timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import sys
import importlib.metadata

root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from streamlit_trapfinder import load_engine
from gemini_backend import model_identity
from package_release import release_files,is_private_env
engine=load_engine();engine.read_env();state=engine.work_path();out=engine.evaluation_output_directory()
client=engine.qdrant_client();checks={}
for mode in 'ABC':
    manifest=engine.active_manifest(mode);catalog=json.loads((state/manifest['collection']/'catalog.json').read_text('utf-8'))
    assert client.count(manifest['collection'],exact=True).count==manifest['chunks']==len(catalog['chunks'])
    config=client.get_collection(manifest['collection']).config.params.vectors
    assert config.size==768 and config.distance.value=='Cosine'
    selected=random.Random(20261112).sample(catalog['chunks'],min(8,len(catalog['chunks'])))
    selected+=[catalog['chunks'][0],catalog['chunks'][-1]]
    by_id={row['chunk_id']:row for row in selected};points=client.retrieve(manifest['collection'],list(by_id),with_payload=True,with_vectors=True)
    norms=[]
    for point in points:
        vector=point.vector;assert len(vector)==768 and all(math.isfinite(v) for v in vector)
        norm=math.sqrt(math.fsum(v*v for v in vector));assert abs(norm-1)<1e-5;norms.append(norm)
        row=by_id[str(point.id)];payload=point.payload
        for key,value in {'model':'gemini-embedding-001','revision':'001','dimension':768,'normalization':'L2','task_type':'RETRIEVAL_DOCUMENT',
                          'source_text_version':row['source_text_version'],'index_version':manifest['index_version'],'embedding_input_tokens':row['gemini_input_tokens']}.items():
            assert payload[key]==value
    assert (state/manifest['collection']/'qdrant_snapshot.json').exists()
    checks[mode]={'stored_points':len(catalog['chunks']),'sampled_vectors':len(points),'minimum_l2_norm':min(norms),'maximum_l2_norm':max(norms),'dimension':768,'distance':'Cosine','payload_versions_match':True,'snapshot_record_exists':True}
assert client.count('trapfinder_a_f9029c238c7108b4912e9250',exact=True).count==17652
cases=engine.read_evaluation_inputs(engine.evaluation_directory()/'inputs.json')
hits=json.loads((out/'dense_hits.json').read_text('utf-8'));groups=json.loads((out/'dense_results.json').read_text('utf-8'))
assert set(hits)=={case['id'] for case in cases}
for case in cases:
    for mode in 'ABC':assert len(hits[case['id']][mode]['hits'])==20 and len(groups[case['id']][mode])==3
identity=json.dumps(model_identity(),sort_keys=True)
query_keys={hashlib.sha256(f'{identity}\0RETRIEVAL_QUERY\0{case["query"]}'.encode()).hexdigest() for case in cases}
audit=[json.loads(line) for line in (state/'api_calls.jsonl').read_text('utf-8').splitlines()]
seen={key for row in audit if row['task_type']=='RETRIEVAL_QUERY' for key in row['input_hashes_in_order']}
assert query_keys.issubset(seen) and len(query_keys)==12
reviews=json.loads((out/'blind_review.json').read_text('utf-8'));assert all(row['status']=='pending' for row in reviews)
assert (root/'evaluation/inputs.json').read_bytes()==(root/'.local/checkpoint-source/trapfinder/evaluation/inputs.json').read_bytes()
assert (root/'evaluation/clause_rubric.json').read_bytes()==(root/'.local/checkpoint-source/trapfinder/evaluation/clause_rubric.json').read_bytes()
secret=os.environ['GEMINI_API_KEY']
files=list(out.rglob('*'))+[root/name for name in ['trapfinder.ipynb','verify.py','gemini_backend.py','gemini_workflow.py','README.md','CURRENT_STATUS.md','.env.example']]
files+=list((root/'.local').glob('gemini-*.log'))
for path in files:
    if path.is_file() and path.suffix in {'.json','.jsonl','.txt','.md','.py','.log','.ipynb','.example'}:
        assert secret.encode() not in path.read_bytes(),'비밀값 검출 파일: '+str(path)
assert all(not is_private_env(path.name) for path in release_files(root))
for filename in ['gemini_backend.py','gemini_workflow.py','verify.py','streamlit_trapfinder.py','package_release.py']:
    compile((root/filename).read_text('utf-8'),filename,'exec')
nb=json.loads((root/'trapfinder.ipynb').read_text('utf-8'))
for cell in nb['cells']:
    if cell['cell_type']=='code':compile(''.join(cell['source']),cell['id'],'exec')
shutil.copy2(root/'evaluation/clause_score.json',out/'clause_score_current.json')
for filename in ['gemini-backend-tests.log','gemini-score-regressions.log','gemini-fixture-smoke.log','gemini-clauses.log','gemini-evaluate.log','gemini-score.log']:
    source=root/'.local'/filename
    if source.exists():shutil.copy2(source,out/'validation'/filename)
shutil.copy2(state/'api_calls.jsonl',out/'successful_api_audit.jsonl')
if (state/'api_errors.jsonl').exists():shutil.copy2(state/'api_errors.jsonl',out/'automatic_api_errors.jsonl')
report={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'status':'passed','embedding_api_calls_by_this_validation':0,
    'qdrant':checks,'bge_preserved_points':17652,'fixed_cases':20,'searches':60,'top_chunks_each':20,'top_groups_each':3,
    'all_fixed_queries_embedded_with_retrieval_query':True,'unique_fixed_queries':12,'human_pending_candidates':len(reviews),'human_reviewed_candidates':0,
    'fixed_inputs_and_rubric_unchanged':True,'source_compilation':True,'private_key_not_in_report_code_or_logs':True,'private_env_excluded_from_release':True,
    'zip_created':False,'python':sys.version,'platform':platform.platform(),
    'libraries':{name:importlib.metadata.version(name) for name in ['httpx','qdrant-client','transformers','tokenizers','python-dotenv']},
    'files':{name:hashlib.file_digest((root/name).open('rb'),'sha256').hexdigest() for name in ['trapfinder.ipynb','verify.py','gemini_backend.py','gemini_workflow.py','requirements.txt','package_release.py']}}
engine.atomic_json(out/'final_validation.json',report)
print(json.dumps({'status':'passed','stored_points':{mode:row['stored_points'] for mode,row in checks.items()},'qdrant_vectors_sampled':sum(row['sampled_vectors'] for row in checks.values()),'fixed_queries_verified':len(query_keys),'human_pending_candidates':len(reviews),'bge_points':17652,'new_embedding_api_calls':0,'zip_created':False},ensure_ascii=False,indent=2))
