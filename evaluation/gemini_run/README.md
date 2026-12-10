# Gemini A·B·C 실험

모델은 `gemini-embedding-001`, 서비스 버전은 `001`, 출력은 768차원 float32 저장·L2 정규화·cosine입니다. 문서는 RETRIEVAL_DOCUMENT, 질문은 RETRIEVAL_QUERY를 사용합니다. BGE 지시문은 붙이지 않습니다.

사용자가 유료 프로젝트의 임베딩 처리를 명시적으로 허용했습니다. 결제 설정을 변경하지 않았습니다. API 키만으로 결제 상태·잔액·활성 RPM/TPM/RPD를 확인했다고 보고하지 않습니다. 실제 계정 한도는 AI Studio에서 확인할 수 있습니다.

청킹 경계는 기존 검증 결과를 재사용합니다. **A 128 / B 256 / C 384, 겹침 목표 32는 BGE WordPiece 본문 토큰 기준이며 Gemini 토큰 수가 아닙니다.** Gemini 입력 토큰은 별도의 countTokens 호출로 계수하고 모델·본문 해시별로 저장합니다. 모델 한도 2,048에서 프레이밍 여유 64를 둔 실제 본문 상한 1,984 초과 입력은 호출 전에 거부하며 잘라내지 않습니다. API가 반환하지 않는 잘림 플래그를 확인한 것처럼 표시하지 않습니다.

| 파일 | 기록 |
| --- | --- |
| `access_probe.json` | 키를 노출하지 않은 모델 사용 가능 여부·모델 정보·실제 countTokens 호출 |
| `vector_probe.json` | 문서·질의 task, 뒤집은 입력의 응답 순서 비교, 768차원·유한값·L2 검사 |
| `request_plan.json` | 총 97,599청크, 문서 고유 본문 95,513개와 고정 질의 12개에 대한 최초 계수 최대 95,525회 |
| `preflight.json` | 기존 청크 해시·원문 복원·좌표·누락·고정 20건·제외 그룹과 새 색인 ID |
| `benchmark.json` | 실제 CUAD A·B·C 각 32개 계수·임베딩·저장·검색, 캐시 재사용과 BGE 보존 검증 |
| `status.json` | 임베딩 API 호출 없이 읽은 Qdrant 실제 저장 수·캐시 수·한도 오류 상태 |
| `source_validation.json` | 소스·노트북 컴파일, 고정 입력 보존, 키 미노출·배포 제외 검사와 파일 해시 |
| `validation/test_gemini_backend.py` | 외부 호출 없이 모의 API로 벡터 검증·캐시·task 분리·상한 거부·429 복구·403 중단·키 숨김 검사 |

최초 계수 결과와 성공 벡터는 `.local/trapfinder-gemini/gemini_cache.sqlite3`에 보존합니다. API 성공 직후 Qdrant 저장 전에 커밋하므로 Qdrant 저장 실패나 중단 후에도 API 재호출을 줄입니다. 검증용 합성 문서·질의의 계수 3건은 전체 CUAD·고정 질의의 최대 95,525건과 별도입니다. 소량 검증의 96개 CUAD 본문과 이후 전체 처리 중 중복은 다시 계수하지 않습니다.

실제 소량 측정의 계수 호출 평균은 약 0.110초였습니다. 8개 동시 계수의 단순 이론값은 약 22분이고 32개 배치 기준 계수·임베딩의 전체 선형 추정은 약 86분입니다. 실제 프로젝트 한도·공유 부하·전체 배치 크기 64의 영향을 반영한 보장 시간이 아닙니다. 전체 실행 기록의 실제 경과 시간으로 대체합니다.

실제 429가 발생하면 RetryInfo/Retry-After 또는 지수 대기로 기다리고 계수 동시성을 줄입니다. 최대 6회 후에도 해결되지 않거나 일일/0 한도·권한·잔액 문제가 확인되면 성공 결과·진행 위치·안전한 오류 기록을 보존하고 멈춥니다. 모의 테스트의 429·403은 실제 프로젝트 오류가 아닙니다.

고정 입력과 표시값 rubric은 상위 `evaluation/inputs.json`, `evaluation/clause_rubric.json`을 변경 없이 사용합니다. 전체 실검색은 상위 20청크와 상위 3계약 그룹을 유지합니다. `dense_hits.json`, `dense_results.json`, `display_checks.json`에 검색과 표시 결과를 구분하고, `blind_review.json`과 `score.json`은 사람 검토 상태를 보존합니다. 미검토는 오답이나 검토 완료로 표시하지 않습니다.

공식 자료: [모델 한도·버전](https://ai.google.dev/gemini-api/docs/models/gemini-embedding-001), [토큰 계수](https://ai.google.dev/api/tokens), [임베딩 API](https://ai.google.dev/api/embeddings), [가격](https://ai.google.dev/gemini-api/docs/pricing#gemini-embedding), [계정별 한도 확인](https://ai.google.dev/gemini-api/docs/rate-limits).

최종 ZIP은 결과를 사용자와 리뷰하고 OK를 받은 뒤 생성합니다.
