# %% [markdown]
# ## 환경과 검증 입력
# 노트북의 런타임을 불러오고, 합성 계약서 두 페이지와 기대값 확인 함수를 준비합니다.

# %%
"""VS Code cells and CLI for reproducing each Trapfinder verification stage."""
import argparse
import io
import json
import os
import re
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from streamlit_trapfinder import load_engine, reset_upload_state, upload_identity

engine = load_engine()


def check(name, expected, actual):
    print(f"{name} · 기대 {expected!r} · 실제 {actual!r}", flush=True)
    if expected != actual:
        raise AssertionError(name)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sample_pages():
    return [
        "SERVICES AGREEMENT\n\n"
        "1. Term\nThis Agreement will automatically renew for successive periods of one year, "
        "unless either party opts out under Section 7.\n\n"
        "2. Governing Law\nThis Agreement is governed by the laws of the State of Delaware. "
        "The courts of New York shall have exclusive jurisdiction.",
        "7. Notices\nEither party shall give written notice of non-renewal at least thirty (30) days "
        "before the expiration of the then-current term, by certified mail.",
    ]


def as_pages(texts):
    return [engine.OCRPage(number, text, text) for number, text in enumerate(texts, 1)]


def verify_clause_regressions():
    status, rows = engine.extract_evidence(as_pages(["This Agreement does not renew automatically."]), "renewal")
    check("어순이 다른 자동 갱신 부정", ("자동 갱신 없음", ["자동 갱신 없음"]),
          (status, [row["fields"]["갱신 방식"] for row in rows]))
    software = "Any software governed by the laws of Germany is excluded from this Agreement."
    check("소프트웨어에만 적용되는 법 제외", ("제공 사진에서 미확인", []),
          engine.extract_evidence(as_pages([software]), "law"))
    english = "This Agreement is governed by English law."
    _, law = engine.extract_evidence(as_pages([english]), "law")
    check("English law 어순", ["잉글랜드법"], [row["fields"]["적용 법"] for row in law])
    reordered = ("This Agreement shall be construed in accordance with and governed by the laws "
                 "of the State of South Dakota.")
    _, law = engine.extract_evidence(as_pages([reordered]), "law")
    check("해석 문구 뒤에 연결된 준거법", ["the State of South Dakota"],
          [row["fields"]["적용 법"] for row in law])
    software_reordered = ("Any software shall be construed in accordance with and governed by the laws "
                          "of Germany and is excluded from this Agreement.")
    check("새 어순도 소프트웨어만 대상으로 하면 제외", ("제공 사진에서 미확인", []),
          engine.extract_evidence(as_pages([software_reordered]), "law"))
    mixed_law = "This Agreement is governed by the laws of Ohio; this Agreement is governed by the laws of Iowa."
    status, rows = engine.extract_evidence(as_pages([mixed_law]), "law")
    check("한 문장에 준거법 두 개가 명시된 경우", ("적용 범위 확인 필요", 2),
          (status, len({row["id"] for row in rows})))

    shared = ("This Agreement automatically renews for successive periods of one year unless either party gives "
              "written notice of non-renewal at least 30 days before the expiration of the current term.")
    different = ("Either party may terminate for force majeure by giving written notice "
                 "at least 12 months before expiration.")
    _, own = engine.extract_evidence(as_pages([shared + " " + different]), "renewal")
    check("갱신과 거절 통지가 같은 인용 범위를 공유해도 ID 분리", (2, 2, 1),
          (len(own), len({row["id"] for row in own}), len({(row["start"], row["end"]) for row in own})))

    def replay(text, question, checks=None):
        contract = test_contract("replay", "replay", "services", text)
        chunk = {"chunk_id": "hit", "contract_id": contract.contract_id,
                 "contract_group_id": contract.contract_group_id, "char_start": 0, "char_end": len(text),
                 "source_text_version": contract.source_text_version, "body": engine.normalize(text)[0], "summary": ""}
        index = SimpleNamespace(contracts={contract.contract_id: contract}, chunks={"hit": chunk})
        return engine.select_cases(index, [("hit", 1.0)], question, hybrid=False, checks=checks)

    checks = []
    check("검색이 반환한 English law 문장의 사례 표시", 1, len(replay(english, "law", checks)))
    check("검색이 반환한 소프트웨어 문장의 사례 제외", 0, len(replay(software, "law", checks)))
    check("검색 후보와 추출 결과 별도 기록", [(["hit"], True), (["hit"], False)],
          [(row["chunk_ids"], row["has_question_evidence"]) for row in checks])
    cases = replay(shared, "renewal")
    _, found = engine.extract_evidence(as_pages([shared]), "renewal")
    case_rows = cases[0]["evidence"]
    check("CUAD 인용의 근거 ID 분리", 2, len({row["id"] for row in case_rows}))
    check("양쪽 원문 값 동일", [row["fields"] for row in found], [row["fields"] for row in case_rows])
    claims = []
    for user_row, case_row in zip(own, case_rows, strict=True):
        field, value = next(iter(case_row["fields"].items()))
        claims.append({"case_id": "replay", "case_ref": case_row["id"], "user_ref": user_row["id"],
                       "field": field, "case_value": value, "user_value": value})
    result = engine.validate_explanation({"claims": claims, "checks": []}, "renewal", own, cases)
    check("같은 문장에서 갱신 방식과 통지 기한을 각각 참조", (2, 0),
          (len(result["claims"]), result["rejected"]))


# %% [markdown]
# ## 1. OCR과 원문 근거
# Tesseract 결과, 통지 페이지 누락, 준거법과 관할 구분, 재업로드 초기화를 확인합니다.

# %%
def verify_evaluation():
    contract = test_contract("candidate", "candidate-group", "services", "x" * 30)
    case = {"id": "example", "question": "renewal", "query": "automatic renewal notice", "contract_group_id": "source-group",
            "contract_type": "services", "required": {"deadline": []}}
    reviewed = {"review_id": "example-review", "case_id": case["id"], "contract_id": contract.contract_id,
                "source_text_version": contract.source_text_version, "source_char_count": len(contract.text),
                "relevance": "direct", "status": "reviewed", "evidence": {"deadline": [[4, 14]]},
                "candidate_ranges": [{"start": 0, "end": 10}]}
    for name, ranges, expected in [
        ("검색 범위 밖까지 이어진 정답은 일부 확보", [[0, 10, "a"]], 1),
        ("같은 계약의 두 청크가 정답 전체 확보", [[0, 10, "a"], [10, 20, "b"]], 2),
        ("한 청크가 정답 전체 확보", [[0, 20, "a"]], 3),
        ("정답과 겹치지 않는 청크", [[0, 4, "a"]], 0),
    ]:
        check(name, expected, engine.capture_level(case, reviewed, ranges, contract=contract))
    outside = {**reviewed, "evidence": {"deadline": [[4, 31]]}}
    stale = {**reviewed, "source_text_version": "different-source"}
    for name, record in [("원문을 벗어난 정답 차단", outside), ("다른 원문 버전 차단", stale),
                         ("참고 후보의 다른 원문 버전 차단", {**stale, "relevance": "reference"})]:
        try:
            engine.capture_level(case, record, [[0, 10, "a"]], contract=contract)
        except ValueError:
            check(name, True, True)
        else:
            raise AssertionError(name)
    results = {case["id"]: {
        mode: [{"group": contract.contract_group_id, "contracts": {contract.contract_id: ranges}}]
        for mode, ranges in {
            "A": [[0, 10, "a"]], "B": [[0, 20, "b"]], "C": [[0, 10, "c"], [10, 20, "d"]],
        }.items()
    }}
    score = engine.score_evaluation([case], results, [reviewed], contracts=[contract])
    check("실제 채점 진입점의 일부·완전 확보 집계", {"A": 0, "B": 1, "C": 1}, score["totals"])
    for text,expected in [("AAAAAA  BBBBBBBB",2),("AAAAAAXXBBBBBBBB",1)]:
        spaced=test_contract("spaced","spaced-group","services",text)
        record={**reviewed,"contract_id":spaced.contract_id,"source_text_version":spaced.source_text_version,
                "source_char_count":len(text),"evidence":{"deadline":[[2,14]]}}
        check("청크 사이 공백만 연결하고 실제 문자 누락은 부분 확보",expected,
              engine.capture_level(case,record,[[0,6,"left"],[8,16,"right"]],contract=spaced))
    try:
        engine.validate_embedding_manifest({"model": {"name": "BAAI/bge-m3"}})
    except ValueError:
        check("M3 활성 색인 차단", True, True)
    else:
        raise AssertionError("M3 활성 색인을 허용했습니다.")

    def fake_index(left, right):
        chunk = {"chunk_id": "hit", "contract_id": contract.contract_id,
                 "contract_group_id": contract.contract_group_id,
                 "source_text_version": contract.source_text_version,
                 "char_start": left, "char_end": right, "body": contract.text[left:right], "summary": ""}
        return SimpleNamespace(contracts={contract.contract_id: contract}, chunks={"hit": chunk},
                               manifest={"excluded_groups": [case["contract_group_id"]], "model": engine.embedding_metadata()},
                               dense=lambda *args, **kwargs: [("hit", 1.0)])
    with TemporaryDirectory() as folder:
        engine.compare_indexes([case], {mode: fake_index(0, 10) for mode in engine.VARIANTS}, folder)
        path = Path(folder) / "blind_review.json"
        records = read_json(path)
        records[0].update(status="reviewed", relevance="direct", evidence={"deadline": [[4, 14]]}, notes="합성 검증")
        engine.atomic_json(path, records)
        engine.compare_indexes([case], {mode: fake_index(10, 20) for mode in engine.VARIANTS}, folder)
        preserved = read_json(path)[0]
        check("검색 범위 변경 후 사람 정답 보존", ("reviewed", {"deadline": [[4, 14]]}),
              (preserved["status"], preserved["evidence"]))
        check("검색 범위 갱신", 10, preserved["candidate_ranges"][0]["start"])


def verify_ocr(run_tesseract):
    texts = sample_pages()
    pages = as_pages(texts)
    check("별도 통지 페이지 생략", "일부 정보 확인 필요", engine.extract_evidence(pages[:1], "renewal")[0])
    status, renewal = engine.extract_evidence(pages, "renewal")
    check("갱신·통지 분리", "근거 문구 확인", status)
    check("통지 페이지", 2, next(row["page"] for row in renewal if "거절 통지 기한 문구" in row["fields"]))
    deadline = next(row for row in renewal if "거절 통지 기한 문구" in row["fields"])
    check("다른 통지 일수 거절", False,
          engine.evidence_matches(deadline, "거절 통지 기한 문구",
                                  deadline["fields"]["거절 통지 기한 문구"].replace("thirty (30)", "sixty (60)")))
    _, referenced = engine.extract_evidence(as_pages([
        texts[0], "7. Notices\nAny notice under this Section shall be delivered by certified mail "
        "at least 45 days before the end of the then-current term."
    ]), "renewal")
    check("번호로 참조된 통지 기한", True, any(
        "45 days" in row["fields"].get("거절 통지 기한 문구", "") for row in referenced
    ))
    _, law = engine.extract_evidence(pages, "law")
    check("준거법과 관할 구분", ["the State of Delaware"], [row["fields"]["적용 법"] for row in law])
    check("비갱신 명시", "비갱신 문구 확인",
          engine.extract_evidence(as_pages(["This Agreement shall not be renewed."]), "renewal")[0])
    check("자동 갱신 없음", "자동 갱신 없음",
          engine.extract_evidence(as_pages(["This Agreement shall not automatically renew."]), "renewal")[0])
    check("중도해지 제외", "제공 사진에서 미확인", engine.extract_evidence(as_pages([
        "Either party may terminate for breach on 30 days' written notice."
    ]), "renewal")[0])
    check("관할 단독 제외", "제공 사진에서 미확인",
          engine.extract_evidence(as_pages(["The courts of New York shall have exclusive jurisdiction."]), "law")[0])
    verify_clause_regressions()

    class Upload(io.BytesIO):
        name = "same.png"

    state = {"upload_identity": upload_identity([Upload(b"first")]), "ocr_pages": pages,
             "ocr_edit_1": "old", "comparison": "old"}
    identity = upload_identity([Upload(b"second")])
    reset_upload_state(state, identity)
    check("같은 파일명으로 교체", {"upload_identity": identity}, state)
    if not run_tesseract:
        print("Tesseract 추론 생략 · --ocr로 합성 이미지 실행")
        return
    check("Tesseract 영어 데이터", True, "eng" in engine.tesseract_languages())
    recognized = [engine.ocr_page(image, number) for number, image in enumerate(sample_images(), 1)]
    check("합성 이미지 OCR의 영문 근거", "the State of Delaware",
          engine.extract_evidence(recognized, "law")[1][0]["fields"]["적용 법"])
    check("합성 이미지 OCR의 통지", True, any(
        "thirty (30) days" in row["fields"].get("거절 통지 기한 문구", "").lower()
        for row in engine.extract_evidence(recognized, "renewal")[1]
    ))
    check("OCR 단어 좌표", True, all(page.words and len(page.words[0]["bbox"]) == 4 for page in recognized))
    return recognized


def sample_images():
    from PIL import Image, ImageDraw, ImageFont
    from textwrap import fill

    images = []
    for text in sample_pages():
        image = Image.new("RGB", (1700, 700), "white")
        font = ImageFont.truetype("arial.ttf" if os.name == "nt" else "DejaVuSans.ttf", 32)
        content = "\n".join(fill(line, width=75) for line in text.splitlines())
        ImageDraw.Draw(image).multiline_text((80, 50), content, fill="black", font=font, spacing=16)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        images.append(buffer.getvalue())
    return images


# %% [markdown]
# ## 2. 청킹과 색인
# 실제 BGE-M3 토크나이저로 길이와 원문 좌표를 확인하고, 테스트 벡터 색인을 준비합니다.

# %%
def fixture_encoder(tokenizer):
    class FixtureEncoder:
        def encode(self, texts):
            vectors = []
            for text in texts:
                values = [0.0] * engine.DIMENSION
                for word in re.findall(r"[a-z]+", text.lower()):
                    values[int(engine.digest(word)[:8], 16) % engine.DIMENSION] += 1.0
                vectors.append(values)
            lengths = [len(tokenizer(text)["input_ids"]) for text in texts]
            return vectors, lengths

    encoder = FixtureEncoder()
    encoder.tokenizer = tokenizer
    return encoder


def test_contract(key, group, kind, text):
    return engine.Contract(key, f"Fixture {key}", kind, f"fixture:{key}", engine.digest(text),
                           text, [], None, "", group, anchors=engine.sample_hashes(text, 9, 1024))


def verify_chunks(tokenizer):
    text = "Heading\n\nThis first short sentence is present. " + "A renewal must be reviewed " * 200 + "."
    normalized, _ = engine.normalize(text)
    for label, size in engine.VARIANTS.items():
        chunks = list(engine.chunk_text(text, tokenizer, size))
        check(f"{label} 본문 토큰·겹침·원문 복원", True, all(
            0 < length <= size and 0 <= overlap <= engine.OVERLAP
            and engine.normalize(text[left:right])[0] == body
            for left, right, body, length, overlap in chunks
        ))
        rebuilt = engine.normalize(" ".join(text[start:end] for start, end in engine.union_ranges(
            (row[0], row[1]) for row in chunks
        )))[0]
        check(f"{label} 긴 문장 누락 없음", engine.digest(normalized), engine.digest(rebuilt))


# %% [markdown]
# ## 3. dense 검색과 근거
# Qdrant 검색의 공통 필터와 반환된 영문 인용이 저장된 원문과 일치하는지 확인합니다.

# %%
def verify_dense(index, pages):
    scope = engine.SearchScope("services", frozenset({"excluded"}))
    for question in engine.QUESTIONS:
        query = engine.rewrite(question, "services", False)[0]
        hits = index.dense(query, scope)
        check(f"{question} dense 필터", True, bool(hits) and all(
            scope.contains(index.chunks[key]) for key, score in hits
        ))
        cases = engine.search_cases(index, pages, question, excluded={"excluded"})["cases"]
        check(f"{question} dense 원문", True, bool(cases) and all(
            case["contract"].text[row["start"]:row["end"]] == row["quote"]
            for case in cases for row in case["evidence"]
        ))


# %% [markdown]
# ## 4. 하이브리드 검색
# LlamaIndex BM25와 RRF의 결과, 필터 완화 및 계약 그룹 제외를 확인합니다.

# %%
def verify_hybrid(index, pages):
    scope = engine.SearchScope("services", frozenset({"excluded"}))
    query = engine.rewrite("law", "services", True)[0]
    bm25 = index.lexical(query, scope)
    check("BM25 동일 필터", True, bool(bm25) and all(scope.contains(index.chunks[key]) for key, score in bm25))
    check("BM25 빈 후보 범위", [], index.lexical(query, engine.SearchScope("franchise")))
    check("RRF 중복 청크 합산", "same", engine.fuse_rrf([[("same", 2), ("first", 1)], [("same", 1)]])[0][0])
    cases = engine.search_cases(index, pages, "law", hybrid=True, excluded={"excluded"})
    check("사례 부족 시 유형 완화", True, cases["relaxed"])
    check("완화 후 그룹 제외와 원문 위치", True, bool(cases["cases"]) and all(
        case["group"] != "excluded" and case["contract"].text[row["start"]:row["end"]] == row["quote"]
        for case in cases["cases"] for row in case["evidence"]
    ))
    return cases["cases"]


# %% [markdown]
# ## 5. LLM 설명과 근거 검증
# 모델 응답의 출처와 값이 일치할 때만 화면 설명으로 채택하는지 확인합니다.

# %%
def verify_llm(cases, use_live):
    example = cases[0]
    row = example["evidence"][0]
    value = row["fields"]["적용 법"]
    claim = {"case_id": example["contract"].contract_id, "case_ref": row["id"],
             "user_ref": "", "field": "적용 법", "case_value": value, "user_value": ""}
    response = {"claims": [claim, {**claim, "case_value": "Wrong State"}, {**claim, "case_id": "wrong"}],
                "checks": ["law"]}
    validated = engine.validate_explanation(response, "law", [], cases)
    check("수치·값 및 출처 불일치 차단", (1, 2), (len(validated["claims"]), validated["rejected"]))
    if use_live:
        if not engine.llm_endpoint():
            raise ValueError("--llm 실행에는 TRAPFINDER_LLM_URL과 TRAPFINDER_LLM_MODEL이 필요합니다.")
        live = engine.explain("law", [], cases)
        print(f"실제 LLM · {live['status']} · 검증된 설명 {len(live['claims'])}건 · 제외 {live['rejected']}건")
        check("실제 LLM 설명", "검증 완료", live["status"])


# %% [markdown]
# ## 검증 실행
# 선택한 단계에 따라 합성 입력 검증, 실제 CUAD 파일럿, 전체 색인, 평가, 촬영본 비교를 실행합니다.

# %%
def smoke(args):
    from qdrant_client import QdrantClient

    verify_evaluation()
    pages = verify_ocr(args.ocr) or as_pages(sample_pages())
    encoder = engine.GeminiDense() if args.real_model else fixture_encoder(engine.bge_tokenizer())
    verify_chunks(encoder.tokenizer)
    contracts = [
        test_contract("same", "excluded", "services", "\n\n".join(sample_pages())),
        test_contract("service", "s1", "services",
                      "This Agreement shall be governed by the laws of California. This Agreement shall automatically "
                      "renew for one year unless notice of non-renewal is provided sixty days before the end of the term."),
        test_contract("license", "l1", "license",
                      "This Agreement shall be governed by the laws of the State of Illinois. This Agreement shall "
                      "automatically renew for one year unless notice of non-renewal is given 30 days prior to expiration."),
        test_contract("lease", "r1", "lease", "This Agreement shall be governed by the laws of Maryland."),
    ]
    model = None if args.real_model else {"test": "synthetic-contracts", "embedding": "fixture"}
    with TemporaryDirectory(dir=engine.work_path()) as folder:
        client = engine.qdrant_client() if args.qdrant_server else QdrantClient(":memory:")
        manifest = engine.build_index(contracts, client=client, encoder=encoder, state=folder, model_versions=model)
        same = engine.build_index(contracts, client=client, encoder=encoder, state=folder, model_versions=model)
        check("색인 재실행 ID", manifest, same)
        index = engine.SearchIndex(manifest, state=folder, client=client, encoder=encoder)
        verify_dense(index, pages)
        cases = verify_hybrid(index, pages)
        verify_llm(cases, args.llm)


def corpus(args):
    if not args.cuad_root:
        raise ValueError("CUAD_ROOT 또는 --cuad-root를 지정하세요.")
    overrides = read_json(args.group_overrides) if args.group_overrides else None
    contracts, mapping = engine.load_cuad(args.cuad_root, overrides)
    engine.atomic_json(engine.work_path() / "mapping.json", mapping)
    print(f"CUAD JSON {mapping['json_records']}건 · TXT 정본 대조 완료 {len(contracts)}건 "
          f"· 매핑 및 좌표 이슈 {len(mapping['issues'])}건")
    return contracts


def clause_score(contracts, inputs):
    rubric = read_json(inputs.with_name("clause_rubric.json"))
    if engine.digest(inputs.read_text(encoding="utf-8")) != rubric["inputs_sha256"]:
        raise ValueError("평가 입력이 고정한 채점 기준과 일치하지 않습니다.")
    cases = engine.read_evaluation_inputs(inputs)
    by_id = {contract.contract_id: contract for contract in contracts}
    details, totals = [], Counter()
    for case in cases:
        contract = by_id[case["contract_id"]]
        if contract.source_text_version != case["source_text_version"]:
            raise ValueError(f"원문 버전 불일치: {case['id']}")
        gold = rubric["cases"][case["id"]]
        status, rows = engine.extract_evidence(as_pages([contract.text]), case["question"])
        if any(row["quote"] != contract.text[row["start"]:row["end"]] for row in rows):
            raise ValueError(f"원문 인용 불일치: {case['id']}")
        if case["question"] == "law":
            fields = {"적용 법": "Governing Law"}
        else:
            fields = {"갱신 방식": "Renewal Term", "거절 통지 기한 문구": "Notice Period To Terminate Renewal"}
        values, overlap = {}, {}
        for field, label in fields.items():
            selected = [row for row in rows if field in row["fields"]]
            values[field] = list(dict.fromkeys(row["fields"][field] for row in selected))
            overlap[field] = any(
                engine.overlaps((row["start"], row["end"]), (start, end))
                for row in selected for name, start, end in case["official_labels"] if name == label
            )
        if "law" in gold:
            places = {
                re.sub(r"^(?:the )?(?:(?:state|commonwealth|province) of )?", "", value.casefold())
                for value in values["적용 법"]
            }
            correct = {"적용 법": places == {gold["law"].casefold()}}
        else:
            deadline = gold["deadline"]
            printed = values["거절 통지 기한 문구"]
            correct = {
                "갱신 방식": values["갱신 방식"] == [gold["mode"]],
                "거절 통지 기한 문구": bool(printed) and all(deadline_matches(value, deadline) for value in printed),
            }
        for field in fields:
            totals[f"{field} · 평가"] += 1
            totals[f"{field} · 근거 겹침"] += overlap[field]
            totals[f"{field} · 값 정답"] += correct[field]
        totals["계약·질문 단위 · 값 모두 정답"] += all(correct.values())
        details.append({"case_id": case["id"], "status": status, "values": values, "overlap": overlap,
                        "correct": correct, "unique_evidence_ids": len({row["id"] for row in rows}) == len(rows)})
    return {"inputs_sha256": rubric["inputs_sha256"], "totals": dict(totals), "details": details}


def deadline_matches(value, gold):
    text = engine.normalize(value)[0].casefold()
    quantity = re.search(r"\((\d+)\)|\b(\d+)\b", text)
    if not quantity or int(quantity.group(1) or quantity.group(2)) != gold["quantity"]:
        return False
    unit = re.match(r"\s+((?:(?:calendar|business|working)\s+)?(?:day|week|month|year))s?\b",
                    text[quantity.end():])
    return bool(unit and unit.group(1) == gold["unit"] and text.startswith(gold["qualifier"])
                and all(anchor in text for anchor in gold["anchors"]))


def preflight(contracts, inputs):
    from gemini_workflow import prepare
    return prepare(engine, contracts, inputs)


def benchmark(args, contracts, inputs):
    from gemini_workflow import benchmark as run_benchmark
    return run_benchmark(engine, args, contracts, inputs)


def pilot(args, contracts, inputs):
    """Exercise real inference and retrieval on a bounded subset of official CUAD."""
    cases = engine.read_evaluation_inputs(inputs)
    excluded = {row["contract_group_id"] for row in cases}
    eligible = sorted((row for row in contracts if row.contract_group_id not in excluded),
                      key=lambda row: (len(row.text), row.contract_id))
    selected = {}
    for question in engine.QUESTIONS:
        groups = set()
        for row in eligible:
            if row.contract_group_id in groups:
                continue
            _, evidence = engine.extract_evidence(as_pages([row.text]), question)
            if any(item["kind"] == question for item in evidence):
                selected[row.contract_id] = row
                groups.add(row.contract_group_id)
            if len(groups) == 4:
                break
    state = engine.work_path() / "pilot"
    encoder = engine.GeminiDense()
    client = engine.qdrant_client()
    variants = (engine.DEFAULT_VARIANT, "A", "B") if args.variant == "all" else (args.variant,)
    indexes = {}
    report = {"scope": "bounded_pilot", "data": "official_CUAD_v1",
              "contracts": list(selected), "synthetic_ocr": not bool(args.photo), "variants": {}, "questions": {}}
    pages = ([engine.ocr_page(path.read_bytes(), number) for number, path in enumerate(args.photo, 1)]
             if args.photo else verify_ocr(True))
    for variant in variants:
        manifest = engine.build_index(selected.values(), variant, excluded, state=state,
                                      client=client, encoder=encoder, batch_size=args.batch_size)
        index = engine.SearchIndex(manifest, state=state, client=client, encoder=encoder)
        indexes[variant] = index
        report["variants"][variant] = manifest
        if variant != engine.DEFAULT_VARIANT:
            continue
        for question in engine.QUESTIONS:
            status, own = engine.extract_evidence(pages, question)
            entry = {"own_status": status}
            for name, hybrid in (("dense", False), ("hybrid", True)):
                result = engine.search_cases(index, pages, question, hybrid)
                for case in result["cases"]:
                    for row in case["evidence"]:
                        check("CUAD 정본 인용", True, row["quote"] == case["contract"].text[row["start"]:row["end"]])
                entry[name] = {"contracts": [case["contract"].contract_id for case in result["cases"]],
                               "relaxed": result["relaxed"], "rerank_error": result["rerank_error"],
                               "retrieval": result["retrieval"]}
                if hybrid and args.llm:
                    answer = engine.explain(question, own, result["cases"])
                    entry["llm"] = {"status": answer["status"], "verified_claims": len(answer["claims"]),
                                    "rejected_claims": answer["rejected"]}
            report["questions"][question] = entry
            print(question, entry, flush=True)
        engine.atomic_json(state / "pilot.json", report)
    if len(indexes) == 3:
        eval_dir = state / "evaluation"
        engine.atomic_json(eval_dir / "inputs.json", cases)
        results = engine.compare_indexes(cases, indexes, eval_dir)
        reviews = read_json(eval_dir / "blind_review.json")
        score = engine.score_evaluation(cases, results, reviews, contracts=contracts)
        engine.atomic_json(eval_dir / "score.json", score)
        report["evaluation"] = {"questions": len(results), "blind_review_rows": len(reviews),
                                "decision": score["decision"]}
    engine.atomic_json(state / "pilot.json", report)
    print(f"CUAD 파일럿 {len(selected)}계약 · {state / 'pilot.json'}", flush=True)


def main():
    engine.read_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[
        "smoke", "corpus", "prepare", "clauses", "preflight", "benchmark", "status", "pilot", "build", "evaluate", "score", "phone"
    ])
    parser.add_argument("--cuad-root", default=os.getenv("CUAD_ROOT"))
    parser.add_argument("--group-overrides", type=Path)
    parser.add_argument("--eval-dir", type=Path, default=engine.evaluation_directory())
    parser.add_argument("--variant", choices=[*engine.VARIANTS, "all"], default=engine.DEFAULT_VARIANT)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--results-dir", type=Path, default=engine.evaluation_output_directory())
    parser.add_argument("--seed", type=int, default=20261112)
    parser.add_argument("--sample-count", type=int, default=32)
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--cache-only", action="store_true", help="기존 Gemini 캐시만 읽고 모든 외부 API 호출 차단")
    parser.add_argument("--real-model", action="store_true")
    parser.add_argument("--qdrant-server", action="store_true")
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--case-id")
    parser.add_argument("--photo", type=Path, action="append", default=[])
    parser.add_argument("--skip-inputs", type=Path, help="추가 평가에서 처음 평가한 입력 JSON")
    parser.add_argument("--repeat-scores", type=Path, help="채택 규칙에 사용할 추가 평가 score.json")
    args = parser.parse_args()
    if args.cache_only:
        os.environ["TRAPFINDER_GEMINI_CACHE_ONLY"] = "1"
        os.environ["HF_HUB_OFFLINE"] = "1"
        if args.llm or args.stage in {"build", "benchmark", "preflight", "pilot"}:
            parser.error("캐시 전용 검증에서는 색인 생성·모델 계수·LLM 단계를 실행하지 않습니다.")
        if args.stage == "evaluate" and args.results_dir.resolve() == engine.evaluation_output_directory().resolve():
            parser.error("기존 평가를 보존하도록 별도 --results-dir를 지정하세요.")
    engine.work_path().mkdir(parents=True, exist_ok=True)
    if args.stage == "status":
        from gemini_workflow import status
        status(engine)
        return
    if args.stage == "smoke":
        smoke(args)
        return
    inputs = args.eval_dir / "inputs.json"
    if args.stage in {"corpus", "prepare", "clauses", "preflight", "benchmark", "pilot", "build", "score", "phone"}:
        contracts = corpus(args)
    if args.stage == "corpus":
        return
    if args.stage == "prepare":
        if inputs.exists():
            engine.read_evaluation_inputs(inputs)
            print(f"기존 평가 입력 유지 · {inputs} · 새 표본은 별도 --eval-dir 사용")
            return
        skip = [case["contract_group_id"] for case in engine.read_evaluation_inputs(args.skip_inputs)] if args.skip_inputs else []
        cases = engine.export_evaluation_inputs(contracts, inputs, skip)
        print(f"고정 평가 입력 {len(cases)}건 · {inputs}")
        return
    if args.stage == "clauses":
        report = clause_score(contracts, inputs)
        engine.atomic_json(args.eval_dir / "clause_score.json", report)
        print(json.dumps(report["totals"], ensure_ascii=False))
        return
    if args.stage == "pilot":
        pilot(args, contracts, inputs)
        return
    if args.stage == "preflight":
        preflight(contracts, inputs)
        return
    if args.stage == "benchmark":
        benchmark(args, contracts, inputs)
        return
    if args.stage == "build":
        excluded = {case["contract_group_id"] for case in engine.read_evaluation_inputs(inputs)} if inputs.exists() else set()
        if args.skip_inputs:
            excluded.update(case["contract_group_id"] for case in engine.read_evaluation_inputs(args.skip_inputs))
        if args.variant == "all" and not inputs.exists():
            raise ValueError("A·B·C 색인 전 prepare 단계로 평가 입력을 고정하세요.")
        variants = engine.VARIANTS if args.variant == "all" else [args.variant]
        encoder = engine.GeminiDense()
        client = engine.qdrant_client()
        for variant in variants:
            manifest = engine.build_index(contracts, variant, excluded, batch_size=args.batch_size,
                                          encoder=encoder, client=client)
            print(manifest, flush=True)
            snapshot = client.create_snapshot(manifest["collection"], wait=True)
            engine.atomic_json(engine.work_path() / manifest["collection"] / "qdrant_snapshot.json",
                               {"manifest": manifest, "snapshot": snapshot.model_dump(mode="json")})
        return
    cases = engine.read_evaluation_inputs(inputs)
    if args.stage == "evaluate":
        encoder = engine.GeminiDense()
        indexes = {variant: engine.SearchIndex(engine.active_manifest(variant), encoder=encoder)
                   for variant in engine.VARIANTS}
        results = engine.compare_indexes(cases, indexes, args.results_dir)
        engine.atomic_json(args.results_dir / "api_usage.json", {"cache_only": encoder.cache_only, **encoder.stats})
        print(f"질문 {len(results)}건 검색 완료 · blind_review.json 검토 대기")
    elif args.stage == "score":
        repeat = read_json(args.repeat_scores) if args.repeat_scores else None
        if repeat and repeat["pending_candidate_visits"]:
            raise ValueError("추가 평가의 사람 검토를 먼저 완료하세요.")
        if repeat:
            groups = set(repeat.get("evaluation_group_ids", []))
            if not groups or groups.intersection(case["contract_group_id"] for case in cases):
                raise ValueError("추가 평가는 처음 평가와 다른 계약 그룹으로 수행해야 합니다.")
        report = engine.score_evaluation(cases, read_json(args.results_dir / "dense_results.json"),
                                         read_json(args.results_dir / "blind_review.json"),
                                         repeat["totals"] if repeat else None, contracts=contracts)
        engine.atomic_json(args.results_dir / "score.json", report)
        print(json.dumps({key: value for key, value in report.items() if key != "details"}, ensure_ascii=False))
    elif args.stage == "phone":
        if not args.case_id or not args.photo or args.variant == "all":
            raise ValueError("--case-id, --photo, 단일 --variant가 필요합니다.")
        case = next(row for row in cases if row["id"] == args.case_id)
        contract = next(row for row in contracts if row.contract_id == case["contract_id"])
        index = engine.SearchIndex(engine.active_manifest(args.variant))
        if case["contract_group_id"] not in index.manifest["excluded_groups"]:
            raise ValueError("평가 계약 그룹이 색인에 포함되어 있습니다.")
        report = engine.compare_phone(case, contract, args.photo, index)
        engine.atomic_json(args.results_dir / f"phone_{case['id']}.json", report)
        print(f"촬영본 {len(args.photo)}장 · {report['status']}")


if __name__ == "__main__" and "get_ipython" not in globals():
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except engine.GeminiAPIError as exc:
        print(json.dumps({"status":"api_stopped","error":exc.info},ensure_ascii=False),flush=True)
        raise SystemExit(2)
