"""공통 설정과 프로젝트 기준 경로입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from pathlib import Path
import os
import re
VARIANTS = {'A': 128, 'B': 256, 'C': 384}
DEFAULT_VARIANT = 'C'
OVERLAP = 32
DENSE_LIMIT = 20
RERANK_LIMIT = 30
CASE_LIMIT = 3
EMBED_MODEL = 'gemini-embedding-001'
CHUNK_TOKENIZER = 'BAAI/bge-small-en-v1.5'
CHUNK_REVISION = '5c38ec7c405ec4b44b94cc5a9bb96e735b38267a'
EMBED_REVISION = '001'
DIMENSION = 768
EMBED_INPUT_LIMIT = 2048
SCHEMA = 3
LABELS = {'law': ('Governing Law',), 'renewal': ('Renewal Term', 'Notice Period To Terminate Renewal')}
QUESTIONS = {'renewal': '자동으로 갱신되나요? 갱신을 막으려면 언제, 어떻게 통지하나요?', 'law': '이 계약에는 어느 지역의 법이 적용되나요?'}
QUERIES = {'law': ('agreement governed by and construed in accordance with the laws of the state or country', 'governing law applicable law interpretation without regard to conflicts of law', 'choice of law contract validity performance laws of the jurisdiction'), 'renewal': ('term automatically renews unless written notice of non-renewal is given before expiration', 'successive renewal terms advance notice to prevent automatic extension before end of then-current term', 'automatic renewal opt out deadline notice period exceptions and method of delivery')}
CONTRACT_TYPES = {'license': 'licen[cs]e|licensing', 'services': 'services?|outsourcing', 'distribution': 'distribution|distributor|reseller', 'supply': 'supply|purchase', 'franchise': 'franchise', 'employment': 'employment|consulting', 'lease': 'lease', 'marketing': 'marketing|promotion|endorsement|sponsorship', 'collaboration': 'collaboration|joint venture|partnership'}
TYPE_PATTERN = re.compile('\\b(' + '|'.join((f'(?P<{key}>{terms})' for key, terms in CONTRACT_TYPES.items())) + ')[ -]+(?:and [a-z]+ )?(?:agreement|contract)\\b', re.I)
CHECKS = {'law': {'law': '계약에 적용되는 법과 재판 관할이 각각 어느 조항에 명시되어 있나요?', 'exception': '별도 조항이나 부속 문서가 적용 법의 예외를 정하나요?'}, 'renewal': {'term': '자동 갱신 조건, 갱신 기간, 예외가 어느 조항에 명시되어 있나요?', 'deadline': '거절 통지의 기한은 며칠이며 어떤 날을 기준으로 계산하나요?', 'delivery': '서면 통지를 어디로, 어떤 방법으로 보내야 하나요?'}}
PROJECT_ROOT = Path(__file__).resolve().parents[1]

def resolve_project_path(value):
    """상대 데이터 경로를 제출 프로젝트 루트에 고정합니다."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path

def read_env(project=None):
    """명시적 호출 시에만 .env와 캐시 위치를 연결합니다. 키는 출력하지 않습니다."""
    from dotenv import load_dotenv
    project = Path(project).resolve() if project is not None else PROJECT_ROOT
    load_dotenv(dotenv_path=project / '.env', override=False)
    os.environ.setdefault('LLAMA_INDEX_CACHE_DIR', str(PROJECT_ROOT / '.local/llama-index'))
    os.environ.setdefault('HF_HOME', str(PROJECT_ROOT / '.local/huggingface'))

def work_path():
    return resolve_project_path(os.getenv('TRAPFINDER_GEMINI_STATE', '.local/trapfinder-gemini'))

def model_device():
    """선택적 기존 재순위화 코드의 장치 설정을 읽습니다. 모델은 로드하지 않습니다."""
    return os.getenv('TRAPFINDER_DEVICE', 'cpu')
