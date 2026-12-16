"""텍스트 정규화·문장 경계·범위 보조 함수입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .config import TYPE_PATTERN
from pathlib import Path
from tempfile import NamedTemporaryFile
import hashlib
import heapq
import json
import re
import unicodedata

def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(data, output, ensure_ascii=False, separators=(',', ':'))
        except Exception:
            output.close()
            temporary.unlink()
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)

def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def contract_type(text):
    match = TYPE_PATTERN.search(re.sub('[\\r\\n_]+', ' ', text[:1200]))
    if match is None:
        return 'unknown'
    return next((key for key, value in match.groupdict().items() if value is not None))

def normalize(text):
    pieces = list(re.finditer('\\S+|\\s+', text))
    parts, offsets = ([], [])
    for match in pieces:
        if match.group().isspace():
            parts.append(' ')
            offsets.append(match.start())
        else:
            parts.append(match.group())
            offsets.extend(range(match.start(), match.end()))
    merged = ''.join(parts)
    return (merged.strip(), offsets[len(merged) - len(merged.lstrip()):len(merged.rstrip())])

def name_key(name):
    name = re.sub('\\.(?:pdf|txt|docx?|html?)$', '', str(name).strip().rstrip('\'"'), flags=re.I)
    return re.sub('[\\W_]+', '', unicodedata.normalize('NFKC', name).casefold())

def word_key(text):
    return ' '.join(re.findall('[a-z0-9]+', text.casefold()))
SENTENCE_END = re.compile('[.!?](?:["\'”’)]*)(?=\\s+|$)|\\n[ \\t]*\\n')
ABBREVIATIONS = re.compile('(?:\\b(?:Mr|Mrs|Ms|Dr|Inc|Corp|Ltd|No|Sec|Co|Art)|\\b(?:[A-Z]\\.)*[A-Z])\\.$')
SECTION_HEADER = re.compile('(?im)^[ \\t]*(?:section\\s+|article\\s+)?(?:\\d+(?:\\.\\d+)*[.)]?\\s+|[IVX]+[.)]\\s+)([A-Z][^\\n.;:]{2,80})(?:[.:]|\\s*$)')

def sentences(text):
    start = 0
    for match in SENTENCE_END.finditer(text):
        if match.group().startswith('.') and ABBREVIATIONS.search(text[max(start, match.end() - 32):match.end()]):
            continue
        end = match.end()
        part = text[start:end]
        if part.strip():
            yield (start + len(part) - len(part.lstrip()), start + len(part.rstrip()))
        start = end
    part = text[start:]
    if part.strip():
        yield (start + len(part) - len(part.lstrip()), start + len(part.rstrip()))

def section_at(text, start, headers=None):
    if headers is None:
        headers = list(SECTION_HEADER.finditer(text))
    prior = [match for match in headers if match.start() <= start]
    if prior:
        return prior[-1].group().strip()
    return None

def sample_hashes(text, width, limit):
    words = word_key(text).split()
    hashes = {int.from_bytes(hashlib.blake2b(' '.join(words[index:index + width]).encode(), digest_size=8).digest(), 'big') for index in range(len(words) - width + 1)}
    return heapq.nsmallest(limit, hashes)

def union_ranges(ranges):
    result = []
    for start, end in sorted(ranges):
        if result and start <= result[-1][1]:
            result[-1][1] = max(end, result[-1][1])
        else:
            result.append([start, end])
    return result

def overlaps(left, right):
    return left[0] < right[1] and right[0] < left[1]
