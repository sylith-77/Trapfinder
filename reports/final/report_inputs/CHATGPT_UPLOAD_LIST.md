# ChatGPT에 전달할 파일

현재는 아래8개를 우선 첨부하시면 됩니다. 이 폴더는 보고서 작성용 자료이며 완성 보고서나 통합 ZIP이 아닙니다.

1. `REPORT_METRICS.csv` — 그래프·표 수치, 원건수/분모, 단계·방법·조건·출처.
2. `REPORT_CASES.json` — 원문과 기록된 수정 전후8사례, 미기록 범위.
3. `ACTUAL_GENERATION_RESULTS.json` — 실제3응답 원문, 입력·양쪽 인용문·근거 약칭 대응·경고·기준·비용.
4. `REPORT_NOTES_KO.md` — 평가 정의·선정/검토 주체·현재 구현·한계·환경·해석 지침.
5. `sources/evaluation/gemini_run/RESULTS_REVIEW.md` — 초기 Gemini 색인/검색 상세. **후속 승인 AI 검토 전 문서**입니다.
6. `sources/evaluation/review_apply_20261112/RESULTS_REVIEW_KO.md` — 승인 AI 의미 검토, C384 선정 및 후처리 수정.
7. `sources/evaluation/ui_review_20261116/RESULTS_REVIEW_KO.md` — UI의 신청 기한/Palmer 제목 수정.
8. `sources/evaluation/mvp_finish_20261117/RESULTS_REVIEW_KO.md` — 실제 생성 MVP 최종 검증 보고서.

보고서의 화면 그림에는 기존 자료인 다음2장을 추가 전달할 수 있습니다. 새 시연이나 추가 API 호출 결과가 아닙니다.

- `sources/evaluation/mvp_finish_20261117/review_law.jpg`
- `sources/evaluation/mvp_finish_20261117/review_renewal.jpg`

출처 세부 확인이 필요하면 `SOURCE_MANIFEST.json`, `VALIDATION_SUMMARY.json` 및 manifest에 대응하는 `sources/` 파일을 함께 전달합니다. 원본 CSV/JSON과 상세 보고서는 평가 시점을 구분하며, 해석 충돌 시 `REPORT_NOTES_KO.md`의 구분과 원본 JSON을 우선합니다. 원본 모델 문장을 수정하거나 미측정 값을 채우지 마십시오.

최종 보고서와 사용된 그림/표 파일이 완성되면 사용자 PC의 파일을 확인한 뒤 이미 주신 승인에 따라 통합 ZIP을 만듭니다. 이번 통합 ZIP은 아직 생성하지 않았습니다.
