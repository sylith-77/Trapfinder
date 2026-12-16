"""화면과 역할별 모듈을 일반 import로 연결합니다. 핵심 처리는 각 클래스에 있습니다."""

from .config import (
    DEFAULT_VARIANT, DIMENSION, OVERLAP, PROJECT_ROOT, QUESTIONS, VARIANTS,
    read_env, work_path,
)
from .models import Contract, OCRPage, SearchScope
from .text_utils import digest, normalize, overlaps
from .ocr import OCRProcessor, ocr_page
from .clauses import ClauseExtractor, evidence_presentation, extract_evidence
from .embedding import GeminiEmbeddingClient
from .indexing import CUADIndexer, active_manifest
from .retrieval import (
    ClauseRetriever, SearchIndex, case_evidence, evidence_display_title,
    search_cases,
)
from .generation import (
    ComparisonGenerator, explain, explanation_cache_key, generation_input,
    llm_endpoint, pending_explanation, user_fields, validate_natural_explanation,
)
import subprocess
