import json,math,os,tempfile
from pathlib import Path
from unittest.mock import patch
import httpx
from src.embedding import GeminiAPIEncoder,GeminiAPIError,normalized_vector
root=Path(__file__).resolve().parent
def verify():
    for invalid in [[1.0] * 767, [float('nan')] * 768, [0.0] * 768, [float('inf')] * 768]:
        try:
            normalized_vector(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('잘못된 벡터 허용')
    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append((request.url.path, body))
        if request.url.path.endswith(':countTokens'):
            text = body['contents'][0]['parts'][0]['text']
            return httpx.Response(200, json={'totalTokens': 1985 if text == 'over-limit' else 12})
        requests = body['requests']
        vectors = []
        for item in requests:
            assert item['outputDimensionality'] == 768
            text = item['content']['parts'][0]['text']
            index = (sum(map(ord, text)) + (1 if item['taskType'] == 'RETRIEVAL_QUERY' else 0)) % 768
            values = [0.0] * 768
            values[index] = 3.0
            vectors.append({'values': values})
        return httpx.Response(200, json={'embeddings': vectors})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(handle))
        vectors, lengths = encoder.encode(['doc-A', 'doc-B', 'doc-A'])
        assert len(vectors) == 3 and vectors[0] == vectors[2] and (vectors[0] != vectors[1]) and (lengths == [12] * 3)
        before = len(calls)
        same, _ = encoder.encode(['doc-A', 'doc-B'])
        assert len(calls) == before and same == vectors[:2]
        query, _ = encoder.encode_query(['doc-A'])
        assert query[0] != vectors[0]
        assert encoder.stats['count_api_calls'] == 2 and encoder.stats['embedding_api_calls'] == 2
        try:
            encoder.encode(['over-limit'])
        except ValueError:
            pass
        else:
            raise AssertionError('상한 초과 입력 허용')
        assert encoder.stats['embedding_api_calls'] == 2
        encoder.db.close()
        encoder.http.close()
    attempts = []

    def throttle(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={'retry-after': '0.01'}, json={'error': {'status': 'RESOURCE_EXHAUSTED', 'message': 'You exceeded your current quota, please check your plan and billing details. Temporary RPM limit.'}})
        return httpx.Response(200, json={'totalTokens': 4})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(throttle))
        assert encoder.count_text('retry') == 4 and len(attempts) == 2
        state = json.loads((Path(tmp) / 'rate_limit_state.json').read_text('utf-8'))
        assert state['status'] == 'recovered'
        encoder.db.close()
        encoder.http.close()
    attempts = []

    def unavailable(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(503, headers={'retry-after': '0.01'}, json={'error': {'status': 'UNAVAILABLE', 'message': 'temporary service'}})
        return httpx.Response(200, json={'totalTokens': 7})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(unavailable))
        assert encoder.count_text('service-retry') == 7 and len(attempts) == 2
        assert encoder.stats['transient_service_events'] == 1 and encoder.stats['rate_limit_events'] == 0
        encoder.db.close()
        encoder.http.close()
    attempts = []

    def timeout_once(request):
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ReadTimeout('forced test timeout', request=request)
        return httpx.Response(200, json={'totalTokens': 9})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(timeout_once))
        assert encoder.count_text('timeout-retry') == 9 and len(attempts) == 2
        assert encoder.stats['transient_network_events'] == 1
        encoder.db.close()
        encoder.http.close()
    attempts = []

    def zero_quota(request):
        attempts.append(1)
        return httpx.Response(429, json={'error': {'status': 'RESOURCE_EXHAUSTED', 'message': 'quota limit: 0'}})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(zero_quota))
        try:
            encoder.count_text('no-quota')
        except GeminiAPIError:
            pass
        else:
            raise AssertionError('0 한도 오류 허용')
        assert len(attempts) == 1
        encoder.db.close()
        encoder.http.close()
    attempts = []

    def forbidden(request):
        attempts.append(1)
        return httpx.Response(403, json={'error': {'status': 'PERMISSION_DENIED', 'message': 'FAKE_UNIT_TEST_KEY forbidden'}})
    with tempfile.TemporaryDirectory(dir=root / '.local') as tmp, patch.dict(os.environ, {'GEMINI_API_KEY': 'FAKE_UNIT_TEST_KEY'}):
        encoder = GeminiAPIEncoder(state=tmp, transport=httpx.MockTransport(forbidden))
        try:
            encoder.count_text('denied')
        except GeminiAPIError as exc:
            assert 'FAKE_UNIT_TEST_KEY' not in str(exc)
        else:
            raise AssertionError('권한 오류 허용')
        assert len(attempts) == 1 and 'FAKE_UNIT_TEST_KEY' not in (Path(tmp) / 'last_api_error.json').read_text('utf-8')
        encoder.db.close()
        encoder.http.close()
    print('벡터 수·순서·차원·유한값·정규화·캐시·task 분리·무잘림·429 복구·403 즉시 중단·키 숨김: 통과')
if __name__=='__main__':verify()
