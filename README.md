<p align="center">
  <a href="docs/images/readme-banner.png"><img src="docs/images/readme-banner.png" width="100%" alt="Trapfinder · 계약서 사진에서 자동 갱신과 준거법을 추출하고 공개 계약 조항과 비교"></a>
</p>

<p align="center">영문 계약서에서 <b>자동 갱신과 준거법</b>을 확인하고 다른 계약의 조건과 비교합니다.<br>한국어 설명에서 양쪽 영문 근거로 돌아가, 확인한 조건과 아직 모르는 조건을 구분합니다.</p>

<p align="center">
  <a href="docs/screens/evidence.png"><img src="https://img.shields.io/badge/%EC%8B%A4%EC%A0%9C%20%EC%83%9D%EC%84%B1%20%EA%B2%B0%EA%B3%BC-0969DA?style=for-the-badge" height="31" alt="실제 생성 결과"></a>
  <a href="reports/revision_20261203/Trapfinder_Report_Revised.pdf"><img src="https://img.shields.io/badge/%EB%B3%B4%EA%B3%A0%EC%84%9C%20PDF-0A7768?style=for-the-badge" height="31" alt="보고서 PDF"></a>
  <a href="src/app.py"><img src="https://img.shields.io/badge/%EC%86%8C%EC%8A%A4%20%EC%BD%94%EB%93%9C-475569?style=for-the-badge" height="31" alt="소스 코드"></a>
  <a href="trapfinder.ipynb"><img src="https://img.shields.io/badge/Notebook-475569?style=for-the-badge" height="31" alt="Notebook"></a>
  <a href="evaluation/gemini_run/RESULTS_REVIEW.md"><img src="https://img.shields.io/badge/%EC%8B%A4%ED%97%98%20%EA%B8%B0%EB%A1%9D-475569?style=for-the-badge" height="31" alt="실험 기록"></a>
</p>

<h2 align="center">핵심 성과</h2>

<p align="center">
  <a href="docs/images/readme-results.png"><img src="docs/images/readme-results.png" width="100%" alt="공개 계약 490건에서 청크 길이 3종 비교. 고정 개발 표본 추출 12/20에서 20/20으로 개선. 기존 회귀 테스트 35개 통과"></a>
</p>

<details>
<summary><b>추출·검색·생성은 어떤 범위에서 확인했을까요?</b></summary>

준거법 10건과 갱신 10건에서 평가 대상 값을 모두 맞힌 사례가 **12/20 → 20/20**으로 늘었습니다. 특히 거절 통지 기한이 **3/10 → 10/10**으로 개선됐습니다. 규칙을 보완할 때 사용한 표본을 다시 검사한 결과입니다. 새 계약서나 사진 품질에 따른 정확도는 측정하지 않았습니다.

공개 계약 데이터 **CUAD v1의 510건**에서 평가 대상 20개 그룹을 제외하고 490건을 검색 후보로 사용했습니다. 짧게 자르면 조건의 앞뒤가 떨어지고, 길게 자르면 다른 조항까지 섞일 수 있어 같은 원문과 질문으로 세 가지 길이를 비교했습니다.

기존 실제 생성은 **준거법 1회, 갱신 2회**입니다. 저장한 근거를 사용해 두 질문의 응답을 확인했습니다. 사진부터 검색·생성까지 이어지는 전체 과정의 성공률이나 법률적 효력은 검증하지 않았습니다.

프로그램 테스트 35개는 당시 환경에서 수행한 추출·근거 검증·화면·생성 실패 처리 등의 회귀 검사입니다. 신규 계약 35건의 분석 성적을 뜻하지 않습니다.

[추출 결과](evaluation/review_apply_20261112/clause_score.json) · [회귀 검사 기록](docs/VERIFICATION.md) · [생성 결과 검토](evaluation/mvp_finish_20261117/acceptance_review.json)

</details>

<h2 align="center">문제 정의와 주요 기능</h2>

<p align="center">
  <a href="docs/images/readme-features.png"><img src="docs/images/readme-features.png" width="100%" alt="계약 사진의 영어 OCR과 직접 교정, 자동 갱신·준거법 비교, 원문 인용과 미확인 경고 확인"></a>
</p>

<details>
<summary><b>갱신을 신청하는 통지와 거절하는 통지는 어떻게 구분했을까요?</b></summary>

초기 추출기는 갱신을 **신청**하기 위한 30일 통지를 갱신 **거절** 기한으로 분류했습니다. 중도해지 통지와 갱신 통지도 혼동했습니다. 숫자 주변에서 누가 어떤 의사를 밝혀야 하는지 먼저 판정한 뒤 기한을 연결하도록 규칙을 바꿨습니다.

| 잘못 읽은 문맥 | 바꾼 판정 기준 |
|---|---|
| 갱신을 원한다는 통지가 있어야 연장되는 계약 | 신청 의사와 비갱신 의사를 구분하고 조건부 갱신으로 표시 |
| 자동 갱신 표현 앞에 부정어가 있는 문장 | 부정 범위를 확인해 자동 갱신으로 분류되는 오류 방지 |
| 소프트웨어나 보증계약에만 적용되는 법률 | 적용 대상이 검토 중인 계약인지 문장 주어와 절 제목으로 확인 |

[오류별 수정 기록](evaluation/review_apply_20261112/RESULTS_REVIEW_KO.md) · [고정 표본 채점 결과](evaluation/review_apply_20261112/clause_score.json)

</details>

<h2 align="center">사진에서 원문 근거까지</h2>

공개 웹 데모 대신 실제 화면을 담았습니다. **입력·교정**은 공개 샘플을 연 화면이고, **비교·근거**는 기존 개발 앱이 저장한 실제 응답을 다시 연 화면입니다. 사진 한 장으로 모든 단계를 새로 실행한 결과는 아닙니다.

<table>
  <tr><th width="50%">1. 계약 사진과 페이지 순서 확인</th><th width="50%">2. 영어 OCR 결과 확인과 직접 교정</th></tr>
  <tr>
    <td align="center" valign="top"><a href="docs/screens/upload.png"><img src="docs/screens/upload.png" width="100%" alt="1. 계약 사진과 페이지 순서 확인"></a></td>
    <td align="center" valign="top"><a href="docs/screens/ocr.png"><img src="docs/screens/ocr.png" width="100%" alt="2. 영어 OCR 결과 확인과 직접 교정"></a></td>
  </tr>
</table>

**사진 입력과 교정** · 계약서 사진을 순서대로 올리고 페이지별 회전 각도를 조정합니다. Tesseract가 읽은 영문과 교정본을 따로 보관해 사용자가 날짜나 부정 표현을 확인할 수 있습니다. 비교에는 교정본을 사용합니다.

**조항 추출과 검색** · ‘자동 갱신·준거법 비교’를 누르면 질문별로 계약 문장을 찾습니다. 갱신 방식, 거절 통지 기한, 적용 법률을 추출한 뒤 Qdrant에서 비교할 다른 계약의 조항을 검색합니다.

<table>
  <tr><th width="50%">실제 갱신 비교 응답과 신청 기한 미확인 경고</th><th width="50%">실제 준거법 비교 응답과 양쪽 근거 확인 메뉴</th></tr>
  <tr>
    <td align="center" valign="top"><a href="reports/revision_20261203/figures/05_review_renewal.jpg"><img src="reports/revision_20261203/figures/05_review_renewal.jpg" width="100%" alt="실제 갱신 비교 응답과 신청 기한 미확인 경고"></a></td>
    <td align="center" valign="top"><a href="reports/revision_20261203/figures/06_review_law.jpg"><img src="reports/revision_20261203/figures/06_review_law.jpg" width="100%" alt="실제 준거법 비교 응답과 양쪽 근거 확인 메뉴"></a></td>
  </tr>
</table>

왼쪽 사례의 계약은 **1년씩 자동 갱신**되며, 갱신을 원하지 않으면 최초 계약 기간이나 갱신 기간이 끝나기 30일 전에 상대방에게 서면으로 알려야 합니다. 반면 검색된 비교 계약은 갱신 의사를 통지해야 연장됩니다. 검색 문맥에서 신청 기한을 찾지 못했기 때문에 <strong>‘미확인’</strong>으로 표시했습니다.

<table>
  <tr><th width="50%">3. 자동 갱신 조건과 원문별 근거 번호</th><th width="50%">4. 준거법과 CUAD 비교 사례의 영문 원문</th></tr>
  <tr>
    <td align="center" valign="top"><a href="docs/screens/evidence.png"><img src="docs/screens/evidence.png" width="100%" alt="3. 자동 갱신 조건과 원문별 근거 번호"></a></td>
    <td align="center" valign="top"><a href="docs/screens/law.png"><img src="docs/screens/law.png" width="100%" alt="4. 준거법과 CUAD 비교 사례의 영문 원문"></a></td>
  </tr>
</table>

**한국어 설명과 원문 대조** · 사용자가 외부 전송에 동의하고 생성 버튼을 누르면 검증한 값과 근거 문장을 모델에 전달합니다. ‘설명의 양쪽 근거 확인’을 열면 어떤 문장이 어떤 계약에서 왔는지 확인할 수 있습니다. 오른쪽 사례에서는 사용자 계약의 텍사스주법과 비교 계약의 뉴욕주법을 구분했습니다.

[갱신 응답 원본](evaluation/mvp_finish_20261117/actual_renewal.json) · [준거법 응답 원본](evaluation/mvp_finish_20261117/actual_law.json) · [저장 응답을 표시하는 코드](review_generated_answers.py)

<h2 align="center">기술 스택과 시스템 구조</h2>

<p align="center">
  <a href="docs/images/readme-stack.png"><img src="docs/images/readme-stack.png" width="100%" alt="최종 제출본 src/app.py와 pipeline.py에서 OCR·추출·CUAD 색인과 Qdrant 검색·동의 후 Gemini 생성과 근거 검증 연결"></a>
</p>

<details>
<summary><b>최종 제출용 Python 모듈 12개와 직접 구현한 역할</b></summary>

대표 실행 경로는 [src/app.py](src/app.py)입니다. 화면은 [pipeline.py](src/pipeline.py)에서 연결한 모듈을 일반 Python import로 불러옵니다. 앱 시작에 Notebook은 필요하지 않습니다.

| 단계 | 구현 내용 |
|---|---|
| 사진과 조건 추출 | [OCRProcessor](src/ocr.py)가 사진을 보정하고 Tesseract의 영문과 단어 좌표를 보관합니다. [ClauseExtractor](src/clauses.py)가 부정 표현, 적용 대상, 통지 목적을 판정합니다. |
| 검색 자료 준비 | [CUADIndexer](src/indexing.py)가 원문·문자 위치·계약 그룹을 연결합니다. [GeminiEmbeddingClient](src/embedding.py)가 임베딩 요청, 차원과 정규화 검사, SQLite 캐시를 담당합니다. |
| 비교 근거 검색 | [ClauseRetriever](src/retrieval.py)가 같은 계약 그룹을 제외하고 Qdrant에서 유사 조항을 찾아 근거 문장을 정리합니다. |
| 한국어 설명 | [ComparisonGenerator](src/generation.py)가 확인한 사실과 인용문을 묶어 모델에 보내고 응답의 참조와 경고를 검사합니다. 앱은 같은 조건의 성공 응답을 세션에서 재사용하고, 생성이 실패해도 앞선 추출·검색 결과를 유지합니다. |
| 공통 코드 | [환경과 경로](src/config.py) · [자료형](src/models.py) · [문장과 문자 범위](src/text_utils.py) · [패키지](src/__init__.py) |

Gemini의 외부 모델은 문서·질의 벡터와 한국어 비교 문장을 생성합니다. 계약 조건 판정, 검색 범위, 근거 ID와 경고 처리 규칙은 직접 구현했습니다.

</details>

<details>
<summary><b>기존 개발용 Notebook과 실험 코드</b></summary>

<p align="center">
  <a href="reports/revision_20261203/figures/01_service_flow.png"><img src="reports/revision_20261203/figures/01_service_flow.png" width="800" alt="Trapfinder의 사진 교정, 조항 추출, CUAD 검색, 한국어 설명 및 검증 흐름"></a>
</p>

기존 [개발 앱](streamlit_trapfinder.py)은 [Notebook의 실행 셀](trapfinder.ipynb)을 불러옵니다. 제출본에서는 이 처리 과정을 역할별 모듈로 분리했습니다. 검증 근거를 추적할 수 있도록 [임베딩](gemini_backend.py), [검색 비교](gemini_workflow.py), [생성](generation_backend.py) 코드와 [저장 응답 리뷰](review_generated_answers.py)를 보존했습니다.

</details>

<h2 align="center">실험과 기술 선택</h2>

<p align="center">
  <a href="docs/images/readme-decisions.png"><img src="docs/images/readme-decisions.png" width="100%" alt="고정 표본에서 거절 통지 기한 추출을 개선하고, 질문별 비교 근거 확보를 우선해 C384 선택. 누락 경고를 화면에 분리"></a>
</p>

<details>
<summary><b>청크 길이와 임베딩을 선택한 이유</b></summary>

공개 계약 데이터 **CUAD v1의 510건**에서 평가 대상 20개 그룹을 제외하고 490건을 검색 후보로 사용했습니다. 짧게 자르면 조건의 앞뒤가 떨어지고, 길게 자르면 다른 조항까지 섞일 수 있어 같은 원문과 질문으로 세 가지 길이를 비교했습니다.

로컬 BGE-small은 CPU에서 길이에 따른 처리 비용을 확인한 뒤 전체 색인을 끝내지 않았습니다. 최종 실험은 `gemini-embedding-001`로 문서와 질의의 용도를 구분해 임베딩하고 768차원 벡터를 L2 정규화한 뒤 Qdrant에서 검색했습니다. 청크 길이는 BGE WordPiece 기준이며 겹침 목표는 32토큰입니다.

| 본문 길이 상한 | 색인 청크 | 비교 근거를 확보한 질문 | 조건을 갖춘 상위 후보 |
|---|---:|---:|---:|
| A · 128 | 55,810개 | 19/20 | 35/60 |
| B · 256 | 25,540개 | 19/20 | **43/60** |
| **C · 384** | **16,249개** | **20/20** | 42/60 |

질문마다 상위 20개 청크와 3개 계약 그룹을 확인했습니다. 상위 후보 전체에서는 B가 한 건 앞섰습니다. **각 질문에 비교할 근거를 하나 이상 제공하는 것**을 우선해 20문항 모두에서 후보를 확보하고 청크 수도 가장 적은 C384를 채택했습니다.

비교 근거가 충분한지는 당시 AI가 문맥을 검토해 판정했습니다. 독립적인 사람 검토 145건은 완료하지 않았습니다. 또 검색에는 성공했지만 화면에서 빠진 후보가 있어 표시 규칙을 수정했습니다. C에서 누락된 후보는 9건에서 6건으로 줄었고, 원래 검색 순위는 그대로였습니다.

[검색 실험 기록](evaluation/gemini_run/RESULTS_REVIEW.md) · [후보 판정 집계](evaluation/review_apply_20261112/approved_ai_score.json) · [표시 전후 비교](evaluation/review_apply_20261112/display_delta.json)

</details>

<details>
<summary><b>갱신 설명에서 빠진 조건을 보완한 과정</b></summary>

첫 갱신 설명에는 **어느 기간의 만료인지**, **누구에게 통지할지**가 빠졌습니다. 두 항목을 생성 지침에 명시한 뒤 갱신 질문만 한 번 더 요청했습니다. 두 번째 응답은 기간과 상대방을 담았지만 비교 계약의 신청 기한을 확인할 수 없다는 문장은 빠졌습니다. 앱은 응답에 남은 경고 코드 W1을 읽어 설명 바로 밑에 별도 경고를 표시했습니다.

기존 실제 생성은 **준거법 1회, 갱신 2회**입니다. 저장한 근거를 사용해 두 질문의 응답을 확인했습니다. 사진부터 검색·생성까지 이어지는 전체 과정의 성공률이나 법률적 효력은 검증하지 않았습니다.

[첫 갱신 응답](evaluation/mvp_finish_20261117/actual_renewal_attempt1.json) · [최종 응답 검토](evaluation/mvp_finish_20261117/acceptance_review.json) · [실행 및 회귀 검사 기록](docs/VERIFICATION.md)

</details>

<h2 align="center">추출 규칙과 검색 범위 검증</h2>

<p align="center">
  <a href="reports/revision_20261203/figures/04_extraction_before_after.png"><img src="reports/revision_20261203/figures/04_extraction_before_after.png" width="800" alt="같은 개발 표본에서 추출 규칙 보완 전후 비교. 갱신 거절 통지 기한 3건에서 10건으로 개선"></a>
</p>

거절 통지 기한을 맞힌 사례가 **3건에서 10건**으로 늘었습니다. 갱신 방식은 수정 전후 모두 10건을 맞혔습니다.

<table>
  <tr><th width="50%">같은 490개 계약에서 만든 청크 수</th><th width="50%">질문별 근거 확보와 상위 후보별 비교</th></tr>
  <tr>
    <td align="center" valign="top"><a href="reports/revision_20261203/figures/02_chunk_counts.png"><img src="reports/revision_20261203/figures/02_chunk_counts.png" width="100%" alt="같은 490개 계약에서 만든 청크 수"></a></td>
    <td align="center" valign="top"><a href="reports/revision_20261203/figures/03_abc_evaluation.png"><img src="reports/revision_20261203/figures/03_abc_evaluation.png" width="100%" alt="질문별 근거 확보와 상위 후보별 비교"></a></td>
  </tr>
</table>

<h2 align="center">최종 판단과 한계</h2>

상위 후보 60건 중 완전한 비교가 가능한 후보 수는 B256이 43건으로 C384보다 한 건 많았습니다. 다만 질문마다 한 건 이상의 비교 근거를 확보한 방식은 **C384**뿐이어서 기본값으로 선택했습니다.

독립적인 사람 검토 145건은 완료하지 않았습니다. 모델의 설명은 영문 조항을 대조하는 데 쓰며, 법률적 효력이나 새 계약에서의 정확도는 검증하지 않았습니다.

<h2 align="center">자료와 실행 방법</h2>

[개정 최종 보고서 PDF](reports/revision_20261203/Trapfinder_Report_Revised.pdf) · [보고서 원문](reports/revision_20261203/Trapfinder_Report_Revised.md) · [개발·실험 Notebook](trapfinder.ipynb) · [CUAD 출처와 자료 범위](DATA_SOURCES.md)

<details>
<summary><b>최종 제출본 실행과 별도 자료 준비</b></summary>

저장한 응답과 보고서는 GitHub에서 바로 열 수 있습니다. **전체 검색에는 별도 CUAD 원문과 C384 Qdrant 색인, 대응하는 manifest·catalog, 토크나이저가 필요합니다.** 저장 응답 리뷰 앱도 원문 대조를 위해 C384 catalog를 읽습니다. 저장소에는 벡터 DB와 캐시가 없습니다.

Python 3.12와 영어 데이터가 설치된 Tesseract를 준비합니다. 저장소 루트에서 `.env.example`을 참고해 개인 `.env`에 자료 경로와 필요한 키를 설정합니다. 상대 자료 경로는 저장소 루트 기준입니다. 새 질의 임베딩과 설명 생성은 API 비용이 발생할 수 있습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run src/app.py
```

[기존 실행·데이터 안내](RUN_AND_DATA_GUIDE_KO.md)는 개발본을 기준으로 작성했습니다. 자료 준비 조건은 이 문서에서 확인하고, 제출본을 실행할 때는 위의 `src/app.py` 명령을 사용합니다.

</details>
