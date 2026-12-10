# Trapfinder

**영문 계약서 사진에서 자동 갱신·준거법 근거를 추출하고, 다른 공개 계약 조항을 검색해 한국어로 비교 설명하는 LLM 프로젝트입니다.**

원문 근거와 미확인 항목을 함께 보여주는 것을 목표로 했습니다. 개인 프로젝트로 OCR·교정, 규칙 기반 추출, 청킹·검색 비교, 근거를 연결한 생성, 오류 분석과 Streamlit MVP를 구현했습니다.

## 구현 흐름

**사진 입력 → Tesseract 영어 OCR·사용자 교정 → 조항·조건 추출 → Qdrant 유사 사례 검색 → 한국어 비교 설명**

![기존 보고서의 처리 흐름](reports/final/figures/01_service_flow.png)

| 기술 | 실제 사용 위치 |
|---|---|
| Tesseract/Pillow | 사진 처리와 영어 OCR |
| 정규식·문맥 판정 규칙 | 갱신 여부·거절 통지 기한·준거법 추출 |
| gemini-embedding-001 | 문서/질의별 검색 task, 768차원 L2 벡터 |
| Qdrant | C384 dense 검색, 원문 좌표와 계약 그룹 연결 |
| gemini-3.5-flash-lite | 사용자 근거와 비교 사례의 한국어 차이 설명 |
| Streamlit·공통 노트북 runtime | 교정·명시적 생성·근거·경고 표시 |

초기 M3·부분 구축 BGE는 개발 이력이며 최종 검색 방식과 구분합니다. 생성 모델명은 기존 실제 실행 기록 기준입니다.

## 단계별 결과와 한계

| 검증 | 기존 결과 | 의미와 범위 |
|---|---|---|
| 고정 추출 회귀 | 12/20 → 20/20 | 준거법 10건·갱신 10건, 개발에도 사용한 표본 |
| 질문별 비교 후보 확보 | A19/20 · B19/20 · C20/20 | 같은 20건의 사용자 승인 AI 의미 검토 |
| 관련 프로그램 테스트 | 35개 통과 | 추출·검증·UI·생성 실패 처리 등의 테스트 함수 |
| 실제 설명 생성 | 준거법 1회·갱신 2회 | 저장 근거로 두 질문의 최종 기준 확인 |

20/20은 새 계약의 독립 테스트 정확도가 아닙니다. 독립 사람 검토 145건은 대기 상태입니다. 마지막 생성 검증은 기존 저장 근거를 사용했으며 사진부터 검색·생성까지 새로 실행한 통합 성능 측정은 하지 않았습니다.

### 청킹 비교와 C384 선택

A128/B256/C384는 BGE WordPiece 본문 토큰 상한이며 겹침 목표는 32입니다. Gemini 입력 토큰 수와 다릅니다. 같은 20건을 상위 20청크·3계약 그룹 조건으로 비교했습니다. C는 질문별 후보 확보가 20/20이고 청크가 16,249개로 적어 MVP 기본값으로 선택했습니다. 후보 방문별 보조 지표는 B 43/60, C 42/60이므로 모든 지표의 우위를 주장하지 않습니다.

### 대표 오류와 보완

`does not renew automatically` 부정문, 계약이 아닌 소프트웨어에 적용되는 법, 갱신 신청과 거절 통지, 무관한 중도해지 기한을 구분했습니다. 양쪽 원문·참조 ID·사실·경고를 검증하고 비공개 기한이나 주별 부속조항 충돌은 미확인으로 남깁니다. 생성 문장이 짧아져도 필요한 경고는 별도로 표시합니다.

[최종 보고서](reports/revision_20261203/Trapfinder_Report_Revised.md) · [PDF](reports/revision_20261203/Trapfinder_Report_Revised.pdf) · [오류 수정 기록](evaluation/review_apply_20261112/RESULTS_REVIEW_KO.md) · [실제 생성 검토](evaluation/mvp_finish_20261117/RESULTS_REVIEW_KO.md)

## 공개 자료와 실행 조건

**코드·보고서·그림·고정 입력·저장 검증 결과를 제공합니다. 기존 검색 색인·벡터 캐시는 포함하지 않습니다.**

공개 파일만으로 보고서와 실제 생성 응답, 추출·검색 비교 기록, 테스트 로그를 열람할 수 있습니다. 전체 검색 실행에는 CUAD 원문, 기존 C384 Qdrant 색인, 대응하는 active manifest/catalog, 토크나이저와 필요한 질의 캐시를 별도로 확보해야 합니다. 색인 다운로드나 자동 복원 기능은 제공하지 않습니다.

Python 3.12에서 의존성 설치 후 필요한 자료를 연결한 환경의 실행 명령입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# .env.example을 개인 .env로 복사하고 원문·색인 경로와 키를 설정합니다.
.\.venv\Scripts\python.exe -m streamlit run streamlit_trapfinder.py
```

소스만 받은 환경의 전체 검색 실행을 보장하는 명령이 아닙니다. 사진 OCR에는 별도 Tesseract 영어 데이터, 새 임베딩·설명 생성에는 해당 API 사용 조건과 키가 필요합니다. 생성은 동의와 버튼으로 시작합니다. 공개 데모 주소는 제공하지 않습니다.

[준비 순서·자료별 필수 조건](RUN_AND_DATA_GUIDE_KO.md) · 이번 확인 범위（원기록의 미포함 자료: `docs/VERIFICATION.md`） · [서비스 코드](streamlit_trapfinder.py) · [공통 runtime](trapfinder.ipynb)

데이터는 [The Atticus Project CUAD v1](https://www.atticusprojectai.org/cuad/)이며 공식 데이터 안내의 CC BY 4.0 조건을 따릅니다. [출처·포함 범위](DATA_SOURCES.md)에 원문 근거와 가공 범위를 기록했습니다. 프로젝트 코드 전체에 새 라이선스를 부여하지 않습니다.
