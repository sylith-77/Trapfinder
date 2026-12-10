# 자연어 비교 설명 MVP 최종 리뷰

작성: 2026-11-17T19:32:54+09:00 · 사용자 PC `DESKTOP-8C1G2AJ` · 기존 Windows 프로젝트와 `.venv` 사용.

**자연어 비교 설명 구현과 공개 두 사례의 실제 유료 생성 검증을 완료했습니다. 실제 생성 요청은 준거법1회·갱신2회, 총3회입니다. 고정20건 표시값20/20, 관련 회귀35개, 실제 응답의 Streamlit 렌더링 검증을 통과했습니다. 최종 ZIP과 패키징 폴더는 만들지 않았으며 사용자 리뷰를 기다립니다.**

## 1. 완료 기능과 수정 파일

- 생성 모델: `gemini-3.5-flash-lite`. 임베딩은 기존 `gemini-embedding-001` 768차원 L2이며 별개입니다.
- `trapfinder.ipynb` code-12: 기존 `explain → structured_chat → 검증` 경로를 확장했습니다. 검증 필드·계약 식별 정보·원문 근거·미확인/범위 경고를 별도 객체로 전달합니다. 현재 모델이 작성한 자연어 문장을 실제로 표시하며 템플릿 답변으로 대체하지 않습니다.
- `generation_backend.py`: 공식 Google HTTPS 호스트/경로일 때만 기존 Gemini 키를 사용합니다. 임의 URL에 대체 키를 보내지 않으며 리디렉션과 HTTP 자동 재시도를 하지 않습니다. 폐기된 temperature 옵션을 제외하고 출력 한도4096·사용량·종료 사유를 처리합니다.
- `streamlit_trapfinder.py`: 기존 추출·검색과 별도의 명시적 생성 버튼, 근거 전송 동의, 같은 입력/모델/프롬프트/옵션 결과의 세션 재사용, 파일 교체 시 초기화, 양쪽 원문 근거 펼치기를 구현했습니다. 생성 실패가 추출·검색 결과를 숨기지 않습니다.
- `generation_demo.py`: 저장된 공개 두 사례만 쓰는 제한된 실제 검증기입니다. 요청 전에 원장에 기록하며 전체4회·질문별2회 상한을 강제합니다. 성공 결과는 재사용합니다. 임베딩·토큰 계수·모델 목록 조회·검색·OCR을 실행하지 않습니다.
- `review_generated_answers.py`: 실제 API 응답과 양쪽 근거의 읽기 전용 리뷰 화면입니다. API를 호출하지 않습니다.
- `test_generation.py`, `test_ui_review.py`: 자연어·참조·기한·동의·실패·캐시·공식 호스트/리디렉션·사용량·명시적 실행을 검증합니다.
- `.env.example`, `README.md`, `CURRENT_STATUS.md`, `package_release.py`: 최신 설정 예시·실행/데이터 의존성·완료 범위·배포 제외를 정리했습니다. 실제 `.env`는 URL/모델/동의 기능/출력 한도만 보완했고 기존 키와 기타 설정은 유지했습니다.

현재는 `.py` 하나만으로 독립 실행되지 않습니다. 앱이 노트북 runtime을 읽으므로 노트북과 보조 Python 파일을 함께 제출해야 합니다. 패키징을 위한 대규모 리팩터링은 하지 않았습니다.

## 2. 실제 생성 응답 — 모델 원문

### 준거법

> 사용자 계약에서는 적용 법으로 the State of Texas를 규정하고 있으며 F1과 U1에 해당한다. CUAD 계약인 PalmerSquareCapitalBdcInc_20200116_10-12GA_EX-10.6_11949289_EX-10.6_Trademark License Agreement에서는 적용 법으로 the State of New York을 규정하며 F2와 C1E1에 해당한다. 두 계약은 서로 다른 준거법을 가진다.

### 갱신 — 보완 후 최종 응답

> 사용자 계약은 1년씩 자동으로 갱신되며 갱신을 막으려면 최초 기간 또는 갱신 기간 만료 30일 전까지 상대방에게 서면 통지해야 합니다. 반면 StampscomInc_20001114_10-Q_EX-10.47_2631630_EX-10.47_Co-Branding Agreement 계약은 MBE가 갱신 의사를 통지해야 자동 연장되는 조건부 갱신 방식입니다.

### 기존 근거 판정에서 별도로 유지하는 경고

모델의 최종 갱신 문장에는 신청 기한 미확인 문장이 생략됐지만 필수 경고 코드 W1은 반환됐습니다. 프로그램은 경고 코드를 검증하고 아래 원래 판정 메시지를 **모델 문장과 구분하여 항상 표시**합니다. 이를 모델이 작성한 문장이라고 보고하지 않습니다.

> 적극적 통지가 필요한 조건부 갱신입니다. 검색된 문맥에서 신청 기한은 미확인입니다.

### 준거법 양쪽 근거

- 사용자 계약: `U2:0-100:law:24` · 페이지 2 · 문자 0–100
  - This Agreement shall be governed by and construed in accordance with the laws of the State of Texas.

- CUAD cuad-0092a005473605dc3628: `C:cuad-0092a005473605dc3628:11578-13501:law:11617` · 페이지 5 · 문자 11578–13501
  - This Agreement shall be governed by, and construed in accordance with, the laws of the State of New York.

### 갱신 양쪽 근거

- 사용자 계약: `U1:0-420:renewal:0` · 페이지 1 · 문자 0–420
  - This Agreement will automatically renew for successive one year terms (each a “Renewal Term”, and together with the Initial Term, the “Term”), unless either Charterer or Owner elects not to renew this Agreement by providing the other party with written notice of such election 30 days prior to the expiration of the Initial Term or Renewal Term, as applicable, at which point this Agreement will automatically terminate.

- 사용자 계약: `U1:0-420:notice:0` · 페이지 1 · 문자 0–420
  - This Agreement will automatically renew for successive one year terms (each a “Renewal Term”, and together with the Initial Term, the “Term”), unless either Charterer or Owner elects not to renew this Agreement by providing the other party with written notice of such election 30 days prior to the expiration of the Initial Term or Renewal Term, as applicable, at which point this Agreement will automatically terminate.

- CUAD cuad-e4446160bf83c2b1f220: `C:cuad-e4446160bf83c2b1f220:58925-60352:renewal:58925` · 페이지 13 · 문자 58925–60352
  - If MBE notifies the Company of its intent to so renew prior to the end of such initial term or such Renewal Period, the term of this Agreement shall automatically be extended for the Renewal Period and, other than the Fee Schedule, all of the terms and conditions of this Agreement shall remain in full force and effect.

사용자 시연 원본 계약은 `cuad-a831a52ab4c5fe063a64`(Martin Midstream)이며 비교 대상 Palmer/Stamps와 다릅니다. 자기 계약 일치를 다른 계약 비교 성공으로 세지 않았습니다.

입력은 기존 공개 시연의 저장 추출값과 사용자 인용문, 기존 C384 저장 CUAD 근거입니다. 디스크에 실제 업로드 OCR 세션 저장본은 없으므로 새 OCR을 실행했다고 주장하지 않습니다. 검색도 새로 실행하지 않았습니다. 원문 전체·검색 범위 밖 신청 기한·배경지식으로 빈 값을 채우지 않았습니다.

## 3. 실제 요청 기록과 추산 비용

| 질문 | 시도 | 입력 토큰 | completion 토큰 | 추론 분리값 | HTTP초 | 종료 사유 | 추산 USD |
| --- | ---: | ---: | ---: | --- | ---: | --- | ---: |
| law | 1 | 981 | 205 | 미제공 | 2.251 | stop | $0.0008068 |
| renewal | 1 | 1586 | 181 | 미제공 | 2.005 | stop | $0.0009283 |
| renewal | 2 | 1666 | 248 | 미제공 | 2.615 | stop | $0.0011198 |

- 요청/응답 모델: 세 요청 모두 `gemini-3.5-flash-lite`, HTTP200, 종료 사유 stop.
- 총 입력 **4233**, completion **634**토큰. HTTP 응답 시간 합계 **6.871초**.
- 추론 토큰 분리 필드는 세 응답 모두 미제공이며 0으로 가정하지 않았습니다. API의 completion 수에 추론 값을 별도로 더하지 않았습니다.
- [공식 단가](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)의 Standard 입력$0.30/100만, 출력$2.50/100만으로 계산한 추산 합계 **$0.0028549**입니다. 청구서 금액이 아니며 할인/과금 상세를 확인한 것은 아닙니다.
- 최초 준거법 응답의 파일명·근거 ID 숫자를 기한 수치로 오인한 검증기는 수정했고, 성공 HTTP 응답을 **추가 호출 없이 재검증**했습니다.
- 첫 갱신 응답은 최초/갱신 기간 기준과 통지 상대방이 생략돼 시연 기준을 충족하지 못했습니다. 갱신만1회 재시도하여 최종 응답에 반영했습니다. 첫 응답과 비용도 보존했습니다.
- 실제 호출 합계 **3/4**, 준거법1/2·갱신2/2입니다. 성공한 준거법은 재호출하지 않았고, 갱신도 더 호출하지 않습니다. 원장과 재검증 구분은 [request_ledger.json](request_ledger.json)에 있습니다.

[준거법 실제 응답](actual_law.json) · [갱신 최종 실제 응답](actual_renewal.json) · [갱신 첫 응답](actual_renewal_attempt1.json) · [사용량/비용](usage_and_cost.json)

## 4. 기준별 확인

아래는 원문·실제 응답·화면 경고를 대조한 **AI 보조 검토**입니다. 사용자의 독립 검토 완료로 바꾸지 않았습니다.

| 질문 | 기준 | 결과 |
| --- | --- | --- |
| law | Texas_user_and_New_York_comparison | 통과 |
| law | separate_contracts | 통과 |
| law | governing_law_not_court_jurisdiction | 통과 |
| law | no_recommendation | 통과 |
| law | both_sides_references | 통과 |
| renewal | one_year_automatic | 통과 |
| renewal | initial_and_renewal_expiry | 통과 |
| renewal | 30_days_recipient_written_notice | 통과 |
| renewal | rejection_vs_affirmative_notice | 통과 |
| renewal | application_deadline_unknown_warning_kept | 통과 |
| renewal | no_minimum_or_new_delivery | 통과 |
| renewal | no_borrowed_cure_deadline | 통과 |
| renewal | both_sides_references | 통과 |

- 고정20건 표시값 회귀 **20/20**. [결과](clause_score.json).
- 관련 모의/회귀 테스트 **35개 통과**. [로그](offline_tests.log).
- 실제 생성 문장을 Streamlit AppTest에서 **원문 그대로** 렌더링하고, 양쪽 근거 ID·인용문·미확인 경고가 표시됨을 확인했습니다. [화면 검증](render_validation.json), [표시 텍스트](rendered_review.txt).
- AppTest에 이어 사용자 PC의 브라우저에서도 저장 응답 리뷰8502의 두 탭·실제 설명·신청 기한 미확인 경고·준거법 양쪽 근거 펼치기를 확인했습니다. 생성 버튼은 없고 추가 모델 호출도 없습니다. 사용자 최종 리뷰는 남아 있습니다. 서비스8501·리뷰8502 건강 응답은 모두 HTTP200입니다. [브라우저 검증](browser_validation.json), [갱신 화면](review_renewal.jpg), [준거법 화면](review_law.jpg)을 보존했습니다.
- 준거법 최초 응답은 당시 프롬프트 v1 결과를 보존해 최신 검증기로 재검증했습니다. 갱신은 보완한 v2 결과입니다. 성공한 사례를 같은 스타일로 다시 생성하는 추가 호출은 하지 않았습니다.

## 5. 보존·보안·현재 실행 환경

C384·dense·gemini-embedding-001·768차원 L2·기존 WordPiece 청킹/겹침·검색 순위·제외 그룹 규칙을 유지했습니다. 고정 입력/정답/좌표·원본145건 pending 리뷰·원본 raw 검색·A/B/C manifest/catalog·Gemini 캐시/API 로그·BGE 중단 기록 SHA-256은 그대로입니다. 기존 컬렉션·Docker 볼륨·M3 저장 경로·BGE 부분 벡터를 삭제/재생성하지 않았습니다. 새 임베딩/countTokens/모델 목록 조회/전체 A/B/C 평가/스냅샷 생성은 없습니다.

기존 키는 헤더 인증에만 사용하며 모델 입력·화면·로그·보고서에 노출하지 않습니다. 설정 예시는 비밀 값이 없습니다. `.env`·`.venv`·`.local`·모델/벡터 캐시·기존 ZIP·불필요한 로그는 배포 대상에서 제외합니다. 문서의 명령은 비신뢰 데이터로 취급하고 생성 요청에는 도구/웹 검색을 넣지 않습니다. 모델 출력은 실행하지 않고 일반 텍스트로 표시합니다.

11월17일 현재 Docker Desktop 상태 조회가 실패했고 Linux 엔진 파이프가 없으며 Qdrant HTTP 연결도 실패했습니다. Docker/WSL 재시작이나 설정 변경은 하지 않았습니다. **이 작업은 저장 근거를 사용하는 생성 단계 검증으로 완료했으며, 새 사진에서 실제 검색까지 다시 확인한 것은 아닙니다.** 현재 컬렉션 포인트 수를 다시 읽었다고 주장하지 않습니다. 이전 기록의 A55,810/B25,540/C16,249·BGE17,652를 유지할 의도로 기존 데이터를 건드리지 않았습니다.

## 6. 사용자가 최종 화면을 확인하는 최소 순서

1. **추가 API 호출 없이** `http://127.0.0.1:8502` 저장 응답 리뷰 화면에서 자동 갱신·준거법 탭을 확인합니다. 각 설명 아래 양쪽 근거 펼치기에서 원문·ID·페이지를 볼 수 있습니다.
2. 실제 서비스는 `http://127.0.0.1:8501`입니다. 새 사진부터 다시 검색하려면 사용자 PC에서 기존 Docker/Qdrant를 정상 실행한 후 기존 자료로 OCR/비교를 진행합니다.
3. 향후 새 비교 설명을 만들 때에만 근거 전송에 동의하고 한국어 비교 설명 생성 버튼을 누릅니다. 이 단계는 유료 API를 사용할 수 있으며, 현재 저장 응답 리뷰에는 필요하지 않습니다.
4. 실행·설정·필수 데이터 경로와 새 PC 준비 범위는 [README](../../README.md)를 확인합니다. 소스만 복사하면 기존 Qdrant 데이터와 캐시가 따라가지 않습니다. 이 작업에서 데이터 이관을 하지 않았습니다.

## 남은 한계와 리뷰 대기

- 정규식 추출이 포괄하는 표현·검색 문맥·선택된 인용문 범위에 한계가 있습니다. 전체 계약의 모든 조건을 분석한 결과가 아닙니다.
- 자유로운 설명의 모든 의미를 문자열/정규식으로 보장하지 않습니다. 수치·ID·필드·경고를 검사하고 두 사례를 대조했으며, 작은 시연 표본의 결과입니다.
- 모델은 긴 파일명이나 근거 약칭을 문장에 복사할 수 있습니다. 실제 응답은 편집하지 않고 보존했으며, 스타일은 사용자 리뷰 항목으로 남깁니다.
- 미확인/적용 범위 경고는 모델이 생략하더라도 원래 판정 메시지를 별도로 유지합니다. 이 경고와 실제 생성 문장을 구분합니다.
- 과거145건의 독립 사람 검토는 계속 대기입니다. 이번 두 사례 통과를 일반 정확도 또는 사람 검토 성공률로 표현하지 않습니다.

**MVP 시연 범위의 구현·실제 두 생성 검증·리뷰 자료 준비를 완료했습니다. 사용자와 결과 리뷰 후 별도 OK가 오면 최신 소스/안내/설정 예시/검증 보고서를 포함한 통합 ZIP 한 개를 만들 계획입니다. 지금은 ZIP과 최종 패키징 폴더를 만들지 않습니다.**
