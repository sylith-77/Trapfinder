"""Streamlit entry point. Shared OCR and retrieval logic lives in trapfinder.ipynb."""

import hashlib
import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType

PROJECT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def load_engine():
    path = PROJECT / "trapfinder.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    module = ModuleType("_trapfinder_notebook")
    module.__file__ = str(path)
    sys.modules[module.__name__] = module
    try:
        for cell in notebook["cells"]:
            if cell["cell_type"] == "code" and "runtime" in cell["metadata"].get("tags", []):
                code = "".join(cell["source"])
                exec(compile(code, f"{path}#{cell['id']}", "exec"), vars(module))
    except Exception:
        sys.modules.pop(module.__name__, None)
        raise
    return module


def upload_identity(files):
    return tuple((file.name, hashlib.sha256(file.getvalue()).hexdigest()) for file in files)


def reset_upload_state(state, identity):
    if identity == state.get("upload_identity"):
        return
    for key in list(state):
        if key in {"ocr_pages", "ocr_errors", "comparison", "excluded_input", "allow_user", "explanation_cache"} or key.startswith(
            ("ocr_edit_", "rotation_")
        ):
            del state[key]
    state["upload_identity"] = identity


def show_fields(st, fields):
    for key, value in fields.items():
        st.text(f"{key} · {value}")


def missing_renewal_fields(rows):
    available = {key for row in rows for key in row["fields"]}
    modes = {row["fields"].get("갱신 방식", "") for row in rows}
    fields = ["갱신 방식", "갱신 기간 문구", "거절 통지 기한 문구", "통지 방법 문구"]
    if "신청 통지 기한 문구" in available or any("선택" in mode or "조건부" in mode for mode in modes):
        fields.insert(3, "신청 통지 기한 문구")
    return [field for field in fields if field not in available]


def generate_comparison_explanations(engine, results, allow_user, cache):
    """Called only by the explicit generation button; rerenders never invoke the API."""
    for question, item in results.items():
        if not item['search']['cases']:
            item['explanation'] = {**engine.pending_explanation(question), 'status': '비교 사례 없음'}
            continue
        try:
            key = engine.explanation_cache_key(question, item['own'], item['search']['cases'], allow_user)
            if key in cache:
                item['explanation'] = {**cache[key], 'reused': True}
                continue
            answer = engine.explain(question, item['own'], item['search']['cases'], allow_user)
            item['explanation'] = answer
            if answer.get('summary'):
                cache[key] = answer
        except (OSError, ValueError, KeyError, TypeError) as exc:
            item['explanation'] = {**engine.pending_explanation(question),
                'status': f'비교 설명 확인 실패 ({type(exc).__name__})'}


def show_explanation(st, explanation):
    if explanation.get('summary'):
        st.subheader('한국어 비교 설명')
        st.text(explanation['summary'])
        st.caption(explanation['status'] + (' · 기존 생성 결과 재사용' if explanation.get('reused') else ''))
        for warning in explanation.get('warnings', []):
            source_label = '내 계약' if warning['source_id'] == 'USER' else 'CUAD 비교 사례 ' + warning['source_id']
            st.caption(source_label + ' · 기존 근거 판정에서 유지한 확인 사항')
            st.warning(warning['message'])
        with st.expander('설명의 양쪽 근거 확인'):
            for ref in explanation.get('references', []):
                label = '내 계약' if ref['role'] == 'user' else 'CUAD ' + ref['contract_id']
                fact_ids = ', '.join(f['id'] for f in explanation.get('facts', []) if f['ref'] == ref['id'])
                st.caption(ref['id'] + (' / ' + fact_ids if fact_ids else '') + ' · ' + label + ' · ' + ref['evidence_id'])
                if ref.get('pdf_page'):
                    st.caption(f"PDF {ref['pdf_page']}페이지 · 원문 문자 {ref['start']}–{ref['end']}")
                elif ref.get('page'):
                    st.caption(f"업로드 {ref['page']}페이지 · 문자 {ref['start']}–{ref['end']}")
                show_fields(st, ref['fields'])
                st.text(ref['quote'])
    elif explanation['status'] not in {'미설정', '비교 사례 없음', '생성 대기'}:
        st.warning(explanation['status'] + ' · 추출값과 검색 근거는 아래에서 계속 확인할 수 있습니다.')
        # Retain display compatibility for previously saved, verified legacy claims.
        for claim in explanation.get('claims', []):
            st.text(claim['text'])
            st.caption(' · '.join(value for value in (claim['user_ref'], claim['case_ref']) if value))


def show_results(st, engine, results):
    order = [question for question in ('renewal', 'law') if question in results]
    tabs = st.tabs([{'renewal': '자동 갱신', 'law': '준거법'}[question] for question in order])
    for tab, question in zip(tabs, order, strict=True):
        item = results[question]
        with tab:
            st.markdown(f"**{engine.QUESTIONS[question]}**")
            show_explanation(st, item['explanation'])
            st.subheader("내 계약서에서 확인한 내용")
            st.info(item["status"])
            if question == "renewal":
                for field in missing_renewal_fields(item["own"]):
                    st.caption(f"{field} · 제공 사진에서 미확인")
            for row in item["own"]:
                show_fields(st, row["fields"])
                st.caption(f"업로드 {row['page']}페이지 · {row['text_version']} · {row['id']}")
                st.text(row["quote"])

            st.subheader("CUAD 비교 사례")
            st.caption("조항 문구를 비교하는 참고 사례입니다. 계약 종류가 달라도 참고할 수 있으며 같은 거래 조건을 권장하는 의미는 아닙니다.")
            if item.get("search_error"):
                st.error(f"CUAD 검색 실패 ({item['search_error']}). Qdrant와 활성 색인을 확인하세요.")
            elif not item["search"]["cases"]:
                st.warning("검색 후보에서 근거가 확인된 CUAD 비교 사례가 없습니다.")
            else:
                if item["search"]["relaxed"]:
                    st.caption("비교 사례가 부족해 계약 유형 조건을 완화했습니다.")
                if item["search"]["rerank_error"]:
                    st.warning(f"재순위화 실패 ({item['search']['rerank_error']}). RRF 결과를 표시합니다.")
                if item["search"]["excluded"]:
                    st.caption("동일 계약 후보 그룹을 제외했습니다.")
                for rank, case in enumerate(item["search"]["cases"], 1):
                    contract = case["contract"]
                    with st.expander(f"{rank}. {contract.title}", expanded=rank == 1):
                        st.text(f"{contract.contract_id} · 유형 {contract.contract_type}")
                        st.caption(contract.source_ref)
                        st.info(case.get("display_status", "일부 정보 확인 필요"))
                        st.caption(case.get("comparison_status", "참고 사례 · 원문 검토 필요"))
                        for warning in case.get("warnings", []):
                            st.warning(warning)
                        for row in case["evidence"]:
                            show_fields(st, row["fields"])
                            location = f"원문 문자 {row['start']}–{row['end']} · {row['id']}"
                            if row["pdf_page"] is not None:
                                location = f"PDF {row['pdf_page']}페이지 · " + location
                            # Recheck the quote so saved comparisons also discard inherited chunk headings.
                            title = engine.evidence_display_title(row)
                            if title:
                                location = "근거 제목: " + title + " · " + location
                            st.caption(location)
                            st.text(row["quote"])
                        with st.popover("정본 미리보기"):
                            st.text(case["summary"])
            st.subheader("사람이 원문에서 확인할 질문")
            for check in item['explanation']["checks"]:
                st.write(f"- {check}")


def main():
    import streamlit as st

    st.set_page_config(page_title="Trapfinder · 영문 계약서 비교", page_icon="📄", layout="wide")
    engine = load_engine()
    engine.read_env(PROJECT)

    @st.cache_resource(max_entries=2, show_spinner=False)
    def get_index(manifest_json, state, qdrant_url):
        return engine.SearchIndex(json.loads(manifest_json), state=state)

    st.title("Trapfinder")
    st.write("영문 계약서 사진에서 자동 갱신과 준거법을 확인하고 공개 CUAD 계약서의 영문 근거와 비교합니다.")
    variant = os.getenv("TRAPFINDER_VARIANT", engine.DEFAULT_VARIANT).upper()
    hybrid = os.getenv("TRAPFINDER_SEARCH", "dense").lower() == "hybrid"
    st.caption(f"청킹 {variant} · {'하이브리드' if hybrid else 'dense'} 검색")
    files = st.file_uploader(
        "같은 계약의 사진을 페이지 순서대로 올려 주세요", type=["jpg", "jpeg", "png"],
        accept_multiple_files=True,
    )
    state = st.session_state
    reset_upload_state(state, upload_identity(files))
    if not files:
        return
    if len(files) > 12:
        st.warning("한 번에 사진을 최대 12장 올릴 수 있습니다.")
        return
    rotations = []
    with st.expander("사진과 페이지 순서", expanded=True):
        for index, upload in enumerate(files, 1):
            try:
                st.image(upload.getvalue(), caption=f"{index}페이지 · {upload.name}", width=400)
            except (OSError, ValueError):
                st.warning(f"{index}페이지 이미지 미리보기를 만들 수 없습니다.")
            rotations.append(st.number_input(
                f"{index}페이지 회전·기울기 보정 (반시계 °)", min_value=-180, max_value=180, value=0,
                step=1, key=f"rotation_{index}",
            ))
    if st.button("영문 OCR 실행", type="primary"):
        state.pop("comparison", None)
        state.ocr_pages, state.ocr_errors = [], {}
        with st.spinner("Tesseract로 사진의 영문을 읽는 중입니다."):
            for number, (upload, angle) in enumerate(zip(files, rotations, strict=True), 1):
                state.pop(f"ocr_edit_{number}", None)
                try:
                    page = engine.ocr_page(upload.getvalue(), number, angle)
                    state.ocr_pages.append(page)
                    if not page.original.strip():
                        state.ocr_errors[number] = "읽은 글자가 없습니다."
                except (OSError, ValueError, engine.subprocess.SubprocessError) as exc:
                    state.ocr_errors[number] = f"OCR 실패 ({type(exc).__name__}). Tesseract와 영문 데이터를 확인하세요."

    for number, error in state.get("ocr_errors", {}).items():
        st.error(f"{number}페이지 · {error}")
    if not state.get("ocr_pages"):
        return
    pages = []
    with st.expander("OCR 원문과 교정본", expanded=True):
        for page in state.ocr_pages:
            with st.expander(f"{page.number}페이지 OCR 원문"):
                st.text(page.original or "읽은 글자가 없습니다.")
                if page.words:
                    st.caption("좌표는 회전과 크기 보정을 적용한 이미지 기준입니다.")
                    st.json(page.words, expanded=False)
            edited = st.text_area(f"{page.number}페이지 교정본", page.original, key=f"ocr_edit_{page.number}")
            pages.append(engine.OCRPage(page.number, page.original, edited, page.words))
    excluded_input = st.text_input("제외할 CUAD 계약 그룹 ID (선택, 쉼표로 구분)", key="excluded_input")
    exclude = {value.strip() for value in excluded_input.split(",") if value.strip()}
    allow_user = False
    if engine.llm_endpoint() and os.getenv("TRAPFINDER_LLM_USER_EVIDENCE") == "1":
        allow_user = st.checkbox("검증된 갱신·준거법 값과 필요한 인용문을 외부 생성 API로 보내 비교 설명 만들기 허용", key="allow_user")
    comparison_id = (tuple((page.number, engine.digest(page.text)) for page in pages),
                     tuple(sorted(exclude)), variant, hybrid)

    if st.button("자동 갱신·준거법 비교", disabled=not any(page.text.strip() for page in pages)):
        results = {}
        with st.spinner("두 질문의 원문 근거와 CUAD 사례를 확인하는 중입니다."):
            search_error, index = None, None
            try:
                manifest = engine.active_manifest(variant)
                index = get_index(json.dumps(manifest), str(engine.work_path().resolve()), os.getenv("QDRANT_URL"))
            except Exception as exc:
                search_error = type(exc).__name__
            for question in engine.QUESTIONS:
                status, evidence = engine.extract_evidence(pages, question)
                search, error = {"cases": []}, search_error
                if index is not None:
                    try:
                        search = engine.search_cases(index, pages, question, hybrid=hybrid, excluded=exclude)
                    except Exception as exc:
                        error = type(exc).__name__
                results[question] = {"status": status, "own": evidence, "search": search, "search_error": error,
                                     "explanation": engine.pending_explanation(question)}
        state.comparison = (comparison_id, results)

    saved = state.get("comparison")
    if saved and saved[0] == comparison_id:
        if st.button('한국어 비교 설명 생성', disabled=not (engine.llm_endpoint() and allow_user)):
            with st.spinner('확인된 근거를 바탕으로 짧은 비교 설명을 만드는 중입니다.'):
                cache = state.setdefault('explanation_cache', {})
                generate_comparison_explanations(engine, saved[1], allow_user, cache)
        if not allow_user:
            st.caption('비교 설명은 위의 근거 전송 동의 후 생성할 수 있습니다. 추출·검색 결과는 동의 없이도 확인할 수 있습니다.')
        show_results(st, engine, saved[1])


if __name__ == "__main__":
    main()
