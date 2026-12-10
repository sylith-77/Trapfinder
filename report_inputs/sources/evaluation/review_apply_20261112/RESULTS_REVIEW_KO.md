# 승인 검토 적용 결과

코드 적용 및 실제 검색 검증: **2026-11-12 17:42 KST**. 보고서 마감·현재 환경 확인: **2026-11-16 KST**.

현재 MVP 기본값을 **C384**로 적용했습니다. 임베딩·토큰 계수·LLM 외부 API 호출은 **각 0회**, 재임베딩은 없습니다. 최종 ZIP은 만들지 않았으며 이 수정 결과의 사용자 리뷰와 별도 OK를 기다립니다.

현재 Docker 상태 조회는 `Docker Desktop is unable to start`, 로컬 Qdrant HTTP 조회는 `ReadTimeout`이었습니다. **아래 60회 검색 검증은 11월 12일 정상 실행 중인 기존 Qdrant에서 완료한 기록**입니다. 현재 Docker 실행 상태가 정상이라고 주장하지 않습니다. 컨테이너·컬렉션·볼륨을 삭제하거나 재생성하지 않았습니다. 현재 환경 상태는 [별도 기록](../../../../evaluation/review_apply_20261112/environment_status_20261116.json)에 보존했습니다.

## 1. 문제 → 규칙 → 실제 결과

| 수정 전 문제 | 변경한 공통 규칙 | 확인한 결과 |
| --- | --- | --- |
| 2Themart의 갱신 희망 30일 통지를 거절 기한으로 표시 | wishing/elect/intent 등 신청 목적과 비갱신 목적을 분리. 부정된 희망은 신청으로 처리하지 않음 | 30일을 `신청 통지 기한 문구`에 표시. 거절 기한으로 확정하지 않음. 합의·무통지 자동 문구 병존은 복합/검토 필요 |
| Stamps의 적극적 선택 통지 후 연장을 무통지 자동 갱신으로 표시 | If ... notifies ... intent to renew 조건을 조건부/선택 갱신으로 구분 | 2~6개월 신청 기한이 있는 문맥에서만 신청 필드 표시. 실제 C 검색 청크는 앞 문맥이 없으므로 신청 기한 미확인 경고 |
| 요청된 준거법 어순 및 절 제목 문맥 누락 | 계약 주어 조건을 유지하며 동사 연결·수동/능동 구문·절 제목/항 번호를 보완 | 여섯 표현을 실제 검색 청크에서 검증. English law는 잉글랜드법. software·보증계약·설립지·관할·특허 단독 문장은 계약 법으로 추출하지 않음 |
| 비공개 기한과 부속조항을 완전 비교로 오인할 위험 | 마스킹된 수치 기한 미확인, 본문/주별 수정/Schedule 적용 범위와 복수 법 경고 | Kitov/Vapotherm/Fusion은 부분 참고. Goosehead Texas/Illinois와 Burger King Florida/Schedule New York은 범위/충돌 검토 필요. 법률적 우선순위는 결정하지 않음 |

업로드·CUAD 사례는 모두 노트북 runtime의 동일한 `extract_evidence`를 사용합니다. CUAD 값은 실제 검색된 범위 안에서만 추출하며 원문 전체에서 누락된 기한을 보충하지 않습니다. 기존 인용 좌표와 갱신/통지 근거 ID 분리도 유지했습니다. 서로 다른 계약 종류는 조항 문구 참고이며 같은 거래 조건을 권장하지 않습니다.

## 2. 검증 결과

- 기존 고정 20건 표시값: **20/20**. 입력·정답을 변경하지 않았습니다. 이 점수는 해당 고정 표시값 회귀이며 검색 일반 정확도가 아닙니다.
- 새 회귀 테스트: **14개 통과**. 여섯 실제 준거법 표현의 검색 문맥, 신청/거절, 조건부 갱신, 부정문, unless, 이어지는 Such/which notice, 일반 해지/옵션 기한 혼입 방지, 비공개 수치, 부속 범위, 캐시 결손 차단을 포함합니다.
- 기존 smoke 검증 통과. Streamlit 시작 화면 C 및 결과 화면의 구조화 값·부분 참고·신청 기한 미확인·복합/충돌 경고 표시 통과.
- 승인 AI 인용·좌표 **455개**를 원문과 대조했습니다. 145개 AI 기록과 방문 180개를 별도로 검증했습니다.

[회귀 로그](regression_validation.log) · 기존 smoke 로그（원기록의 미포함 자료: `smoke_validation.log`） · [화면 검증](../../../../evaluation/review_apply_20261112/ui_validation.json) · [고정20건 표시값](clause_score.json)

## 3. 검색 결과와 표시 변화

고유 질의 **12개**의 기존 Gemini 질의 벡터 캐시로 같은 20건×A/B/C, 총 **60회**를 실검색했습니다. 모든 검색의 상위20청크 **ID·순위·점수·payload** 및 상위3계약 그룹이 수정 전과 동일합니다. 모델·768차원·L2·문서/질의 task·원문 버전·BGE WordPiece 청킹·겹침 목표32·제외20그룹은 유지했습니다. 128/256/384 및 겹침32는 BGE WordPiece 기준이며 Gemini 토큰 수가 아닙니다.

각 방식의 화면은 전후 모두 60개 사례 방문을 표시합니다. 정규식 후처리로 **10개 검색의 표시 목록**, **16개 표시 방문**이 달라졌습니다. raw 상위3그룹 방문 중 질문 근거를 새로 추출한 방문은 **12개**입니다. 숨겨진 후보 복구와 부분 참고 경고를 검색 순위 개선으로 세지 않았습니다.

| 화면 표시 180방문의 후처리 상태 | 방문 수 |
| --- | ---: |
| 준거법 문구 확인 | 83 |
| 준거법 범위 참고/검토 필요 | 7 |
| 갱신 부분 참고/수치 기한 비교 미완료 | 61 |
| 갱신 정규식상 비교 필드 확인 | 29 |

이 상태는 정규식의 필드 가용성 표시입니다. 사람의 비교 적합성 확정이나 승인 AI의 의미 기준과 동일한 지표가 아닙니다. 화면 선택은 raw 상위20청크에서 근거가 있는 최대3사례이며, 평가용 raw 상위3그룹과 별도로 기록합니다.

[전후 표시 목록](display_delta.json) · [수정 후 상태·인용](after/display_evidence.json) · [raw 상위3 방문의 숨김/참고 변화](raw_top3_presentation.json) · [원본 검색과의 동일성 검증](validation_summary.json)

## 4. C 기본값과 남은 한계

| 승인 AI 의미 검토 지표 | A128 | B256 | C384 |
| --- | ---: | ---: | ---: |
| 질문별 완전 비교 후보가 하나 이상 존재 /20 | 19 | 19 | 20 |
| 완전 비교 후보 방문 /60 | 35 | 43 | 42 |
| 수정 후 그 후보가 하나 이상 화면에 표시되는 질문 /20 | 19 | 19 | 20 |
| 승인 AI 완전 후보이나 후처리 근거 부족으로 계속 숨겨진 방문 | 3 | 10 | 6 |

앱·CLI·노트북 `DEFAULT_VARIANT` 및 `.env.example`, 실제 `.env`의 variant 설정에 C를 적용했습니다. 기존 `.env`의 나머지 설정은 보존하고 키 값은 출력하지 않았습니다. 기존 145건 `blind_review.json`은 그대로 pending입니다. 별도 [승인 AI 결과](../../../../evaluation/review_apply_20261112/approved_ai_review.json)와 [집계](approved_ai_score.json)에 `reviewer_type=AI`, `user_approved=true`, `independent_human_review=false`를 기록했습니다. `direct_clause`를 사람 판정 `direct`로 바꾸지 않았습니다.

C의 주 지표 우위는 1건입니다. 고정20건의 MVP 선택이며 일반 정확도·통계적 우월성·사람 독립 검토 성공률로 해석하지 않습니다. 다중 주어/특수 한정문, 선택 관할에 따른 법, automatically continue 등 이번 여섯 표현 밖의 일부 문구는 여전히 후처리에서 누락됩니다. 의미상 충분한 후보가 있어도 일부 방문은 숨겨집니다. 법률적 우선순위, 적용 범위 확정, 비공개 수치 복원은 하지 않았습니다. 사람 독립 검토145건, 질문 개선·MiniLM 비교는 남은 후속 작업입니다.

## 5. API·원본·색인 보존

| 이번 검증 | 실제 외부 호출 |
| --- | ---: |
| Gemini 임베딩 | 0 |
| Gemini countTokens | 0 |
| LLM 답변 생성 | 0 |

최종 60회 재검색의 캐시 사용은 60회이며 신규 벡터는 0개입니다. 별도 MockTransport 검증도 통과했으며, 모의 429/403 응답은 실제 API 오류가 아닙니다. 캐시 전용 모드는 DB 읽기 전용·HTTP 클라이언트 미생성·결손 시 즉시 중단으로 강제했습니다. [API 집계](../../../../evaluation/review_apply_20261112/after/api_usage.json)를 보존했습니다.

기존 Gemini A55,810/B25,540/C16,249 및 중단 BGE17,652개를 11월12일 Qdrant에서 확인했습니다. M3 로컬 저장 경로도 유지합니다. 입력·정답·원본 raw 60회·원본 검토145건·Gemini 캐시·API 로그·BGE 중단 기록의 SHA-256은 수정 전과 같습니다. 11월16일 재확인에서도 보호 파일 해시가 같습니다. 모델·컬렉션·Docker 볼륨을 삭제하거나 새로 구축하지 않았습니다. 현재 Docker 시작 오류는 위의 별도 환경 상태로 남깁니다.

수정 전 코드와 평가 전체 백업: `.local/review_apply_backup_20261112_171441`. 원본 결과는 `evaluation/gemini_run`, 이번 결과는 `evaluation/review_apply_20261112`입니다.

## 재현

```powershell
.\.venv\Scripts\python.exe -m unittest test_review_regressions -v
.\.venv\Scripts\python.exe verify.py smoke --cache-only
# Docker Qdrant가 다시 정상 실행된 상태에서만 실행합니다.
.\.venv\Scripts\python.exe verify.py evaluate --cache-only --results-dir evaluation/review_apply_20261112/after
.\.venv\Scripts\python.exe review_validation.py
```

`--cache-only` 검증은 기존 평가 폴더 덮어쓰기를 거부합니다. 질의 캐시가 없으면 결손을 보고하고 외부 호출 없이 멈춥니다. 현재 Docker가 실행되지 않아 지금 위 검색을 성공했다고 재기록하지 않았습니다. **최종 ZIP은 별도 OK 전까지 만들지 않습니다.**
