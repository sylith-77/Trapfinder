# Trapfinder 통합본 실행 및 기존 데이터 준비

이 통합본은 최신 실행 소스, 최종 보고서, 그래프, 보고서 집계, 공개 검증 근거입니다. **실제 Qdrant 벡터 DB·CUAD 전체 원본·질의 벡터 캐시·토크나이저 캐시·가상환경·API 키는 포함하지 않습니다. 새 PC에서 소스만 풀어 바로 기존 검색을 할 수 없습니다.** 패키징 과정에서 설치·API 호출·임베딩·평가·Docker 복구·데이터 이관을 실행하지 않았습니다.

## 공개 저장소에서 확인 가능한 범위

코드·보고서·저장된 추출/검색/생성 검증 근거를 공개합니다. 기존 검색 색인·벡터 캐시 게시는 보류했습니다. 전체 검색 실행은 아래의 별도 원문·색인·manifest/catalog·토크나이저·키 준비가 필요합니다. 저장 응답 리뷰와 일부 테스트도 catalog가 필요하므로 소스만으로 전체 검증을 통과한다고 안내하지 않습니다.

## 포함 자료와 진입점

- 최신 보고서: `reports/revision_20261203/Trapfinder_Report_Revised.pdf`(15쪽)·Markdown. 11월 17일 11쪽 원본과 DOCX는 `reports/final/`에 보존합니다.
- 보고서 그림: `reports/final/figures/`의4개 PNG. 표13개는 보고서에 포함됩니다.
- 보고서 추적: `reports/final/REPORT_ARTIFACTS.json`, `REPORT_FILE_LIST.json`, `REPORT_QA.json`.
- 집계/사례/생성 원문: `report_inputs/`. 그 안의 `sources/`는 보고서 정리 당시의 증거 사본이며 **실행 소스는 프로젝트 루트 파일**입니다.
- 전달받은 보고서 묶음은 `reports/final/`에 바이트 그대로 보존했습니다. 그 안의 `report_inputs/`는 보고서 작성에 실제 사용한 소량 자료의 원본 사본입니다. 프로젝트의 평가 입력·정답을 덮어쓰지 않았습니다.
- 최신 앱: `streamlit_trapfinder.py`, 공통 runtime: `trapfinder.ipynb`. 보조 `gemini_backend.py`, `gemini_workflow.py`, `generation_backend.py` 등이 함께 필요합니다.
- GitHub에서는 파일 트리를 포함 목록으로 확인합니다. 과거 통합 ZIP의 PACKAGE 목록은 이 저장소에서 새로 만든 파일이 아닙니다.

과거 평가 문서·`report_inputs`의 ZIP 생성 대기/별도 OK 문구는 당시 기록입니다. 이후 사용자가 최종 보고서 완료와 통합 패키징을 승인했습니다. 과거 환경·점수·모델 원문은 소급 수정하지 않았습니다.

## 현재 PC에서 이어 실행

기존 프로젝트의 `.venv`, `.env`, `.local`과 Docker 볼륨은 원래 위치에 보존돼 있습니다. ZIP에는 복사하지 않았습니다. **기존 프로젝트 위에 압축을 풀어 덮어쓰지 말고**, 확인용 통합본은 별도 폴더에 풉니다. 기존 PC의 실제 서비스는 원래 프로젝트에서 아래 진입점으로 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_trapfinder.py --server.address 127.0.0.1 --server.port 8501
```

이 명령은 설명용이며 패키징 중 실행하지 않았습니다. 새 사진 검색에는 기존 Docker/Qdrant가 응답해야 합니다. 마지막 MVP 검증 기록(2026-11-17)에는 엔진 파이프 부재와 연결 실패가 있습니다. 이것을 패키징 시점의 실시간 상태로 간주하지 않습니다. 현재 Docker/앱 상태를 다시 확인하거나 복구하지 않았습니다.

## 새 PC 준비 순서

### 1. Python 및 OCR

기존 가상환경의 Python 버전은3.12.6입니다. 새 PC에서는 같은 계열의 Python으로 프로젝트 전용 가상환경을 만들고 제공된 고정 의존성을 설치합니다. 아래는 새 PC 사용자가 실행할 명령이며 이번 작업에서 설치한 기록이 아닙니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

사진 OCR에는 별도 Tesseract와 영어 `eng.traineddata`가 필요합니다. 실행 파일이 PATH에 없으면 사용자가 `.env`의 `TESSERACT_CMD`를 실제 위치로 설정하고 필요한 경우 `TESSDATA_PREFIX`를 영어 데이터 폴더에 맞춥니다. 대형 로컬 모델 가중치는 기본 Gemini API 경로에 필요하지 않습니다.

### 2. 비밀 값 없는 예시에서 개인 설정 작성

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

기존 `.env`를 예시로 덮어쓰지 않습니다. 사용자가 새 PC의 프로젝트 루트 `.env`에 키를 직접 저장합니다. 프로그램의 `read_env`가 해당 파일을 명시적으로 읽습니다. 키를 코드·보고서·터미널 출력·Git에 붙이지 않습니다. 생성은 기존 Gemini 키를 검증된 공식 Google HTTPS 엔드포인트에 연결하며 Codex 로그인과 무관합니다.

기본 설정은 C384/dense, 임베딩 `gemini-embedding-001` 768차원 L2, 생성 `gemini-3.5-flash-lite`입니다. `CUAD_ROOT`, `TRAPFINDER_GEMINI_STATE`, `QDRANT_URL`은 새 PC에서 준비한 경로에 맞춥니다. 가격/권한/모델 제공 상태는 과거 기록과 별개이며, 이번 패키징에서 새로 조회하지 않았습니다.

### 3. CUAD 원문과 원문 연결

기존에 사용한 CUAD v1 자료를 별도로 준비해 `.env`의 `CUAD_ROOT`로 연결합니다. 기존 PC의 기본 위치는 `.local/cuad-dist/CUAD_v1`입니다. `CUAD_v1.json`, `master_clauses.csv`, 계약 TXT/PDF와 원래의 상대 경로 구조가 필요합니다. 저장된 `catalog.json`의 `source_text_version`과 `pdf_ref`가 이 원문 버전/경로를 가리킵니다. 원문을 수정하거나 평가 정답을 다시 선정하지 않습니다.

`evaluation/inputs.json`·`clause_rubric.json`은 ZIP에 있지만 CUAD 전체 원본을 대체하지 않습니다. `evaluation/gemini_run/sources/`의 소량 공개 텍스트는 평가 근거·회귀 테스트용이며490계약 검색 코퍼스 전체가 아닙니다. 이미지 예시는 `output/pdf/`의 기존 Martin 원문 페이지2장입니다. 원본 계약과 자기 계약 검색의 일치는 다른 계약 비교 성공으로 세지 않습니다.

### 4. 토크나이저

`BAAI/bge-small-en-v1.5` 토크나이저 revision은 `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`입니다. 기존 Hugging Face 캐시에서 **같은 revision의 토크나이저 파일**을 별도로 준비하거나, 새 PC에서 사용자가 별도 다운로드합니다. 모델 가중치는 함께 복사할 필요가 없습니다. 캐시의 링크가 유효한 실제 파일을 가리키는지도 확인합니다. 이번 패키징은 다운로드나 설치를 하지 않았습니다.

청크 상한 A128/B256/C384·겹침 목표32는 WordPiece 본문 토큰 기준입니다. Gemini `countTokens` 입력 수와 혼동하지 않습니다. 기존 색인을 쓰는 데 청크 재생성·재임베딩은 필요하지 않습니다.

### 5. 기존 Qdrant 데이터와 컬렉션 메타데이터

Qdrant 버전은 제공된 Compose의1.15.5와 맞춥니다. 기존 PC에서는 Compose 프로젝트 `llm`, 볼륨 `llm_cuad_index`(Compose 키 `cuad_index`), 주소 `http://127.0.0.1:6333`을 사용했습니다. 다른 폴더 이름으로 Compose를 실행하면 기본 볼륨 이름도 달라질 수 있습니다. 새 빈 볼륨을 기존 검색 데이터로 오인하지 않습니다.

새 PC에는 기존 데이터의 별도 백업 또는 **이미 생성돼 있는 컬렉션 스냅샷**을 Qdrant1.15.5 환경으로 복원해야 합니다. 원본 PC의 볼륨을 삭제·초기화하거나 재색인하는 방법을 준비 절차로 사용하지 않습니다. 기존 스냅샷 이름/체크섬은 `evaluation/gemini_run/run_summary.json`에 기록돼 있지만 스냅샷 파일 자체는 이 ZIP에 없습니다. 별도 복원 도구/절차로 해당 Qdrant 환경에 복원하고 동일 컬렉션 이름·768차원 및 아래 메타데이터가 일치하는지 확인해야 합니다. **이 패키지는 자동 복원 스크립트나 이미 이관된 DB를 제공하는 것이 아닙니다.**

| 변형 | 기존 컬렉션 이름 | 당시 포인트 수 |
| --- | --- | ---: |
| A128 | `trapfinder_gemini_768_a_ba59f09dff05462edbb4dca6` | 55,810 |
| B256 | `trapfinder_gemini_768_b_b657cc519b588721ccdac644` | 25,540 |
| C384 | `trapfinder_gemini_768_c_81b55db24fa6608898fd7b0a` | 16,249 |

Qdrant 벡터만 복원해서는 부족합니다. 같은 색인을 만든 아래 파일도 기존 PC에서 별도 준비하고 `.env`의 `TRAPFINDER_GEMINI_STATE` 아래 원래 구조로 둡니다.

```text
.local/trapfinder-gemini/
  active_A.json
  active_B.json
  active_C.json
  trapfinder_gemini_768_a_ba59f09dff05462edbb4dca6/catalog.json
  trapfinder_gemini_768_b_b657cc519b588721ccdac644/catalog.json
  trapfinder_gemini_768_c_81b55db24fa6608898fd7b0a/catalog.json
  gemini_cache.sqlite3
```

앱 기본 C만 실행하려면 C의 컬렉션과 활성 manifest/catalog가 필수입니다. A/B도 재사용하려면 해당 세트를 함께 준비합니다. `catalog.json`에는 계약 원문·청크·원문 버전이 들어 있으며 활성 manifest와 같아야 합니다. 모델·차원·정규화·청킹 버전이 다른 M3/BGE-small 색인을 Gemini 색인 대신 연결하지 않습니다. 오래된 API 로그는 실행 준비에 필요하지 않습니다.

`gemini_cache.sqlite3`는 계수·벡터 성공 결과의 기존 캐시입니다. **이 ZIP에는 없으며** 기존 고정 질의를 외부 호출 없이 재사용하려면 별도로 준비해야 합니다. 다른 PC로 옮길 때는 일관된 백업 사본을 사용하고 실행 중인 DB 파일을 무작정 덮어쓰지 않습니다. 원본 DB·WAL·Docker 볼륨을 이번 작업에서 건드리거나 새로 백업하지 않았습니다.

### 6. 외부 호출 없는 확인 범위

보고서 PDF/DOCX/Markdown/CSV/JSON·저장 응답을 읽는 데 모델 호출은 필요하지 않습니다. 모델 호출 없는 저장 응답 Streamlit 리뷰도 제공하지만 `generation_demo.load_demo`가 **C384 active manifest/catalog의 Palmer·Stamps 원문**을 읽으므로 소스 ZIP만으로 완전 독립 실행되지는 않습니다. 데이터가 준비된 환경의 진입점은 다음과 같습니다.

```powershell
.\.venv\Scripts\python.exe -m streamlit run review_generated_answers.py --server.address 127.0.0.1 --server.port 8502
```

원래 데이터가 준비된 환경에서 질의 캐시 결손 시 외부 임베딩을 막으려면 아래 캐시 전용 환경변수를 사용할 수 있습니다. 결손을 실패로 보고하며 로컬 BGE로 자동 복귀하지 않습니다.

```powershell
$env:TRAPFINDER_GEMINI_CACHE_ONLY = '1'
$env:HF_HUB_OFFLINE = '1'
```

이 설정이 생성 API 호출까지 차단하는 것은 아닙니다. 별도 생성 버튼/동의를 누르면 정상 서비스에서는 유료 생성 요청이 나갈 수 있습니다. 이번 패키징에서는 앱·리뷰 화면·모델을 실행하지 않았습니다. 기존35개 테스트 통과는 원래 PC/기존 데이터에서 남긴 결과이고, 이 ZIP을 새 PC에 설치해35개를 다시 검증한 기록이 아닙니다. 일부 테스트/검증 도구도 로컬 catalog가 필요합니다.

## 보존 범위와 패키징 검수

실제 키/.env/.venv/.local/대형 모델/벡터 DB/스냅샷/중복 ZIP/불필요 API 로그·임시 파일은 배포 대상에서 제외합니다. 최종 보고서의 작성자와 공개 계약 근거는 보고서 구성 요소로 보존했고 관련 없는 사용자 파일은 포함하지 않았습니다. 필요한14/21/35개 회귀 결과 로그는 계약 평가 건수와 구분해 포함했습니다.

압축 전후 필수 파일·실제 전체 목록·SHA-256·CRC와 비밀 값 포함 여부를 검사합니다. `.env`의 기존 실제 키는 검사 중 메모리 일치 확인에만 사용하며 출력·로그·키 해시를 저장하지 않습니다. DOCX 내부 파일과 PDF의 추출 텍스트/메타데이터도 검사합니다. 비밀 값 없는 `.env.example`만 포함합니다. 기존 원본 데이터·색인·캐시·중단 BGE17,652개·M3 저장소·Docker 볼륨은 삭제/재생성하지 않습니다.
