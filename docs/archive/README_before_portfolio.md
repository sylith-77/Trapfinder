# Trapfinder

2026-12-03 개정한 [제출 보고서 PDF](../../reports/revision_20261203/Trapfinder_Report_Revised.pdf)는 처음 결과→검증 질문→개선 작업→재평가→판단의 흐름으로 정리한 15쪽 보고서입니다. [개정 원고와 근거](../../reports/revision_20261203/Trapfinder_Report_Revised.md)에 기존 그래프 4개·실제 결과 화면 2개·미확인 자료를 연결했습니다. 아래 `reports/final`의 11월 17일 보고서와 기존 ZIP은 과거본으로 보존했습니다.

영문 계약서 사진에서 자동 갱신·거절 통지·준거법을 확인하고, CUAD 비교 사례의 원문 근거와 **실제 모델이 작성한 짧은 한국어 설명**을 함께 보여주는 MVP입니다.

2026-11-17 현재 공개 CUAD 두 사례의 실제 생성 검증을 완료했고, 사용자가 완성한 [최종 보고서 PDF](../../reports/final/Trapfinder_Final_Report.pdf), [편집용 DOCX](../../reports/final/Trapfinder_Final_Report.docx), [Markdown](../../reports/final/Trapfinder_Final_Report.md)과 그림4개를 반영했습니다. [최종 생성 검증 기록](../../evaluation/mvp_finish_20261117/RESULTS_REVIEW_KO.md), [기준별 판정](../../evaluation/mvp_finish_20261117/acceptance_review.json), [사용량·추산 비용](../../evaluation/mvp_finish_20261117/usage_and_cost.json)을 보존합니다. 이번 패키징은 새 API 호출·재평가·재임베딩 없이 수행합니다.

**통합 ZIP에 실제 벡터 DB·CUAD 전체 원문·질의 캐시·가상환경·API 키는 포함하지 않습니다.** 새 PC 준비와 기존 데이터 연결은 [실행·데이터 준비 안내](../../RUN_AND_DATA_GUIDE_KO.md)를 먼저 확인합니다. 소스만 풀어 기존 검색을 바로 할 수 없습니다.

## 실제 적용 구성

| 구분 | 현재 구현 |
| --- | --- |
| 임베딩 | Gemini `gemini-embedding-001` / 001, 768차원 L2. 문서 RETRIEVAL_DOCUMENT, 질문 RETRIEVAL_QUERY |
| 청킹 | 기본 C384. A128/B256/C384 및 겹침 목표32는 **BGE WordPiece 기준이며 Gemini 토큰 수가 아닙니다** |
| 검색 | 기존 Docker Qdrant의 dense 상위20청크, 비교 사례 최대3그룹. 기존 동일 계약 그룹 제외 유지 |
| 답변 생성 | `gemini-3.5-flash-lite`, Google OpenAI 호환 REST. 실제 자연어와 구조화 근거 참조 |
| 보호 처리 | 원문 값·근거 소속·수치·통지 목적 검사, 필수 미확인/범위 경고 별도 유지, 문서 안의 지시는 데이터로 처리 |
| 후속 범위 | 질문 개선·Hybrid/RRF·MiniLM 비교는 이번 완료 기능이 아닙니다 |

자유 문장의 모든 의미를 문자열 검사만으로 보장하지 않습니다. 두 사례 검증은 MVP 시연 범위이며 모든 계약에 대한 일반 정확도나 법률 판단 검증이 아닙니다.

## 사용자 PC에서 실행

현재 프로젝트: `C:/Users/human-09/Documents/ChatGPT/LLM`. 기존 `.venv`를 사용합니다.

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_trapfinder.py --server.address 127.0.0.1 --server.port 8501
```

`http://127.0.0.1:8501`에서 PNG 두 장을 같은 계약으로 선택하고 영문 OCR 실행 → 교정 확인 → 자동 갱신·준거법 비교 순서로 진행합니다. 자연어 설명은 **별도의 전송 동의와 한국어 비교 설명 생성 버튼**으로 실행합니다. OCR·검색 결과는 동의 없이도 확인할 수 있습니다.

같은 근거·모델·프롬프트·생성 옵션의 성공 결과는 세션에서 재사용합니다. 위젯 조작·Streamlit rerun만으로 생성 API를 호출하지 않습니다. 파일 교체 시 기존 OCR·비교·동의·생성 캐시를 초기화합니다. 생성 실패 시 설명 영역만 실패 상태가 되고 기존 추출·검색 결과는 계속 보입니다. 미확인·범위 경고는 모델이 문장에서 생략해도 기존 근거 판정 메시지로 별도 표시합니다.

### API 호출 없는 최종 리뷰 화면

```powershell
.\.venv\Scripts\python.exe -m streamlit run review_generated_answers.py --server.address 127.0.0.1 --server.port 8502
```

`http://127.0.0.1:8502`는 이번 실제 API 응답과 양쪽 근거를 읽기 전용으로 보여줍니다. OCR·검색·외부 모델 API를 호출하지 않습니다. 실제 API 응답 문장을 편집하거나 템플릿으로 대체하지 않습니다.

### 현재 Docker/Qdrant 상태

11월17일 점검에서는 Docker Desktop 상태 조회 실패, Linux 엔진 파이프 없음, `127.0.0.1:6333` 연결 실패를 확인했습니다. 복구나 설정 변경은 하지 않았습니다. 생성 검증은 허용된 저장 근거를 재사용했으므로 완료했지만, 새 사진의 실제 검색 흐름을 다시 실행하려면 먼저 기존 Docker/Qdrant를 정상 실행해야 합니다. 이전 11월16일 정상 점검과 현재 상태를 혼동하지 않습니다.

기존 PC에서는 Docker Desktop을 실행하고 `docker compose ps --all`로 기존 qdrant 서비스를 확인합니다. 기존 컨테이너가 멈춰 있다면 `docker compose start qdrant`로 시작할 수 있습니다. 데이터가 없거나 컬렉션이 다르면 임의로 삭제·재생성·재임베딩하지 않습니다. 이번 작업에서 Docker/WSL 재시작, 새 볼륨, 데이터 이관, 스냅샷 생성은 하지 않았습니다.

## 비밀 값 없는 설정 안내

실제 키 위치는 프로젝트 루트 `.env`의 `GEMINI_API_KEY`입니다. 기존 키를 유지하며 값을 화면·로그·보고서에 출력하지 않습니다. `.env.example`에는 빈 키와 비밀 값 없는 실행 설정만 있습니다. 이미 `.env`가 있으면 예시 파일로 덮어쓰지 않습니다.

```dotenv
TRAPFINDER_VARIANT=C
TRAPFINDER_SEARCH=dense
TRAPFINDER_LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai/
TRAPFINDER_LLM_MODEL=gemini-3.5-flash-lite
TRAPFINDER_LLM_MAX_TOKENS=4096
TRAPFINDER_LLM_TIMEOUT=120
TRAPFINDER_LLM_USER_EVIDENCE=1
```

동의 기능 활성화와 사용자의 화면 동의는 별개입니다. 준거법·갱신의 검증된 값과 필요한 인용문만 보냅니다. 생성용 키 대체는 정확한 Google HTTPS 호스트/경로를 검증한 경우에만 허용하며 리디렉션은 따르지 않습니다. 기존 키를 TRAPFINDER_LLM_KEY에 중복 저장하지 않습니다. 추가 패키지·로컬 생성 모델 설치 없이 기존 httpx·JSON을 사용합니다.

## 소스 및 제출용 Python 구성

| 파일 | 역할 |
| --- | --- |
| `streamlit_trapfinder.py` | 실제 서비스 진입점, 동의·명시적 생성·결과 표시·세션 캐시 |
| `trapfinder.ipynb` | 앱/CLI가 공통으로 읽는 runtime. 반드시 소스와 함께 있어야 함 |
| `generation_backend.py` | Google 키 연결, 리디렉션/자동 재시도 없는 생성 HTTP, 사용량·종료 사유 |
| `generation_demo.py` | 공개 두 사례의 제한된 실제 검증 및 저장 응답 재검증. 반복 호출용 아님 |
| `review_generated_answers.py` | 실제 응답의 읽기 전용 최종 리뷰 화면 |
| `gemini_backend.py`, `gemini_workflow.py` | 기존 임베딩·캐시·색인 흐름. 이번에 재임베딩하지 않음 |
| `verify.py` | 고정 입력·표시값 검증 등 기존 CLI |
| `test_generation.py`, `test_ui_review.py`, `test_review_regressions.py` | 외부 호출 없는 관련 회귀 검증 |
| `package_release.py` | 승인된 최종 보고서 포함 ZIP 작성기. 기본 실행은 목록만 확인하며 압축 전후 필수 파일·비밀 값·CRC·SHA-256 검사 |

현재는 `.py` 하나만 제출하면 독립 실행되는 구조가 아닙니다. 공통 runtime인 노트북과 보조 `.py`를 함께 포함해야 하며, 패키징만을 위한 대규모 구조 변경은 하지 않았습니다.

## 기존 데이터가 필요한 범위

같은 PC의 검색 실행에는 기존 Docker 볼륨 `llm_cuad_index`, Gemini A/B/C 컬렉션, `.local/trapfinder-gemini/active_*.json` 및 해당 collection의 `catalog.json`, CUAD 원본, 기존 토크나이저 캐시가 필요합니다. 질의 벡터 재사용에는 `gemini_cache.sqlite3`가 필요합니다. 경로는 `.env`의 `CUAD_ROOT`, `TRAPFINDER_GEMINI_STATE`, `QDRANT_URL`로 연결합니다.

소스만 새 PC에 복사하면 이 데이터가 따라가지 않습니다. 해당 데이터·기존 스냅샷/캐시를 별도로 준비해야 하며, 없다고 자동으로 이번 전체 색인을 다시 만들지 않습니다. 새 PC의 가상환경 설치에는 `requirements.txt`, 사진 OCR에는 기존 Tesseract 영어 데이터가 필요합니다. 이번 작업은 새 PC 설치나 데이터 이관을 수행한 것이 아닙니다.

M3 저장 경로·BGE 부분17,652개·Gemini 색인/캐시·고정20건·원문 좌표·원본145건 사람 검토 대기 기록을 보존했습니다. C 선택은 사용자 승인 AI 검토의 A19/B19/C20을 근거로 한 고정20건 MVP 선택입니다.

## 검증과 호출 상한

```powershell
.\.venv\Scripts\python.exe -m unittest test_generation test_ui_review test_review_regressions -v
```

이 테스트는 HTTP 모의 응답과 저장 근거만 사용합니다. 고정20건 표시값은 별도 `clause_score.json`에서20/20입니다. 실제 생성은 준거법1회·갱신2회, 총3회 실행했습니다. 전체4회·질문별2회 상한을 지켰고 HTTP 자동 재시도는 없습니다. 성공한 사례는 다시 호출하지 않습니다. 최초 갱신의 문장 생략을 보완해 1회 재시도했으며, 검증기 보완 후 저장 응답을 다시 검사할 때에는 추가 API 호출이 없었습니다.

기존 generation_demo의 성공 기록은 다시 실행해도 재사용합니다. `--retry`는 승인·상한·실패 원인 확인 후에만 사용합니다. 실제 요청을 반복하는 명령을 기본 실행 안내에 넣지 않습니다. 임베딩·countTokens·모델 목록 조회·전체 A/B/C 재평가는 이번에 실행하지 않았습니다.

## 최종 보고서와 통합 배포

`.env` 및 비공개 환경 파일, `.venv`, `.local`, 모델·벡터 캐시, 기존 ZIP, 불필요한 로그는 배포 허용 목록에서 제외합니다. 필요한 공개 검증 결과와 안내만 포함합니다. 로컬 원본 데이터는 삭제하지 않습니다.

사용자가 최종 보고서 완료와 통합 ZIP 생성을 승인했습니다. 최종 보고서·그림·보고서 집계와 최신 소스·공통 노트북·보조 Python·설정 예시·Compose·실행/데이터 준비 안내·필요 검증 근거를 통합합니다. ZIP 안의 `PACKAGE_CONTENTS.txt`와 `PACKAGE_MANIFEST.json`에서 실제 포함 목록·파일별 해시를 확인할 수 있습니다. 전달 ZIP 자체나 오래된 ZIP을 중첩하지 않습니다.

`report_inputs/sources/`와 `evaluation/`의 과거 문서는 당시 상태를 보존한 검증 근거입니다. 최종 보고서 전달 당시 파일은 `reports/final/`에 보존하며 기존 평가 입력·정답을 그 안의 파일로 덮어쓰지 않았습니다. 예전 문서의 ZIP 승인 대기 문구와 환경 상태는 해당 시점 기록이며 현재 배포 상태·실행 안내는 이 README와 `RUN_AND_DATA_GUIDE_KO.md`를 따릅니다.
