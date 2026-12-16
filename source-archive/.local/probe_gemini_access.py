"""키는 HTTP 헤더에만 사용하고 응답은 비밀값을 제거한 뒤 저장합니다."""
import json
import os
import pathlib
import time
import urllib.error
import urllib.request
from dotenv import load_dotenv

root = pathlib.Path(__file__).resolve().parent.parent
load_dotenv(root/'.env', override=False)
secret = os.environ.get('GEMINI_API_KEY', '').strip()
assert secret, 'GEMINI_API_KEY 설정이 필요합니다.'
out = root/'evaluation/gemini_run'
out.mkdir(exist_ok=True)
report = {'model': 'gemini-embedding-001', 'billing_status': 'API 키만으로 확인하지 못함',
          'project_active_rate_limits': 'AI Studio에서 사용자 확인 필요', 'embedding_calls': 0}
def call(suffix, body=None):
    request = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001'+suffix,
        data=None if body is None else json.dumps(body).encode(),
        headers={'x-goog-api-key': secret, 'Content-Type': 'application/json'})
    start=time.perf_counter()
    try:
        with urllib.request.urlopen(request,timeout=45) as response:
            data=json.load(response);status=response.status
    except urllib.error.HTTPError as exc:
        status=exc.code;data=json.loads(exc.read().decode())
    except Exception as exc:
        # traceback·request·원시 예외 문자열은 기록하지 않습니다.
        return {'http_status': None, 'error_type': type(exc).__name__, 'network_access_failed':True}
    # Google 오류 응답에 키가 포함돼도 저장·출력하지 않습니다.
    safe=json.loads(json.dumps(data,ensure_ascii=False).replace(secret,'[REDACTED]'))
    return {'http_status':status,'seconds':time.perf_counter()-start,'response':safe}
report['model_metadata']=call('')
report['token_count_probe']=call(':countTokens',{'contents':[{'parts':[{'text':'This Agreement is governed by the laws of Delaware.'}]}]})
(out/'access_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
