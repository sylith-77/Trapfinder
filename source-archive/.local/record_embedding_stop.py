"""중단 후 저장된 포인트와 재개 정보를 읽기 전용으로 점검합니다. 모델은 불러오지 않습니다."""
import datetime
import json
import pathlib
import subprocess
import urllib.request

root = pathlib.Path.cwd()
state = root / '.local/trapfinder-bge-small'
out = root / 'evaluation/bge_small_run'
url = 'http://127.0.0.1:6333'

def api(path, body=None):
    request = urllib.request.Request(url+path, data=None if body is None else json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)

flight = json.loads((state/'preflight.json').read_text('utf-8'))
collections = {row['name'] for row in api('/collections')['result']['collections']}
record = {'status': 'stopped_by_user', 'checked_at_kst': datetime.datetime.now(
              datetime.timezone(datetime.timedelta(hours=9))).isoformat(),
          'reason': '사용자 요청으로 전체 BGE-small 임베딩 중단. API 모델은 비교 후 결정하며 새 작업은 시작하지 않음.',
          'model': flight['model'], 'fixed_inputs_sha256': flight['fixed_inputs_sha256'],
          'qdrant_server': api('/'), 'variants': {}, 'new_embedding_started': False,
          'files_collections_volumes_deleted': False,
          'build_session_interrupted': True, 'qdrant_kept_running': True}
for variant, info in flight['variants'].items():
    name = f"trapfinder_{variant.lower()}_{info['index_version']}"
    entry = {'collection': name, 'index_version': info['index_version'],
             'total_chunks': info['chunks'], 'collection_exists': name in collections,
             'completed_persisted': 0, 'active_manifest_exists': (state/f'active_{variant}.json').exists()}
    if name in collections:
        entry['collection_config'] = api(f'/collections/{name}')['result']['config']
        entry['completed_persisted'] = api(f'/collections/{name}/points/count', {'exact': True})['result']['count']
        ids = set(); offset = None
        while True:
            body = {'limit': 1000, 'with_payload': False, 'with_vector': False}
            if offset is not None: body['offset'] = offset
            page = api(f'/collections/{name}/points/scroll', body)['result']
            ids.update(str(point['id']) for point in page['points'])
            offset = page['next_page_offset']
            if offset is None: break
        assert len(ids) == entry['completed_persisted']
        rows = [json.loads(line) for line in (state/'preflight'/f'chunks_{variant}.jsonl').read_text('utf-8').splitlines()]
        saved = [row['chunk_id'] in ids for row in rows]
        first_pending = next((i for i, value in enumerate(saved) if not value), len(rows))
        entry['first_pending_position_1_based'] = first_pending+1 if first_pending < len(rows) else None
        entry['completed_ids_match_contiguous_prefix'] = all(saved[:first_pending]) and not any(saved[first_pending:])
        entry['unexpected_point_ids'] = len(ids-{row['chunk_id'] for row in rows})
        assert entry['completed_ids_match_contiguous_prefix'] and not entry['unexpected_point_ids']
        entry['next_chunk'] = {key: rows[first_pending][key] for key in
                              ['chunk_id','contract_id','source_text_version','char_start','char_end']} if first_pending < len(rows) else None
        sample = [rows[0], rows[first_pending-1]] if first_pending else []
        entry['saved_payload_sample'] = api(f'/collections/{name}/points',
            {'ids': [row['chunk_id'] for row in sample], 'with_payload': True, 'with_vector': False})['result']
        by_id = {row['chunk_id']: row for row in sample}
        for point in entry['saved_payload_sample']:
            payload = point['payload']; source = by_id[str(point['id'])]
            assert payload['model'] == flight['model']['name'] and payload['revision'] == flight['model']['revision']
            assert payload['index_version'] == info['index_version']
            assert payload['source_text_version'] == source['source_text_version']
        entry['saved_payload_versions_verified'] = True
    progress = state/f'progress_{variant}.json'
    if progress.exists(): entry['last_periodic_progress_preserved'] = json.loads(progress.read_text('utf-8'))
    record['variants'][variant] = entry
record['docker_compose_ps'] = subprocess.check_output(
    ['docker','--context','desktop-linux','compose','ps','--format','json'], text=True, encoding='utf-8')
record['resume_command_if_user_later_selects_same_bge_model'] = (
    r'.\.venv\Scripts\python.exe -u verify.py build --variant all --batch-size 12')
record['resume_requirements'] = '같은 모델 SHA·토크나이저·원문·평가 제외 그룹·색인 버전을 유지하고, 사용자 결정 후에만 명령 실행. 완료 포인트를 재사용함.'
for path in [out/'stopped_status.json', state/'stopped_status.json']:
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), 'utf-8')
print(json.dumps({key: {k:v for k,v in entry.items() if k in
      ['collection','total_chunks','completed_persisted','collection_exists','completed_ids_match_contiguous_prefix','first_pending_position_1_based']}
      for key,entry in record['variants'].items()}, ensure_ascii=False, indent=2))
print('Qdrant:', record['qdrant_server']['version'])
print(record['docker_compose_ps'])
