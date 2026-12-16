"""Gemini 임베딩·벡터 검사·캐시입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .config import CHUNK_TOKENIZER, read_env, resolve_project_path, work_path
from array import array
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from functools import lru_cache
from threading import Lock
import hashlib
import httpx
import json
import math
import os
import sqlite3
import time
MODEL = 'gemini-embedding-001'
DIMENSION = 768
API_LIMIT = 2048
CONTENT_LIMIT = API_LIMIT - 64
CHUNK_MODEL = 'BAAI/bge-small-en-v1.5'
CHUNK_REVISION = '5c38ec7c405ec4b44b94cc5a9bb96e735b38267a'

def model_identity():
    return {'provider': 'Google Gemini Developer API', 'name': MODEL, 'revision': '001', 'dimension': DIMENSION, 'normalize': 'L2', 'storage_precision': 'float32', 'document_task': 'RETRIEVAL_DOCUMENT', 'query_task': 'RETRIEVAL_QUERY', 'input_limit': API_LIMIT, 'count_tokens_content_limit': CONTENT_LIMIT, 'api_version': 'v1beta', 'client_schema': 1, 'token_count_method': f'models/{MODEL}:countTokens', 'chunk_tokenizer_name': CHUNK_MODEL, 'chunk_tokenizer_revision': CHUNK_REVISION, 'chunk_token_basis': 'BGE WordPiece body tokens; NOT Gemini tokens', 'chunking_schema': 3, 'query_instruction_prefix': ''}

def normalized_vector(values):
    if not isinstance(values, list) or len(values) != DIMENSION:
        raise ValueError('Gemini 반환 벡터 차원이 768과 다릅니다.')
    if any((type(value) not in (int, float) or not math.isfinite(value) for value in values)):
        raise ValueError('Gemini 반환 벡터에 유한하지 않은 값이 있습니다.')
    norm = math.sqrt(math.fsum((value * value for value in values)))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError('Gemini 반환 벡터의 L2 길이가 잘못되었습니다.')
    vector = list(array('f', (value / norm for value in values)))
    if abs(math.sqrt(math.fsum((value * value for value in vector))) - 1) > 1e-06:
        raise ValueError('Gemini 벡터 L2 정규화 검사가 실패했습니다.')
    return vector

class GeminiAPIError(RuntimeError):
    """비밀 값을 제외한 임베딩 API 실패 정보입니다."""

    def __init__(self, info):
        self.info = info
        super().__init__(f'Gemini API 오류: HTTP {info.get('http_status')} · {info.get('status', 'network_error')}. 안전한 오류 기록을 확인하세요.')

class GeminiCacheMissError(RuntimeError):
    """캐시 전용 실행에서는 누락을 명시하고 외부 요청을 하지 않습니다."""

class GeminiEmbeddingClient:
    """Gemini 문서/질의 임베딩, 토큰 계수, 정규화·차원 검사와 SQLite 재사용을 구현합니다."""

    def __init__(self, *, state, tokenizer=None, transport=None, cache_only=None):
        self.cache_only = os.getenv('TRAPFINDER_GEMINI_CACHE_ONLY') == '1' if cache_only is None else cache_only
        self.state = resolve_project_path(state)
        if not self.cache_only:
            self.state.mkdir(parents=True, exist_ok=True)
        self.tokenizer = tokenizer
        self.input_limit = API_LIMIT
        self.device = 'Google Gemini API'
        self.secret = os.environ.get('GEMINI_API_KEY', '').strip()
        if not self.secret and (not self.cache_only):
            raise ValueError('프로젝트 .env에 GEMINI_API_KEY를 설정해 주세요. 로컬 모델로 대체하지 않습니다.')
        self.http = None if self.cache_only else httpx.Client(base_url='https://generativelanguage.googleapis.com/v1beta/', headers={'x-goog-api-key': self.secret, 'Content-Type': 'application/json'}, timeout=60, limits=httpx.Limits(max_connections=16, max_keepalive_connections=16), transport=transport)
        self.lock = Lock()
        cache = self.state / 'gemini_cache.sqlite3'
        if self.cache_only:
            if not cache.is_file():
                raise GeminiCacheMissError('Gemini 캐시 파일이 없습니다. 외부 호출 없이 중단합니다.')
            self.db = sqlite3.connect(cache.resolve().as_uri() + '?mode=ro', uri=True, check_same_thread=False)
        else:
            self.db = sqlite3.connect(cache, check_same_thread=False)
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=NORMAL')
            self.db.execute('CREATE TABLE IF NOT EXISTS token_counts (key TEXT PRIMARY KEY, tokens INTEGER NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector BLOB NOT NULL, tokens INTEGER NOT NULL)')
            self.db.commit()
        self.stats = {'count_api_calls': 0, 'count_api_seconds': 0.0, 'embedding_api_calls': 0, 'embedding_api_seconds': 0.0, 'cache_hits': 0, 'new_vectors': 0, 'rate_limit_events': 0, 'transient_service_events': 0, 'transient_network_events': 0, 'external_http_attempts': 0}
        self.count_workers = int(os.getenv('TRAPFINDER_GEMINI_COUNT_WORKERS', '8'))
        self.cooldown_until = 0.0
        self.embedding_interval = 0.0
        self.last_embedding_time = 0.0
        self.recovery_needed = (self.state / 'last_api_error.json').exists()
        self.identity = json.dumps(model_identity(), sort_keys=True)

    def _key(self, text, task='countTokens'):
        return hashlib.sha256(f'{self.identity}\x00{task}\x00{text}'.encode()).hexdigest()

    def _safe(self, value):
        text = json.dumps(value, ensure_ascii=False)
        return json.loads(text.replace(self.secret, '[REDACTED]') if self.secret else text)

    def _request_once(self, method, suffix, body=None):
        if self.cache_only:
            raise GeminiCacheMissError('캐시 전용 모드에서 외부 요청을 차단했습니다.')
        with self.lock:
            self.stats['external_http_attempts'] += 1
        start = time.perf_counter()
        try:
            response = self.http.request(method, f'models/{MODEL}{suffix}', json=body)
        except httpx.HTTPError as exc:
            elapsed = time.perf_counter() - start
            kind = 'count' if suffix == ':countTokens' else 'embedding' if 'embed' in suffix.lower() else None
            if kind:
                with self.lock:
                    self.stats[f'{kind}_api_calls'] += 1
                    self.stats[f'{kind}_api_seconds'] += elapsed
            info = {'http_status': None, 'status': type(exc).__name__, 'operation': suffix, 'retry_at_utc': None, 'elapsed_seconds': elapsed, 'server_received_request_unknown': True}
            self._record_error(info)
            raise GeminiAPIError(info) from None
        elapsed = time.perf_counter() - start
        kind = 'count' if suffix == ':countTokens' else 'embedding' if 'embed' in suffix.lower() else None
        if kind:
            with self.lock:
                self.stats[f'{kind}_api_calls'] += 1
                self.stats[f'{kind}_api_seconds'] += elapsed
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            error = self._safe(data.get('error', {}))
            retry = response.headers.get('retry-after')
            details = error.get('details', [])
            for item in details:
                if item.get('@type', '').endswith('RetryInfo'):
                    retry = item.get('retryDelay', retry)
            seconds = None
            if retry:
                try:
                    seconds = float(str(retry).rstrip('s'))
                except ValueError:
                    pass
            info = {'http_status': response.status_code, 'status': error.get('status', 'unknown'), 'operation': suffix, 'message': error.get('message', '응답 오류'), 'details': details, 'retry_after_seconds': seconds, 'retry_at_utc': (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat() if seconds else None}
            self._record_error(info)
            raise GeminiAPIError(info) from None
        return (data, elapsed)

    def request(self, method, suffix, body=None):
        if self.cache_only:
            raise GeminiCacheMissError('캐시 전용 모드에서 외부 요청을 차단했습니다.')
        for attempt in range(6):
            while self.cooldown_until > time.time():
                time.sleep(min(30, self.cooldown_until - time.time()))
            if 'embed' in suffix.lower() and self.embedding_interval:
                time.sleep(max(0, self.embedding_interval - (time.time() - self.last_embedding_time)))
            try:
                result = self._request_once(method, suffix, body)
                if 'embed' in suffix.lower():
                    self.last_embedding_time = time.time()
                if attempt or (self.recovery_needed and 'embed' in suffix.lower()):
                    self._rate_state({'status': 'recovered', 'attempts': attempt, 'count_workers': self.count_workers, 'embedding_interval_seconds': self.embedding_interval})
                    self.recovery_needed = False
                return result
            except GeminiAPIError as exc:
                info = exc.info
                text = json.dumps(info, ensure_ascii=False).casefold()
                hard_quota = any((term in text for term in ('perday', 'per_day', 'per day', 'daily', 'limit: 0', 'limit:0', 'billing_disabled', 'billing_not_active', 'insufficient_balance', 'credit_exhausted', 'insufficient balance', 'insufficient credits', 'billing account is disabled', 'payment_required')))
                status = info.get('http_status')
                transient_network = status is None and info.get('status') in ('ReadTimeout', 'ConnectTimeout', 'PoolTimeout', 'ConnectError', 'ReadError', 'WriteError', 'RemoteProtocolError')
                if status not in (429, 500, 502, 503, 504) and (not transient_network) or hard_quota or attempt == 5:
                    self._rate_state({'status': 'stopped', 'reason': 'daily_or_billing_quota' if hard_quota else 'non_retryable_or_retry_limit', 'attempts': attempt, 'error': info})
                    raise
                delay = max(float(info.get('retry_after_seconds') or min(60, (10 if status == 429 else 2) * 2 ** attempt)), 1)
                with self.lock:
                    event = 'transient_network_events' if transient_network else 'rate_limit_events' if status == 429 else 'transient_service_events'
                    self.stats[event] += 1
                    if status == 429:
                        self.count_workers = max(1, self.count_workers // 2)
                        self.embedding_interval = min(60, max(2, self.embedding_interval * 2))
                    self.cooldown_until = max(self.cooldown_until, time.time() + delay)
                self._rate_state({'status': 'waiting_to_retry', 'http_status': status, 'wait_seconds': delay, 'retry_at_utc': datetime.fromtimestamp(self.cooldown_until, timezone.utc).isoformat(), 'attempt': attempt + 1, 'count_workers': self.count_workers, 'embedding_interval_seconds': self.embedding_interval})
                label = '일시 한도' if status == 429 else '일시 네트워크 오류' if transient_network else '일시 서비스 오류'
                code = info.get('status') if transient_network else f'HTTP {status}'
                print(f'Gemini {label} {code} · {delay:.1f}초 후 재시도 · 계수 동시성 {self.count_workers}', flush=True)

    def _rate_state(self, value):
        value['updated_at_utc'] = datetime.now(timezone.utc).isoformat()
        with self.lock:
            (self.state / 'rate_limit_state.json').write_text(json.dumps(self._safe(value), ensure_ascii=False, indent=2), 'utf-8')

    def _record_error(self, info):
        with self.lock:
            (self.state / 'last_api_error.json').write_text(json.dumps(self._safe(info), ensure_ascii=False, indent=2), 'utf-8')
            with (self.state / 'api_errors.jsonl').open('a', encoding='utf-8') as file:
                file.write(json.dumps(self._safe({'observed_at_utc': datetime.now(timezone.utc).isoformat(), **info}), ensure_ascii=False) + '\n')

    def count_text(self, text):
        key = self._key(text)
        with self.lock:
            row = self.db.execute('SELECT tokens FROM token_counts WHERE key=?', (key,)).fetchone()
        if row:
            return row[0]
        if self.cache_only:
            raise GeminiCacheMissError('Gemini 토큰 계수 캐시가 없습니다. 외부 호출 없이 중단합니다.')
        data, _ = self.request('POST', ':countTokens', {'contents': [{'parts': [{'text': text}]}]})
        count = data.get('totalTokens')
        if type(count) is not int or count < 0:
            raise ValueError('Gemini countTokens 반환값이 잘못되었습니다.')
        with self.lock:
            self.db.execute('INSERT OR REPLACE INTO token_counts VALUES (?,?)', (key, count))
            self.db.commit()
        return count

    def count_many(self, texts):
        unique = list(dict.fromkeys(texts))
        with ThreadPoolExecutor(max_workers=self.count_workers) as pool:
            counts = list(pool.map(self.count_text, unique))
        mapping = dict(zip(unique, counts, strict=True))
        return [mapping[text] for text in texts]

    def raw_embed(self, texts, task):
        if task not in ('RETRIEVAL_DOCUMENT', 'RETRIEVAL_QUERY'):
            raise ValueError('Gemini 검색 task_type이 잘못되었습니다.')
        lengths = self.count_many(texts)
        if any((length > CONTENT_LIMIT for length in lengths)):
            raise ValueError(f'Gemini 실제 입력 계수가 안전 상한 {CONTENT_LIMIT}토큰을 넘습니다. 잘라내지 않고 거부합니다.')
        requests = [{'model': f'models/{MODEL}', 'content': {'parts': [{'text': text}]}, 'taskType': task, 'outputDimensionality': DIMENSION} for text in texts]
        data, seconds = self.request('POST', ':batchEmbedContents', {'requests': requests})
        items = data.get('embeddings', [])
        if len(items) != len(texts):
            raise ValueError('Gemini 반환 벡터 수가 입력 수와 다릅니다.')
        vectors = [normalized_vector(item.get('values')) for item in items]
        audit = {'task_type': task, 'input_hashes_in_order': [self._key(text, task) for text in texts], 'returned_vectors': len(vectors), 'seconds': seconds, 'input_tokens': lengths, 'dimension': DIMENSION, 'normalization': 'L2', 'server_truncation_flag_available': False, 'truncation_guard': 'countTokens <= 1984; 64 tokens reserved from model 2048 limit'}
        with self.lock:
            with (self.state / 'api_calls.jsonl').open('a', encoding='utf-8') as file:
                file.write(json.dumps(audit, ensure_ascii=False) + '\n')
        return (vectors, lengths)

    def encode(self, texts, task_type='RETRIEVAL_DOCUMENT'):
        texts = list(texts)
        if not texts:
            return ([], [])
        output = {}
        pending = {}
        with self.lock:
            for text in texts:
                key = self._key(text, task_type)
                row = self.db.execute('SELECT vector,tokens FROM vectors WHERE key=?', (key,)).fetchone()
                if row:
                    values = array('f')
                    values.frombytes(row[0])
                    vector = list(values)
                    if len(vector) != DIMENSION or any((not math.isfinite(value) for value in vector)) or abs(math.sqrt(math.fsum((value * value for value in vector))) - 1) > 1e-06:
                        raise ValueError('저장된 Gemini 캐시 벡터 검증이 실패했습니다.')
                    output[key] = (vector, row[1])
                    self.stats['cache_hits'] += 1
                else:
                    pending.setdefault(key, text)
        if pending:
            if self.cache_only:
                raise GeminiCacheMissError(f'Gemini 벡터 캐시 {len(pending)}건이 없습니다. 외부 호출 없이 중단합니다.')
            keys = list(pending)
            values, lengths = self.raw_embed([pending[key] for key in keys], task_type)
            with self.lock:
                for key, vector, length in zip(keys, values, lengths, strict=True):
                    self.db.execute('INSERT OR REPLACE INTO vectors VALUES (?,?,?)', (key, array('f', vector).tobytes(), length))
                    output[key] = (vector, length)
                self.db.commit()
                self.stats['new_vectors'] += len(keys)
        pairs = [output[self._key(text, task_type)] for text in texts]
        return ([pair[0] for pair in pairs], [pair[1] for pair in pairs])

    def encode_query(self, texts):
        return self.encode(texts, 'RETRIEVAL_QUERY')
GeminiAPIEncoder = GeminiEmbeddingClient

@lru_cache(maxsize=1)
def bge_tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(CHUNK_TOKENIZER, revision=CHUNK_REVISION, use_fast=True, trust_remote_code=False)

def embedding_metadata():
    return model_identity()

def validate_embedding_manifest(manifest):
    if manifest.get('model') != embedding_metadata():
        raise ValueError('활성 색인의 모델·차원·정규화·청킹 설정이 현재 Gemini와 다릅니다.')

class GeminiDense(GeminiAPIEncoder):
    """고정 토크나이저와 프로젝트 캐시를 연결하는 지연 생성 임베딩 클라이언트입니다."""

    def __init__(self):
        read_env()
        super().__init__(state=work_path(), tokenizer=bge_tokenizer())

@lru_cache(maxsize=1)
def service_encoder():
    return GeminiDense()
