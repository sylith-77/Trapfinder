# BGE-small 실험 기록

이번 실험은 Windows PC의 Docker Qdrant 1.15.5와 `BAAI/bge-small-en-v1.5` 하나를 사용합니다. 모델과 토크나이저 SHA는 `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`입니다.

| 기록 | 내용 |
| --- | --- |
| `docker_environment.json` | 실제 PC·Docker·Qdrant 버전, CPU·메모리, 포트·볼륨과 재시작 후 저장 유지 검사 |
| `source_provenance.json` | 공식 CUAD ZIP MD5, JSON과 고정 입력 SHA-256 |
| `model_download.json` | 고정 revision, 다운로드 시간, 모델·토크나이저 파일 해시와 라이브러리 버전 |
| `source_validation.json` | 코드·노트북 컴파일, 고정 입력·rubric 보존, 수정 파일 해시 |
| `stopped_status.json` | 사용자 요청 중단 후 서버 exact count, 저장 ID 연속성·버전 검증, 다음 청크와 조건부 재개 정보 |
| `benchmark.json` | 각 방식 32개 실제 청크의 선정 정보, 워밍업·3회 CPU 측정, 저장 시간과 전체 추정 |

전체 청킹 검사는 `.local/trapfinder-bge-small/preflight.json`, 검사한 청크는 같은 상태 경로의 `preflight/chunks_A.jsonl` 등에 있습니다. 색인별 `catalog.json`은 원문·청크·모델 메타데이터를 묶은 로컬 스냅샷입니다. `build_run_*.json`은 실제 처리·재사용 수와 시간을 기록하고, `qdrant_snapshot.json`은 Docker 볼륨에 저장한 벡터 스냅샷을 가리킵니다.

고정 20건의 원본 입력과 표시값 채점 기준은 상위 `evaluation/inputs.json`, `clause_rubric.json`이며 변경하지 않습니다. 실제 검색은 `dense_hits.json`에 상위 20청크, `dense_results.json`에 상위 3계약 그룹을 기록합니다. `display_checks.json`은 화면 표시 단계에서 정규식 근거를 찾았는지 별도로 기록합니다. `blind_review.json`과 `score.json`은 사람 검토용입니다.

Codex의 판정은 초안입니다. 사람이 검토한 기록에만 `reviewed` 상태를 부여합니다. 검토가 남으면 확정 분모와 대기 건수를 구분하며, 미검토 항목을 실패로 보고하지 않습니다. 표시값 회귀 20/20과 A·B·C 실검색의 근거 확보 성공률은 별도 지표입니다.

원본 체크포인트의 `evaluation/*_checkpoint.json`과 `clause_comparison.json`은 이전 검증 이력입니다. 이번 실행 결과와 구분해 보존합니다. 전체 결과를 사용자와 리뷰한 뒤, 사용자 OK 후 최종 ZIP을 생성합니다.
