# 데이터 출처와 포함 범위

CUAD v1: The Atticus Project, Dan Hendrycks, Collin Burns, Anya Chen, Spencer Ball, “CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review”, NeurIPS 2021.

- [공식 데이터 소개와 CC BY 4.0 표시](https://www.atticusprojectai.org/cuad/)
- [공식 저장소·원자료 제공 경로](https://github.com/The-Atticus-Project/cuad)
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

evaluation과 report_inputs에는 공개 CUAD의 일부 원문·발췌, 고정 입력·좌표 정답, 검색 후보·검토 집계와 저장 생성 응답이 있습니다. 원문에서 OCR·교정·청킹·규칙 추출·검색·생성으로 처리한 자료는 원본 계약과 구분하며, 개별 근거의 계약 식별자·원문 위치·버전을 보존했습니다. 가공된 예측·AI 검토·한국어 생성 문장은 CUAD 공식 정답을 대체하지 않습니다.

CUAD 전체 원문, Qdrant 벡터 색인·스냅샷, active manifest/catalog, SQLite 벡터 캐시, 토크나이저 캐시와 API 키는 이 저장소에 포함하지 않습니다. 기존 색인·캐시의 공개 게시는 보류했습니다. 원문·라벨에 원 출처의 조건을 유지하며 프로젝트 코드 전체에 새 라이선스를 부여하지 않았습니다.
