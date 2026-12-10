"""Bounded HTTP transport for grounded text generation; no embedding requests."""
from dataclasses import dataclass
import json
import os
import time
from urllib.parse import urlsplit

import httpx

MODEL = 'gemini-3.5-flash-lite'
GOOGLE_BASE = 'https://generativelanguage.googleapis.com/v1beta/openai'


@dataclass
class GenerationReply:
    data: dict
    metadata: dict


class GenerationError(ValueError):
    def __init__(self, info):
        self.info = info
        super().__init__(f"생성 응답 확인 실패: {info.get('kind', 'unknown')} (HTTP {info.get('http_status')})")


def request_target(base_url, model):
    url = urlsplit(base_url)
    google = (url.scheme == 'https' and url.hostname == 'generativelanguage.googleapis.com'
              and url.port in (None, 443) and not url.username and not url.password
              and not url.query and not url.fragment and url.path.rstrip('/') == '/v1beta/openai')
    if url.username or url.password or url.query or url.fragment:
        raise ValueError('생성 URL에는 인증 정보·쿼리·fragment를 넣을 수 없습니다.')
    if model.startswith('gemini-') and not google:
        raise ValueError('Gemini 생성 모델에는 Google 공식 HTTPS 생성 주소가 필요합니다.')
    if google:
        key = os.getenv('GEMINI_API_KEY', '').strip() or os.getenv('TRAPFINDER_LLM_KEY', '').strip()
        if not key:
            raise ValueError('프로젝트 .env의 Gemini 키 설정을 확인해 주세요.')
    else:
        # Preserve explicitly configured legacy providers; never fall back to the Gemini key.
        key = os.getenv('TRAPFINDER_LLM_KEY', '').strip()
    return base_url.rstrip('/') + '/chat/completions', key, google


def redact(value):
    text = json.dumps(value, ensure_ascii=False)
    for name in ('GEMINI_API_KEY', 'TRAPFINDER_LLM_KEY'):
        secret = os.getenv(name, '')
        if secret:
            text = text.replace(secret, '[REDACTED]')
    return json.loads(text)


def generate(endpoint, system, data, schema, *, transport=None):
    base, model = endpoint
    target, key, google = request_target(base, model)
    body = {
        'model': model,
        'max_tokens': int(os.getenv('TRAPFINDER_LLM_MAX_TOKENS', '4096')),
        'messages': [{'role': 'system', 'content': system},
                     {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)}],
        'response_format': {'type': 'json_schema', 'json_schema': {
            'name': 'trapfinder_comparison', 'strict': True, 'schema': schema}},
    }
    if not 512 <= body['max_tokens'] <= 8192:
        raise ValueError('생성 출력 한도는 512~8192토큰으로 설정해 주세요.')
    if not google:
        body['temperature'] = 0
    if effort := os.getenv('TRAPFINDER_LLM_REASONING_EFFORT'):
        if google and effort == 'none':
            raise ValueError('이 Gemini 모델에는 reasoning_effort=none을 사용하지 않습니다.')
        body['reasoning_effort'] = effort
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = f'Bearer {key}'
    started = time.perf_counter()
    # No redirects and no HTTP retry: callers own and count every attempt.
    try:
        with httpx.Client(timeout=float(os.getenv('TRAPFINDER_LLM_TIMEOUT', '120')),
                          follow_redirects=False, transport=transport) as client:
            response = client.post(target, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise GenerationError({'kind': type(exc).__name__, 'http_status': None,
                               'seconds': time.perf_counter() - started}) from None
    seconds = time.perf_counter() - started
    if response.status_code != 200:
        try:
            error = response.json().get('error', {})
        except (ValueError, AttributeError):
            error = {}
        if not isinstance(error, dict):
            error = {}
        raise GenerationError(redact({'kind': 'http_error', 'http_status': response.status_code,
            'seconds': seconds, 'message': error.get('message', '')[:1500],
            'status': error.get('status'), 'retry_after': response.headers.get('retry-after')}))
    try:
        payload = response.json()
        choice = payload['choices'][0]
        finish = choice.get('finish_reason')
        usage = payload.get('usage', {})
        completion = usage.get('completion_tokens')
        reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
        metadata = {'transport': 'actual_http' if transport is None else 'mock_transport',
            'requested_model': model, 'returned_model': payload.get('model'), 'seconds': seconds,
            'http_status': response.status_code, 'finish_reason': finish, 'usage': usage,
            'input_tokens': usage.get('prompt_tokens'), 'output_tokens_including_reasoning': completion,
            'reasoning_tokens': reasoning,
            'visible_output_tokens': completion - reasoning if isinstance(completion, int) and isinstance(reasoning, int) else None,
            'request_id': response.headers.get('x-request-id')}
        if finish != 'stop':
            raise GenerationError({'kind': 'incomplete_response', **metadata})
        parsed = json.loads(choice['message']['content'])
        if not isinstance(parsed, dict):
            raise ValueError('JSON object expected')
    except GenerationError:
        raise
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise GenerationError({'kind': 'invalid_json_or_response', 'http_status': 200,
                               'seconds': seconds}) from None
    return GenerationReply(redact(parsed), redact(metadata))
