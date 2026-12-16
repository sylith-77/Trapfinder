"""비교 사례 검색·계약 그룹 제외·근거 후처리입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .clauses import evidence_presentation, extract_evidence
from .config import CASE_LIMIT, CONTRACT_TYPES, DENSE_LIMIT, QUERIES, RERANK_LIMIT, model_device, resolve_project_path, work_path
from .embedding import GeminiDense, service_encoder, validate_embedding_manifest
from .indexing import load_lexical_base, pdf_text_pages, prepare_collection, qdrant_client
from .models import Contract, OCRPage, SearchScope
from .text_utils import SENTENCE_END, contract_type, digest, normalize, sample_hashes, section_at, sentences, union_ranges, word_key
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import json
import os
import re

def same_groups(pages, contracts):
    text = '\n\n'.join((page.text for page in pages))
    uploaded = set(sample_hashes(text, 9, 4096))
    if not uploaded:
        return set()
    matches = {key: len(uploaded.intersection(contract.anchors)) for key, contract in contracts.items()}
    if not matches:
        return set()
    best = max(matches.values())
    if best < 4:
        return set()
    return {contracts[key].contract_group_id for key, count in matches.items() if count >= max(4, best * 0.75)}

def rewrite(question, kind, hybrid):
    variants = QUERIES[question] if hybrid else QUERIES[question][:1]
    context = f' in a {kind} agreement' if kind in CONTRACT_TYPES else ''
    return list(dict.fromkeys((query + context for query in variants)))

def auto_scope(query, observed_type, excluded, present_types):
    from llama_index.core import VectorStoreIndex
    from llama_index.core.embeddings import MockEmbedding
    from llama_index.core.llms import MockLLM
    from llama_index.core.retrievers import VectorIndexAutoRetriever
    from llama_index.core.schema import QueryBundle
    from llama_index.core.vector_stores.types import FilterOperator, MetadataInfo, VectorStoreInfo
    allowed = set(CONTRACT_TYPES).intersection(present_types)

    class ContractTypePlanner(MockLLM):

        def predict(self, prompt, **kwargs):
            filters = [{'key': 'contract_type', 'value': observed_type, 'operator': '=='}] if observed_type in allowed else []
            return json.dumps({'query': query, 'top_k': DENSE_LIMIT, 'filters': filters})
    retriever = VectorIndexAutoRetriever(index=VectorStoreIndex([], embed_model=MockEmbedding(embed_dim=1)), vector_store_info=VectorStoreInfo(content_info='Commercial contract chunks', metadata_info=[MetadataInfo(name='contract_type', type='str', description=', '.join(sorted(allowed)))]), llm=ContractTypePlanner(), similarity_top_k=DENSE_LIMIT, max_top_k=DENSE_LIMIT)
    spec = retriever.generate_retrieval_spec(QueryBundle(query))
    accepted = [entry.value for entry in spec.filters if entry.key == 'contract_type' and entry.operator == FilterOperator.EQ and (entry.value in allowed) and (entry.value == observed_type)]
    return SearchScope(accepted[0] if accepted else None, frozenset(excluded))

def fuse_rrf(rankings, limit=RERANK_LIMIT):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, key in enumerate(dict.fromkeys((key for key, score in ranking)), 1):
            scores[key] += 1 / (60 + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]

class ClauseRetriever:
    """기존 벡터 검색·그룹 제외·원문 근거 후처리를 연결하는 검색기입니다."""

    def __init__(self, manifest, *, state=None, client=None, encoder=None):
        if encoder is None or isinstance(encoder, GeminiDense):
            validate_embedding_manifest(manifest)
        self.manifest = manifest
        self.collection = manifest['collection']
        snapshot = Path(state or work_path()) / self.collection / 'catalog.json'
        self.catalog_path = snapshot
        catalog = json.loads(snapshot.read_text(encoding='utf-8'))
        if catalog['manifest'] != manifest:
            raise ValueError('활성 색인과 로컬 원문 스냅샷의 버전이 다릅니다.')
        self.contracts = {row['contract_id']: Contract(**row) for row in catalog['contracts']}
        self.chunks = {row['chunk_id']: row for row in catalog['chunks']}
        if any((digest(row.text) != row.source_text_version for row in self.contracts.values())):
            raise ValueError('CUAD 정본의 해시가 저장한 버전과 다릅니다.')
        self.types = {row.contract_type for row in self.contracts.values()}
        self.client = client if client is not None else qdrant_client()
        prepare_collection(self.client, self.collection)
        if self.client.count(self.collection, exact=True).count != len(self.chunks):
            raise ValueError('Qdrant의 청크 수가 로컬 색인과 다릅니다.')
        self.encoder = encoder if encoder is not None else service_encoder()
        self.lexical_base = lru_cache(maxsize=1)(lambda: load_lexical_base(self.chunks.values(), snapshot.parent))
        self.lexical_retriever = lru_cache(maxsize=4)(self._make_lexical)

    def dense(self, query, scope, *, exact=False):
        from qdrant_client import models
        query_encoder = getattr(self.encoder, 'encode_query', self.encoder.encode)
        vectors, _ = query_encoder([query])
        response = self.client.query_points(self.collection, query=vectors[0], query_filter=scope.qdrant(), search_params=models.SearchParams(exact=exact), limit=DENSE_LIMIT, with_payload=False)
        results = [(str(point.id), float(point.score)) for point in response.points]
        if any((not scope.contains(self.chunks[key]) for key, score in results)):
            raise RuntimeError('Qdrant 필터 결과가 공통 조건과 일치하지 않습니다.')
        return sorted(results, key=lambda item: (-item[1], item[0]))

    def _make_lexical(self, scope):
        from llama_index.retrievers.bm25 import BM25Retriever
        base = self.lexical_base()
        mask = [int(scope.contains(self.chunks[row['node_id']])) for row in base.corpus]
        eligible = sum(mask)
        if eligible == 0:
            return None
        return BM25Retriever(existing_bm25=base.bm25, corpus_weight_mask=mask, similarity_top_k=min(DENSE_LIMIT, eligible))

    def lexical(self, query, scope):
        retriever = self.lexical_retriever(scope)
        if retriever is None:
            return []
        hits = [(row.node.node_id, float(row.score)) for row in retriever.retrieve(query) if row.score and row.score > 0]
        if any((not scope.contains(self.chunks[key]) for key, score in hits)):
            raise RuntimeError('BM25 필터 결과가 공통 조건과 일치하지 않습니다.')
        return sorted(hits, key=lambda item: (-item[1], item[0]))

    def search(self, pages, question, hybrid=False, excluded=()):
        index = self
        kind = contract_type('\n'.join((page.text for page in pages)))
        excluded = set(excluded) | same_groups(pages, index.contracts)
        queries = rewrite(question, kind, hybrid)
        scope = auto_scope(queries[0], kind, excluded, index.types) if hybrid else SearchScope(excluded=frozenset(excluded))

        def search(active_scope):
            rankings = []
            for query in queries:
                rankings.append(index.dense(query, active_scope))
                if hybrid:
                    rankings.append(index.lexical(query, active_scope))
            ranked = fuse_rrf(rankings) if hybrid else rankings[0]
            rerank_error = None
            if hybrid and os.getenv('TRAPFINDER_RERANK_MODEL'):
                try:
                    ranked = rerank(queries[0], ranked, index.chunks)
                except (RuntimeError, OSError, ValueError) as exc:
                    rerank_error = type(exc).__name__
            checks = []
            cases = select_cases(index, ranked, question, hybrid, checks=checks)
            return (cases, rerank_error, {'ranked_chunk_ids': [key for key, _ in ranked], 'extraction_checks': checks})
        cases, rerank_error, trace = search(scope)
        retrieval = [trace]
        relaxed = bool(scope.contract_type and len(cases) < CASE_LIMIT)
        if relaxed:
            cases, relaxed_error, trace = search(SearchScope(excluded=scope.excluded))
            rerank_error = rerank_error or relaxed_error
            retrieval.append(trace)
        return {'cases': cases, 'relaxed': relaxed, 'kind': kind, 'excluded': sorted(excluded), 'rerank_error': rerank_error, 'retrieval': retrieval}

@lru_cache(maxsize=1)
def rerank_model(model_name, revision):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_name, revision=revision, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(model_name, revision=revision, trust_remote_code=False).eval().to(model_device())
    return (model, tokenizer)

def rerank(query, ranked, chunks):
    model_name = os.getenv('TRAPFINDER_RERANK_MODEL')
    if not model_name or not ranked:
        return ranked
    import torch
    revision = os.getenv('TRAPFINDER_RERANK_REVISION', 'main')
    model, tokenizer = rerank_model(model_name, revision)
    scores = []
    for start in range(0, len(ranked), 8):
        batch = ranked[start:start + 8]
        inputs = tokenizer([query] * len(batch), [chunks[key]['body'] for key, score in batch], padding=True, truncation='only_second', max_length=model.config.max_position_embeddings, return_tensors='pt')
        with torch.inference_mode():
            logits = model(**inputs.to(model.device)).logits
        if logits.shape != (len(batch), 1):
            raise ValueError('단일 관련도 점수를 출력하는 재순위화 모델이 필요합니다.')
        scores.extend(((key, float(score)) for (key, _), score in zip(batch, logits[:, 0].tolist(), strict=True)))
    return sorted(scores, key=lambda item: (-item[1], item[0]))

def ranked_groups(index, hits):
    groups = {}
    for key, score in hits:
        group = index.chunks[key]['contract_group_id']
        groups.setdefault(group, []).append((key, score))
    return sorted(groups.items(), key=lambda item: (-item[1][0][1], item[0]))

def restore_chunk(contract, row):
    start, end = (row['char_start'], row['char_end'])
    if not 0 <= start < end <= len(contract.text):
        raise ValueError(f'잘못된 CUAD 인용 범위: {row['chunk_id']}')
    original = contract.text[start:end]
    if contract.source_text_version != row['source_text_version'] or normalize(original)[0] != row['body']:
        raise ValueError(f'CUAD 원문 인용 불일치: {row['chunk_id']}')
    return original

def verified_pdf_page(contract, quote):
    root = os.getenv('CUAD_ROOT')
    if not root or not contract.pdf_ref:
        return None
    key = word_key(quote)
    if len(key.split()) < 8:
        return None
    pages = pdf_text_pages(resolve_project_path(root) / contract.pdf_ref)
    matches = [i for i, text in enumerate(pages, 1) if f' {key} ' in f' {text} ']
    return matches[0] if len(matches) == 1 else None
LAW_EVIDENCE_TITLE = re.compile('\\b(?P<title>(?:Governing|Applicable|Controlling)\\s+Law(?:\\s+and\\s+(?:Venue|Jurisdiction|Arbitration))?|Choice\\s+of\\s+Law)\\s*[.:]', re.I)

def law_evidence_title(quote, anchor):
    """Return a title connected to this law anchor inside the retrieved quote only."""
    if not 0 <= anchor <= len(quote):
        return None
    prefix = quote[:anchor]
    matches = list(LAW_EVIDENCE_TITLE.finditer(prefix))
    if not matches:
        return None
    heading = matches[-1]
    between = normalize(prefix[heading.end():])[0]
    if len(between) > 400 or SENTENCE_END.search(between):
        return None
    return normalize(heading['title'])[0]

def evidence_display_title(row):
    if row['kind'] != 'law':
        return row.get('section')
    try:
        anchor = int(row['id'].rsplit(':', 1)[-1]) - row['start']
    except (KeyError, ValueError, TypeError):
        return None
    return law_evidence_title(row['quote'], anchor)

def case_evidence(index, contract_id, chunk_ids, question, *, compress):
    contract = index.contracts[contract_id]
    rows = [index.chunks[key] for key in chunk_ids]
    for row in rows:
        if row['contract_id'] != contract_id:
            raise ValueError('서로 다른 계약의 청크를 합칠 수 없습니다.')
        restore_chunk(contract, row)
    ranges = union_ranges(((row['char_start'], row['char_end']) for row in rows))
    _, evidence = extract_evidence([OCRPage(number, contract.text[start:end], contract.text[start:end]) for number, (start, end) in enumerate(ranges, 1)], question)
    snippets = []
    for row in evidence:
        region_start, region_end = ranges[row['page'] - 1]
        anchor = region_start + row['anchor']
        start, end = (region_start + row['start'], region_start + row['end'])
        if compress:
            context = contract.text[region_start:region_end]
            units = list(sentences(context))
            indexes = [idx for idx, (left, right) in enumerate(units) if left < row['end'] and row['start'] < right]
            if indexes:
                start = region_start + units[max(0, indexes[0] - 1)][0]
                end = region_start + units[min(len(units) - 1, indexes[-1] + 1)][1]
        else:
            start, end = (region_start, region_end)
        snippets.append({'id': f'C:{contract_id}:{start}-{end}:{row['kind']}:{anchor}', 'start': start, 'end': end, 'quote': contract.text[start:end], 'kind': row['kind'], 'fields': row['fields'], 'section': law_evidence_title(contract.text[start:end], anchor - start) if question == 'law' else section_at(contract.text, start), 'chunk_section_titles': list(dict.fromkeys((part['section_title'] for part in rows if part.get('section_title') and part['char_start'] < end and (start < part['char_end'])))), 'pdf_page': verified_pdf_page(contract, contract.text[start:end]), 'chunk_ids': [part['chunk_id'] for part in rows if part['char_start'] < end and start < part['char_end']]})
    return list({snippet['id']: snippet for snippet in snippets}.values())

def select_cases(index, hits, question, hybrid, *, checks=None):
    cases = []
    for group, group_hits in ranked_groups(index, hits):
        by_contract = defaultdict(list)
        for key, score in group_hits:
            by_contract[index.chunks[key]['contract_id']].append(key)
        for contract_id, chunk_ids in by_contract.items():
            evidence = case_evidence(index, contract_id, chunk_ids, question, compress=hybrid)
            has_evidence = any((row['kind'] == question for row in evidence))
            if checks is not None:
                checks.append({'contract_id': contract_id, 'chunk_ids': chunk_ids, 'has_question_evidence': has_evidence, **evidence_presentation(question, evidence)})
            if has_evidence:
                contract = index.contracts[contract_id]
                cases.append({'group': group, 'contract': contract, 'evidence': evidence, 'summary': index.chunks[chunk_ids[0]]['summary'], **evidence_presentation(question, evidence)})
                break
        if len(cases) == CASE_LIMIT:
            break
    return cases
SearchIndex = ClauseRetriever
search_cases = ClauseRetriever.search
