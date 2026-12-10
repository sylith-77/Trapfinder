"""최종 보고서를 포함한 통합 ZIP 작성·검수. 기본 실행은 포함 목록만 표시합니다."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

PROJECT = Path(__file__).resolve().parent
ROOT_FILES = (
    '.env.example', '.gitignore', 'CURRENT_STATUS.md', 'README.md',
    'RUN_AND_DATA_GUIDE_KO.md', 'compose.yaml', 'requirements.txt',
    'streamlit_trapfinder.py', 'trapfinder.ipynb', 'verify.py', 'package_release.py',
    'gemini_backend.py', 'gemini_workflow.py', 'test_review_regressions.py',
    'test_ui_review.py', 'review_validation.py', 'generation_backend.py',
    'generation_demo.py', 'test_generation.py', 'review_generated_answers.py',
)
EXTRA_FILES = (
    'output/pdf/demo_martin_midstream_page_01.png',
    'output/pdf/demo_martin_midstream_page_02.png',
    'output/pdf/demo_martin_midstream_manifest.json',
)
FOLDERS = ('evaluation', 'report_inputs', 'reports')
EXCLUDED_PARTS = {'.git', '.local', '.venv', '__pycache__', '.ipynb_checkpoints',
                  'node_modules', 'snapshots', 'models'}
EXCLUDED_SUFFIXES = {'.zip', '.pyc', '.pyo', '.sqlite', '.sqlite3', '.db',
                     '.snapshot', '.bin', '.pt', '.pth', '.onnx', '.safetensors',
                     '.tmp', '.partial', '.jsonl'}
TEST_LOGS = {
    'evaluation/review_apply_20261112/regression_validation.log',
    'evaluation/ui_review_20261116/tests.log',
    'evaluation/mvp_finish_20261117/offline_tests.log',
}
REQUIRED_FILES = ROOT_FILES + (
    'evaluation/inputs.json', 'evaluation/clause_rubric.json',
    'evaluation/gemini_run/blind_review.json',
    'evaluation/review_apply_20261112/approved_ai_score.json',
    'evaluation/ui_review_20261116/ui_comparison.json',
    'evaluation/mvp_finish_20261117/actual_law.json',
    'evaluation/mvp_finish_20261117/actual_renewal_attempt1.json',
    'evaluation/mvp_finish_20261117/actual_renewal.json',
    'evaluation/mvp_finish_20261117/usage_and_cost.json',
    'report_inputs/REPORT_METRICS.csv', 'report_inputs/REPORT_CASES.json',
    'report_inputs/ACTUAL_GENERATION_RESULTS.json', 'report_inputs/REPORT_NOTES_KO.md',
    'reports/final/Trapfinder_Final_Report.pdf',
    'reports/final/Trapfinder_Final_Report.docx',
    'reports/final/Trapfinder_Final_Report.md',
    'reports/final/REPORT_ARTIFACTS.json', 'reports/final/REPORT_FILE_LIST.json',
    'reports/final/REPORT_QA.json', 'reports/final/CODEX_PACKAGE_REPORT.md',
    'reports/final/figures/01_service_flow.png',
    'reports/final/figures/02_chunk_counts.png',
    'reports/final/figures/03_abc_evaluation.png',
    'reports/final/figures/04_extraction_before_after.png',
) + tuple(sorted(TEST_LOGS))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_private_env(path):
    name = Path(path).name.casefold()
    return name == '.env' or (name.startswith('.env.') and name != '.env.example')


def permitted(relative):
    if any(is_private_env(p) or p.casefold() in EXCLUDED_PARTS for p in relative.parts):
        return False
    if relative.suffix.casefold() in EXCLUDED_SUFFIXES:
        return False
    if relative.name in {'before_fingerprints.json', 'vector_probe.json', 'access_probe.json'}:
        return False
    if relative.as_posix() == 'report_inputs/prepare_report_inputs.py':
        return False
    if relative.suffix.casefold() == '.log':
        original = relative.as_posix().removeprefix('report_inputs/sources/')
        return original in TEST_LOGS
    return True


def release_files(project=PROJECT):
    """명시한 루트 파일·보고서·공개 평가 근거만 선택합니다."""
    project = Path(project).resolve()
    candidates = [project/name for name in ROOT_FILES + EXTRA_FILES]
    for folder in FOLDERS:
        candidates.extend((project/folder).rglob('*'))
    selected = []
    for path in candidates:
        relative = path.relative_to(project)
        if not path.is_file() or not permitted(relative):
            continue
        resolved = path.resolve()
        if not resolved.is_relative_to(project) or any(is_private_env(p) or p.casefold() in EXCLUDED_PARTS
                                                     for p in resolved.relative_to(project).parts):
            raise ValueError('프로젝트 밖 또는 비공개 경로를 가리키는 배포 파일이 있습니다.')
        if path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError('예상하지 못한 대형 배포 파일: ' + relative.as_posix())
        selected.append(path)
    return sorted(set(selected), key=lambda p: p.relative_to(project).as_posix())


def existing_secrets(project):
    """검사에만 사용하며 값·내용·해시를 출력하거나 저장하지 않습니다."""
    values = set()
    env = project/'.env'
    if env.is_file():
        for line in env.read_text('utf-8-sig').splitlines():
            match = re.match(r'^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$', line)
            if match and re.search(r'KEY|TOKEN|SECRET|PASSWORD', match[1], re.I):
                value = match[2]
                if value[:1] in {'"', "'"}:
                    value = value[1:].split(value[0], 1)[0]
                else:
                    value = re.split(r'\s+#', value, 1)[0].strip()
                if len(value) >= 12:
                    values.add(value.encode('utf-8'))
    for name in ('GEMINI_API_KEY', 'TRAPFINDER_LLM_KEY'):
        value = os.getenv(name, '')
        if len(value) >= 12:
            values.add(value.encode('utf-8'))
    return values


SECRET_PATTERNS = (
    re.compile(rb'AIza[0-9A-Za-z_-]{30,}'),
    re.compile(rb'sk-(?:proj-)?[0-9A-Za-z_-]{24,}'),
    re.compile(rb'AKIA[0-9A-Z]{16}'),
    re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
)


def scan_payload(name, data, secrets):
    payloads = [data]
    if name.endswith('.docx'):
        with ZipFile(BytesIO(data)) as doc:
            if doc.testzip() is not None:
                raise ValueError('DOCX 내부 CRC 검사 실패')
            payloads.extend(doc.read(n) for n in doc.namelist() if not n.endswith('/'))
    elif name.endswith('.pdf'):
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError('검사할 수 없는 암호화 PDF')
        payloads.extend((p.extract_text() or '').encode('utf-8') for p in reader.pages)
        payloads.append(str(reader.metadata).encode('utf-8'))
    for payload in payloads:
        if any(secret in payload for secret in secrets) or any(p.search(payload) for p in SECRET_PATTERNS):
            raise ValueError('비밀 값 검사 실패: ' + name + ' (값은 출력하지 않음)')


def verify_report_files(project):
    final = project/'reports/final'
    manifest = json.loads((final/'REPORT_FILE_LIST.json').read_text('utf-8-sig'))
    for row in manifest:
        data = (final/row['path']).read_bytes()
        if len(data) != row['bytes'] or digest(data) != row['sha256']:
            raise ValueError('사용자 최종 보고서 원본 불일치: ' + row['path'])
    artifact = json.loads((final/'REPORT_ARTIFACTS.json').read_text('utf-8-sig'))
    for row in artifact['source_files']:
        if digest((project/'report_inputs'/row['file']).read_bytes()) != row['sha256']:
            raise ValueError('보고서 집계 원본 불일치: ' + row['file'])


def make_archive(output, project=PROJECT):
    project = Path(project).resolve()
    output = Path(output).resolve()
    if output.exists() or output.with_suffix('.partial').exists():
        raise FileExistsError('기존 최종 파일 또는 미완료 파일을 덮어쓰지 않습니다.')
    if output.suffix.casefold() != '.zip' or not output.is_relative_to(project):
        raise ValueError('ZIP 출력은 현재 프로젝트 내부의 .zip 경로여야 합니다.')
    files = release_files(project)
    names = {p.relative_to(project).as_posix() for p in files}
    missing = sorted(set(REQUIRED_FILES) - names)
    if missing:
        raise ValueError('필수 파일 누락: ' + ', '.join(missing))
    verify_report_files(project)
    secrets = existing_secrets(project)
    records = []
    for path in files:
        name = path.relative_to(project).as_posix()
        data = path.read_bytes()
        scan_payload(name, data, secrets)
        records.append({'path': name, 'bytes': len(data), 'sha256': digest(data)})
    generated = ('PACKAGE_CONTENTS.txt', 'PACKAGE_MANIFEST.json')
    all_names = sorted(names | set(generated))
    manifest = {'packaged_at_kst': datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
                'archive_root': 'trapfinder', 'file_count': len(all_names),
                'files': records, 'generated_files': list(generated),
                'generated_file_hash_policy': '자기 참조를 피하려고 생성 목록/manifest 자체 해시는 제외; 압축 후 CRC와 실제 전체 목록 검사',
                'vector_database_included': False, 'new_model_api_calls': 0,
                'new_evaluations': 0, 'new_embeddings': 0, 'docker_actions': 0,
                'secret_check': '실제 기존 키 일치 검사+키 패턴 검사; DOCX 내부와 PDF 추출 텍스트 포함; 키 값/키 해시는 저장하지 않음',
                'excluded': ['실제 .env/키', '.venv', '.local', '벡터DB/스냅샷/대형 모델',
                             'API 호출 로그/불필요 임시 파일', '기존 ZIP/전달 ZIP', '배포에 불필요한 환경 지문'],
                'startup_requires_external_data': 'RUN_AND_DATA_GUIDE_KO.md 참조; 소스만으로 기존 검색을 실행할 수 없음'}
    generated_payloads = {
        'PACKAGE_MANIFEST.json': (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode('utf-8'),
        'PACKAGE_CONTENTS.txt': ('Trapfinder 통합 ZIP 실제 포함 목록\n모든 경로는 trapfinder/ 기준입니다.\n'
                                  + '\n'.join(all_names) + '\n').encode('utf-8')}
    for name, data in generated_payloads.items():
        scan_payload(name, data, secrets)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix('.partial')
    with ZipFile(temporary, 'x', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path, record in zip(files, records):
            data = path.read_bytes()
            if digest(data) != record['sha256']:
                raise ValueError('패키징 중 원본이 변경됐습니다: ' + record['path'])
            archive.writestr('trapfinder/' + record['path'], data)
        for name, data in generated_payloads.items():
            archive.writestr('trapfinder/' + name, data)
    with ZipFile(temporary) as archive:
        if archive.testzip() is not None:
            raise ValueError('압축 후 CRC 검사 실패')
        expected_names = {'trapfinder/' + n for n in all_names}
        if set(archive.namelist()) != expected_names or len(archive.namelist()) != len(expected_names):
            raise ValueError('압축 후 실제 파일 목록 불일치/중복')
        for record in records:
            data = archive.read('trapfinder/' + record['path'])
            if digest(data) != record['sha256'] or not permitted(Path(record['path'])):
                raise ValueError('압축 후 파일 검사 실패: ' + record['path'])
            scan_payload(record['path'], data, secrets)
    # 모든 검사 후에만 최종 ZIP 이름으로 게시합니다. 원본 파일/컬렉션/볼륨 변경 없음.
    temporary.rename(output)
    audit = {'checked_at_kst': datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
             'zip_project_relative_path': output.relative_to(project).as_posix(),
             'zip_bytes': output.stat().st_size, 'zip_sha256': digest(output.read_bytes()),
             'actual_file_count': len(all_names), 'required_files_all_present': True,
             'actual_file_list_matches_manifest': True, 'all_source_sha256_match': True,
             'crc_passed': True, 'secret_scan_passed': True, 'private_env_venv_nested_zip_absent': True,
             'new_api_calls': 0, 'new_embeddings': 0, 'new_evaluations': 0, 'docker_actions': 0}
    audit_path = project/'.local/package_report_review/final_archive_validation.json'
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps(audit, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='완성된 최종 보고서를 확인하고 승인된 통합 ZIP을 작성합니다.')
    args = parser.parse_args()
    if args.output is None:
        files = release_files()
        for path in files:
            print(path.relative_to(PROJECT).as_posix())
        print(f'배포 예정 원본 파일 {len(files)}개 · 목록/manifest는 압축 시 추가 · ZIP 생성 안 함')
    else:
        make_archive(args.output)


if __name__ == '__main__':
    main()
