"""CUAD 매핑·문장 청킹·색인 관리입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .config import DEFAULT_VARIANT, DENSE_LIMIT, DIMENSION, EMBED_MODEL, EMBED_REVISION, LABELS, OVERLAP, SCHEMA, VARIANTS, resolve_project_path, work_path
from .embedding import GeminiAPIError, GeminiDense, embedding_metadata, validate_embedding_manifest
from .models import Contract
from .text_utils import SECTION_HEADER, atomic_json, contract_type, digest, name_key, normalize, sample_hashes, section_at, sentences, word_key
from collections import Counter
from collections import defaultdict
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import os
import re
import time
import uuid

def unique_index(items, key):
    lookup = defaultdict(list)
    for item in items:
        lookup[key(item)].append(item)
    return lookup

def answer_ranges(record, issues):
    contexts, cursor, labels = ([], 0, [])
    for paragraph in record['paragraphs']:
        context = paragraph['context']
        contexts.append(context)
        for qa in paragraph['qas']:
            label = re.sub('^.*?related to\\s+["“](.*?)["”].*$', '\\1', qa['question'], flags=re.I)
            if label not in set(sum(LABELS.values(), ())):
                qid = str(qa.get('id', ''))
                label = next((item for item in sum(LABELS.values(), ()) if qid.endswith('__' + item)), None)
            if label is None or label not in sum(LABELS.values(), ()):
                continue
            for answer in qa.get('answers', []):
                start, quote = (answer['answer_start'], answer['text'])
                if quote.strip() and start >= 0 and (context[start:start + len(quote)] == quote):
                    labels.append([label, cursor + start, cursor + start + len(quote)])
                elif quote.strip():
                    issues.append({'title': record['title'], 'source': 'JSON', 'issue': 'answer_offset', 'label': label, 'offset': start})
        cursor += len(context) + 2
    return ('\n\n'.join(contexts), sorted(set(map(tuple, labels)), key=lambda row: (row[1], row[2], row[0])))

def assign_groups(contracts, overrides=None):
    by_id = {contract.contract_id: contract for contract in contracts}
    parent = {key: key for key in by_id}

    def root(key):
        while parent[key] != key:
            key = parent[key]
        return key

    def join(a, b):
        left, right = sorted((root(a), root(b)))
        parent[right] = left
    hashes, counts = ({}, defaultdict(Counter))
    by_signature = defaultdict(list)
    for contract in contracts:
        key = contract.contract_id
        signature = set(contract.signature)
        hashes[key] = signature
        for fingerprint in signature:
            for previous in by_signature[fingerprint]:
                counts[key][previous] += 1
            by_signature[fingerprint].append(key)
        for previous, shared in counts.pop(key, {}).items():
            if shared >= 20 and shared / len(signature | hashes[previous]) >= 0.8 and (min(len(contract.text), len(by_id[previous].text)) / max(len(contract.text), len(by_id[previous].text)) >= 0.75):
                join(key, previous)
    by_body = {}
    for contract in contracts:
        key = digest(word_key(contract.text))
        join(contract.contract_id, by_body.setdefault(key, contract.contract_id))
    for group in overrides or []:
        if len(group) < 2 or any((key not in by_id for key in group)):
            raise ValueError(f'그룹 매핑에서 알 수 없는 계약 ID: {group}')
        for key in group[1:]:
            join(group[0], key)
    for contract in contracts:
        contract.contract_group_id = root(contract.contract_id)

@lru_cache(maxsize=16)
def pdf_text_pages(path):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    path = Path(path).resolve()
    if os.name == 'nt' and (not str(path).startswith('\\\\?\\')):
        path = Path('\\\\?\\' + str(path))
    try:
        return tuple((word_key(page.extract_text() or '') for page in PdfReader(path).pages))
    except (OSError, PdfReadError, ValueError):
        return ()

def confirm_pdf(candidate, canonical):
    words = canonical.split()
    if len(words) < 90:
        return False
    full = ' '.join(pdf_text_pages(candidate))
    anchors = {' '.join(words[index:index + 30]) for index in range(0, len(words) - 29, 97)}
    return sum((anchor in full for anchor in anchors)) >= 2
KEY_TERMS = re.compile('\\b(?:governing law|laws of|conflicts? of law|automatic(?:ally)?|non[- ]renewal|renewal term|renew|expiration|written notice|certified mail)\\b', re.I)

def qdrant_client():
    from qdrant_client import QdrantClient
    return QdrantClient(url=os.getenv('QDRANT_URL', 'http://127.0.0.1:6333'), timeout=30)

def prepare_collection(client, collection):
    from qdrant_client import models
    from qdrant_client.http.exceptions import UnexpectedResponse
    if not client.collection_exists(collection):
        try:
            client.create_collection(collection, vectors_config=models.VectorParams(size=DIMENSION, distance=models.Distance.COSINE))
        except UnexpectedResponse as exc:
            if exc.status_code != 409 or not client.collection_exists(collection):
                raise
    vector_config = client.get_collection(collection).config.params.vectors
    if vector_config.size != DIMENSION or vector_config.distance != models.Distance.COSINE:
        raise ValueError(f'Qdrant 컬렉션 벡터 설정 불일치: {collection}')

def index_identity(contracts, variant, excluded, model_versions):
    return digest(json.dumps({'schema': SCHEMA, 'variant': variant, 'size': VARIANTS[variant], 'overlap': OVERLAP, 'embedding': model_versions, 'exclude': sorted(excluded), 'contracts': [(row.contract_id, row.contract_group_id, row.source_text_version, row.labels, row.contract_type, row.source_ref, row.pdf_ref, row.txt_ref) for row in contracts]}, ensure_ascii=False, sort_keys=True))[:24]

def active_manifest(variant, state=None):
    manifest = json.loads((Path(state or work_path()) / f'active_{variant}.json').read_text(encoding='utf-8'))
    validate_embedding_manifest(manifest)
    return manifest

def load_lexical_base(chunks, snapshot):
    from llama_index.core.schema import TextNode
    from llama_index.retrievers.bm25 import BM25Retriever
    destination = snapshot / 'bm25'
    if (destination / 'retriever.json').is_file():
        return BM25Retriever.from_persist_dir(str(destination))
    nodes = [TextNode(id_=row['chunk_id'], text=row['body'] + '\n' + ' '.join(row['keywords'])) for row in chunks]
    retriever = BM25Retriever.from_defaults(nodes=nodes, similarity_top_k=min(DENSE_LIMIT, len(nodes)))
    with TemporaryDirectory(dir=snapshot) as staging:
        files = Path(staging) / 'bm25'
        retriever.persist(str(files))
        try:
            files.rename(destination)
        except OSError:
            if not (destination / 'retriever.json').is_file():
                raise
    retriever.bm25.corpus = retriever.corpus
    return retriever

class CUADIndexer:
    """CUAD 원문 연결, 문장/토큰 청킹, 버전별 Qdrant 색인을 담당합니다."""

    @staticmethod
    def load(root, group_overrides=None):
        root = resolve_project_path(root)
        if os.name == 'nt' and (not str(root).startswith('\\\\?\\')):
            root = Path('\\\\?\\' + str(root))
        jsons = sorted(root.rglob('CUAD_v1.json'))
        masters = sorted(root.rglob('master_clauses.csv'))
        if len(jsons) != 1 or len(masters) != 1:
            raise FileNotFoundError('CUAD_ROOT 아래에 CUAD_v1.json과 master_clauses.csv가 각각 한 개 있어야 합니다.')
        records = json.loads(jsons[0].read_text(encoding='utf-8-sig'))['data']
        with masters[0].open(encoding='utf-8-sig', newline='') as source:
            table = csv.DictReader(source)
            name_column = next((name for name in table.fieldnames if name_key(name) == 'filename'), None)
            if not name_column:
                raise ValueError('master_clauses.csv에서 Filename 열을 찾을 수 없습니다.')
            csv_map = unique_index(list(table), lambda row: name_key(row[name_column]))

        def assets(extension):
            paths = sorted((path for path in root.rglob('*') if path.suffix.casefold() == f'.{extension}' and path.is_file()))
            return unique_index(paths, lambda path: name_key(path.name))
        txt_map, pdf_map = (assets('txt'), assets('pdf'))
        json_map = unique_index(records, lambda record: name_key(record['title']))
        contracts, mappings, issues = ([], [], [])
        for key, matches in sorted(json_map.items()):
            if len(matches) != 1:
                issues.append({'title': [row['title'] for row in matches], 'source': 'JSON', 'issue': 'ambiguous_name'})
                continue
            record = matches[0]
            row = {'title': record['title'], 'contract_id': 'cuad-' + digest(key)[:20]}
            candidates = {'csv': csv_map.get(key, []), 'txt': txt_map.get(key, []), 'pdf': pdf_map.get(key, [])}
            for kind, possible in candidates.items():
                if kind == 'pdf' and (not possible):
                    continue
                if len(possible) != 1:
                    issues.append({'title': record['title'], 'source': kind, 'issue': 'ambiguous_name' if possible else 'unmatched'})
            if len(candidates['txt']) != 1:
                row['status'] = 'unverified_txt'
                mappings.append(row)
                continue
            txt = candidates['txt'][0]
            body, labels = answer_ranges(record, issues)
            txt_body = txt.read_text(encoding='utf-8-sig', errors='replace')
            plain, other = (word_key(body), word_key(txt_body))
            if plain != other:
                row['status'] = 'txt_content_mismatch'
                issues.append({'title': record['title'], 'source': 'TXT', 'issue': 'content_mismatch'})
                mappings.append(row)
                continue
            row['txt'] = txt.relative_to(root).as_posix()
            pdf_matches = candidates['pdf']
            if not pdf_matches:
                similar = [path for name, paths in pdf_map.items() if name.startswith(key) for path in paths]
                pdf_matches = [path for path in similar if confirm_pdf(path, plain)] if len(similar) == 1 else []
                if not pdf_matches:
                    issues.append({'title': record['title'], 'source': 'pdf', 'issue': 'unmatched'})
            row['pdf'] = pdf_matches[0].relative_to(root).as_posix() if len(pdf_matches) == 1 else None
            row['csv'] = candidates['csv'][0][name_column] if len(candidates['csv']) == 1 else None
            row['labels'] = {label: sum((item[0] == label for item in labels)) or '라벨 미확인' for label in sum(LABELS.values(), ())}
            row['status'] = 'verified_json_txt'
            mappings.append(row)
            kind = contract_type(record['title'].replace('-', ' ')) or 'unknown'
            if kind == 'unknown':
                kind = contract_type(body)
            contracts.append(Contract(row['contract_id'], record['title'], kind, f'{jsons[0].relative_to(root).as_posix()}#{record['title']}', digest(body), body, labels, row['pdf'], row['txt'], signature=sample_hashes(body, 5, 192), anchors=sample_hashes(body, 9, 1024)))
        assign_groups(contracts, group_overrides)
        groups = {contract.contract_id: contract.contract_group_id for contract in contracts}
        for row in mappings:
            row['contract_group_id'] = groups.get(row['contract_id'])
        return (contracts, {'json_records': len(records), 'usable_contracts': len(contracts), 'mappings': mappings, 'issues': issues})

    @staticmethod
    def chunk(text, tokenizer, limit):
        normalized, offsets = normalize(text)
        if not normalized:
            return

        @lru_cache(maxsize=65536)
        def token_count(start, end):
            return len(tokenizer(normalized[start:end], add_special_tokens=False, verbose=False)['input_ids'])
        units = []
        for original_start, original_end in sentences(text):
            from bisect import bisect_left
            start, end = (bisect_left(offsets, original_start), bisect_left(offsets, original_end))
            if start >= end:
                continue
            while token_count(start, end) > limit:
                encoded = tokenizer(normalized[start:end], add_special_tokens=False, return_offsets_mapping=True, verbose=False)
                cut = start + encoded['offset_mapping'][limit][0]
                while cut > start and token_count(start, cut) > limit:
                    cut -= 1
                if cut <= start:
                    raise ValueError('토크나이저 위치로 긴 문장을 나눌 수 없습니다.')
                units.append((start, cut))
                start = cut
            if start < end:
                units.append((start, end))
        index, previous_end = (0, 0)
        while index < len(units):
            start, end = units[index]
            next_index = index + 1
            while next_index < len(units) and token_count(start, units[next_index][1]) <= limit:
                end = units[next_index][1]
                next_index += 1
            left = start + len(normalized[start:end]) - len(normalized[start:end].lstrip())
            right = start + len(normalized[start:end].rstrip())
            body = normalized[left:right]
            if body:
                yield (offsets[left], offsets[right - 1] + 1, body, token_count(left, right), token_count(left, previous_end) if left < previous_end else 0)
            previous_end = right
            index += 1
            while index < next_index and (token_count(units[index][0], end) > OVERLAP or next_index == len(units) or token_count(units[index][0], units[next_index][1]) > limit):
                index += 1

    @staticmethod
    def make_chunks(contracts, tokenizer, variant, index_version):
        for contract in contracts:
            headers = list(SECTION_HEADER.finditer(contract.text))
            for start, end, body, tokens, overlap in chunk_text(contract.text, tokenizer, VARIANTS[variant]):
                if normalize(contract.text[start:end])[0] != body or tokens > VARIANTS[variant]:
                    raise ValueError(f'청크 원문 복원 실패: {contract.contract_id}, {start}, {end}')
                labels = sorted({label for label, left, right in contract.labels if left < end and start < right})
                terms = sorted({match.group().lower() for match in KEY_TERMS.finditer(body)})
                snippet_end = min(180, len(body))
                yield {'chunk_id': str(uuid.uuid5(uuid.NAMESPACE_URL, f'{index_version}:{contract.contract_id}:{start}:{end}')), 'contract_id': contract.contract_id, 'contract_group_id': contract.contract_group_id, 'contract_type': contract.contract_type, 'source_ref': contract.source_ref, 'source_text_version': contract.source_text_version, 'index_version': index_version, 'chunk_size': VARIANTS[variant], 'token_count': tokens, 'overlap_actual': overlap, 'char_start': start, 'char_end': end, 'section_title': section_at(contract.text, start, headers), 'pdf_page_start': None, 'pdf_page_end': None, 'clause_types': labels, 'label_source': 'CUAD JSON' if labels else '라벨 미확인', 'summary': body[:snippet_end], 'keywords': terms, 'body': body}

    @staticmethod
    def build(contracts, variant=DEFAULT_VARIANT, excluded=(), *, state=None, client=None, encoder=None, batch_size=12, model_versions=None, activate=True):
        from qdrant_client import models
        if batch_size < 1:
            raise ValueError('batch_size는 1 이상이어야 합니다.')
        state = Path(state or work_path())
        client = client if client is not None else qdrant_client()
        encoder = encoder if encoder is not None else GeminiDense()
        model_versions = model_versions or embedding_metadata()
        started = time.perf_counter()
        eligible = sorted((contract for contract in contracts if contract.contract_group_id not in excluded), key=lambda contract: contract.contract_id)
        index_version = index_identity(eligible, variant, excluded, model_versions)
        collection = f'trapfinder_gemini_768_{variant.lower()}_{index_version}'
        prepare_collection(client, collection)
        flight_path = state / 'preflight.json'
        cache_path = state / 'preflight' / f'chunks_{variant}.jsonl'
        chunks = None
        if flight_path.exists() and cache_path.exists():
            flight = json.loads(flight_path.read_text(encoding='utf-8'))
            info = flight.get('variants', {}).get(variant, {})
            if flight.get('model') == model_versions and info.get('index_version') == index_version:
                raw = cache_path.read_text(encoding='utf-8')
                if digest(raw) != info['cache_sha256']:
                    raise ValueError('preflight 청크 캐시의 해시가 다릅니다.')
                chunks = [json.loads(line) for line in raw.splitlines()]
        if chunks is None:
            chunks = list(build_chunks(eligible, encoder.tokenizer, variant, index_version))
        if not chunks:
            raise ValueError('색인에 포함할 청크가 없습니다.')
        reused = computed = 0
        encode_seconds = upsert_seconds = 0.0
        run_id = uuid.uuid4().hex
        progress_path = state / f'progress_{variant}.json'
        for batch_start in range(0, len(chunks), batch_size):
            batch = chunks[batch_start:batch_start + batch_size]
            existing = client.retrieve(collection, [row['chunk_id'] for row in batch], with_payload=True, with_vectors=False)
            by_id = {row['chunk_id']: row for row in batch}
            for point in existing:
                row = by_id[str(point.id)]
                if any((point.payload.get(key) != value for key, value in {'model': EMBED_MODEL, 'revision': EMBED_REVISION, 'source_text_version': row['source_text_version'], 'index_version': index_version, 'dimension': DIMENSION, 'normalization': 'L2', 'task_type': 'RETRIEVAL_DOCUMENT'}.items())):
                    raise ValueError('재사용 포인트의 모델·원문·색인 버전이 현재 설정과 다릅니다.')
            saved = {str(point.id): point.payload['embedding_input_tokens'] for point in existing}
            pending = [row for row in batch if row['chunk_id'] not in saved]
            reused += len(saved)
            for row in batch:
                expected_length = (encoder.count_text(row['body']) if isinstance(encoder, GeminiDense) else row['token_count'] + encoder.tokenizer.num_special_tokens_to_add(pair=False)) if row['chunk_id'] in saved else None
                if row['chunk_id'] in saved and saved[row['chunk_id']] != expected_length:
                    raise ValueError('재사용 포인트의 입력 길이가 현재 토크나이저와 다릅니다.')
            if pending:
                encode_started = time.perf_counter()
                try:
                    vectors, lengths = encoder.encode([row['body'] for row in pending])
                except GeminiAPIError as exc:
                    atomic_json(progress_path, {'variant': variant, 'collection': collection, 'run_id': run_id, 'status': 'rate_limited' if exc.info.get('http_status') == 429 else 'api_error', 'completed': client.count(collection, exact=True).count, 'total': len(chunks), 'model': model_versions, 'next_batch_start': batch_start, 'error': exc.info, 'encoder_stats': encoder.stats})
                    raise
                encode_seconds += time.perf_counter() - encode_started
                computed += len(pending)
                points = []
                for row, vector, length in zip(pending, vectors, lengths, strict=True):
                    expected = encoder.count_text(row['body']) if isinstance(encoder, GeminiDense) else row['token_count'] + encoder.tokenizer.num_special_tokens_to_add(pair=False)
                    if length != expected or len(vector) != DIMENSION:
                        raise ValueError(f'임베딩 입력 길이 또는 차원 불일치: {row['chunk_id']}')
                    saved[row['chunk_id']] = length
                    points.append(models.PointStruct(id=row['chunk_id'], vector=vector, payload={'contract_id': row['contract_id'], 'contract_group_id': row['contract_group_id'], 'contract_type': row['contract_type'], 'embedding_input_tokens': length, 'model': EMBED_MODEL, 'revision': EMBED_REVISION, 'dimension': DIMENSION, 'normalization': 'L2', 'task_type': 'RETRIEVAL_DOCUMENT', 'source_text_version': row['source_text_version'], 'index_version': index_version}))
                upsert_started = time.perf_counter()
                client.upsert(collection, points=points, wait=True)
                upsert_seconds += time.perf_counter() - upsert_started
            for row in batch:
                row.update(embedding_input_tokens=saved[row['chunk_id']], gemini_input_tokens=saved[row['chunk_id']] if isinstance(encoder, GeminiDense) else None, chunk_token_basis='BGE WordPiece body tokens; NOT Gemini tokens', truncation_guard='countTokens <= 1984' if isinstance(encoder, GeminiDense) else 'fixture', server_truncation_flag=None)
            if batch_start % (batch_size * 40) == 0:
                progress = {'run_id': run_id, 'variant': variant, 'collection': collection, 'completed': min(batch_start + batch_size, len(chunks)), 'total': len(chunks), 'reused': reused, 'computed': computed, 'encode_seconds': encode_seconds, 'upsert_seconds': upsert_seconds, 'elapsed_seconds': time.perf_counter() - started, 'batch_size': batch_size, 'model': model_versions, 'encoder_stats': dict(getattr(encoder, 'stats', {}))}
                atomic_json(progress_path, progress)
                print(f'{variant} · {progress['completed']}/{len(chunks)} 청크 · 재사용 {reused} · {progress['elapsed_seconds']:.1f}초', flush=True)
        if client.count(collection, exact=True).count != len(chunks):
            raise ValueError(f'Qdrant 포인트 수 불일치: {collection}')
        manifest = {'variant': variant, 'index_version': index_version, 'collection': collection, 'contracts': len(eligible), 'chunks': len(chunks), 'excluded_groups': sorted(excluded), 'model': model_versions}
        snapshot = state / collection
        atomic_json(snapshot / 'catalog.json', {'manifest': manifest, 'contracts': [asdict(row) for row in eligible], 'chunks': chunks})
        progress = {'run_id': run_id, 'variant': variant, 'collection': collection, 'completed': len(chunks), 'total': len(chunks), 'reused': reused, 'computed': computed, 'encode_seconds': encode_seconds, 'upsert_seconds': upsert_seconds, 'elapsed_seconds': time.perf_counter() - started, 'batch_size': batch_size, 'model': model_versions, 'complete': True, 'encoder_stats': dict(getattr(encoder, 'stats', {}))}
        atomic_json(snapshot / f'build_run_{run_id}.json', progress)
        atomic_json(progress_path, progress)
        if os.getenv('TRAPFINDER_SEARCH', 'dense').lower() == 'hybrid':
            load_lexical_base(chunks, snapshot)
        if activate:
            atomic_json(state / f'active_{variant}.json', manifest)
        return manifest
load_cuad = CUADIndexer.load
chunk_text = CUADIndexer.chunk
build_chunks = CUADIndexer.make_chunks
build_index = CUADIndexer.build
