"""OCR 페이지·계약·검색 조건의 공통 자료형입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from dataclasses import dataclass
from dataclasses import field

@dataclass
class OCRPage:
    """OCR 원문·교정문과 단어 좌표를 담는 페이지입니다."""
    number: int
    original: str
    text: str
    words: list = field(default_factory=list)

@dataclass
class Contract:
    """CUAD 원문 버전·그룹과 라벨을 보존하는 계약 자료형입니다."""
    contract_id: str
    title: str
    contract_type: str
    source_ref: str
    source_text_version: str
    text: str
    labels: list
    pdf_ref: str | None
    txt_ref: str
    contract_group_id: str = ''
    signature: list = field(default_factory=list)
    anchors: list = field(default_factory=list)

@dataclass(frozen=True)
class SearchScope:
    """계약 유형과 제외 그룹의 공통 검색 조건입니다."""
    contract_type: str | None = None
    excluded: frozenset = frozenset()

    def contains(self, chunk):
        return chunk['contract_group_id'] not in self.excluded and (self.contract_type is None or chunk['contract_type'] == self.contract_type)

    def qdrant(self):
        from qdrant_client import models
        must = []
        must_not = []
        if self.contract_type:
            must.append(models.FieldCondition(key='contract_type', match=models.MatchValue(value=self.contract_type)))
        if self.excluded:
            must_not.append(models.FieldCondition(key='contract_group_id', match=models.MatchAny(any=sorted(self.excluded))))
        return models.Filter(must=must, must_not=must_not) if must or must_not else None
