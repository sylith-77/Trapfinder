"""기존 기록만 읽어 제출 PDF와 개정 근거를 생성합니다. 모델/프로젝트 실행 없음."""
from pathlib import Path
from html import escape
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import shutil

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak, KeepTogether
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
QA = ROOT / '.local/report_revision_20261203'
TARGET = ROOT / 'submission/Trapfinder_Submission/Trapfinder_Report.pdf'
QA.mkdir(parents=True, exist_ok=True)
(OUT / 'figures').mkdir(exist_ok=True)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads((ROOT / p).read_text('utf-8-sig'))

protected = sorted({p for folder in ['evaluation', 'report_inputs', 'reports/final', 'submission/Trapfinder_Submission/src']
                    for p in (ROOT / folder).rglob('*') if p.is_file()})
original = {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in protected}
snapshot = QA / 'PROTECTED_BEFORE.json'
if not snapshot.exists():
    snapshot.write_text(json.dumps(original, ensure_ascii=False, indent=2), 'utf-8')
backup = QA / 'Trapfinder_Report_before_revision.pdf'
if not backup.exists():
    shutil.copy2(TARGET, backup)
old_md = QA / 'Trapfinder_Submission_Report_before_revision.md'
if not old_md.exists():
    shutil.copy2(ROOT / '.local/submission_work/Trapfinder_Submission_Report.md', old_md)

for name in ['01_service_flow.png','02_chunk_counts.png','03_abc_evaluation.png','04_extraction_before_after.png']:
    shutil.copy2(ROOT / 'reports/final/figures' / name, OUT / 'figures' / name)
for source, dest in [('review_renewal.jpg', '05_review_renewal.jpg'), ('review_law.jpg', '06_review_law.jpg')]:
    shutil.copy2(ROOT / 'evaluation/mvp_finish_20261117' / source, OUT / 'figures' / dest)

responses = {key:read('evaluation/mvp_finish_20261117/' + name)['response']['summary_ko']
             for key,name in [('RENEWAL_FIRST','actual_renewal_attempt1.json'), ('RENEWAL_FINAL','actual_renewal.json'), ('LAW_FINAL','actual_law.json')]}
md = OUT / 'Trapfinder_Report_Revised.md'
text = md.read_text('utf-8')
for key, value in responses.items():
    text = text.replace('{{' + key + '}}', value)
assert '{{' not in text
md.write_text(text, 'utf-8')

# 원본 출력·집계의 근거 대조. 서비스 평가나 추론을 실행하지 않습니다.
assert sha(ROOT / 'evaluation/inputs.json') == 'dcb5eaa370ed45524b94d0a685e3a22f5a05bb7659dc5a9f8cbf60c970b58dc0'
comparison = read('evaluation/clause_comparison.json')
assert comparison['before']['totals']['계약·질문 단위 · 값 모두 정답'] == 12
assert comparison['after']['totals']['계약·질문 단위 · 값 모두 정답'] == 20
summary = read('evaluation/gemini_run/run_summary.json')
assert [summary['variants'][v]['chunks'] for v in 'ABC'] == [55810,25540,16249]
assert len(read('evaluation/gemini_run/blind_review.json')) == 145
assert all(r['status'] == 'pending' for r in read('evaluation/gemini_run/blind_review.json'))
validation = read('.local/submission_work/VALIDATION_SUMMARY.json')
assert validation['fixed20_correct'] == 20 and validation['tests_run'] == 35
assert all(s in text for s in responses.values())

font = Path('C:/Windows/Fonts')
pdfmetrics.registerFont(TTFont('Korean', str(font / 'malgun.ttf')))
pdfmetrics.registerFont(TTFont('KoreanBold', str(font / 'malgunbd.ttf')))
pdfmetrics.registerFontFamily('Korean',normal='Korean',bold='KoreanBold',italic='Korean',boldItalic='KoreanBold')
styles = {
 'body':ParagraphStyle('body',fontName='Korean',fontSize=9.3,leading=14.3,spaceAfter=8,wordWrap='CJK',splitLongWords=1),
 'title':ParagraphStyle('title',fontName='KoreanBold',fontSize=23,leading=33,spaceAfter=17,wordWrap='CJK'),
 'h1':ParagraphStyle('h1',fontName='KoreanBold',fontSize=16,leading=23,spaceAfter=13,wordWrap='CJK',keepWithNext=True),
 'h2':ParagraphStyle('h2',fontName='KoreanBold',fontSize=11.1,leading=17,spaceBefore=8,spaceAfter=6,wordWrap='CJK',keepWithNext=True),
 'cell':ParagraphStyle('cell',fontName='Korean',fontSize=8.1,leading=12.1,wordWrap='CJK',splitLongWords=1),
 'header':ParagraphStyle('header',fontName='KoreanBold',fontSize=8.3,leading=12.3,textColor=colors.white,wordWrap='CJK'),
 'caption':ParagraphStyle('caption',fontName='KoreanBold',fontSize=8.5,leading=12.7,spaceAfter=9,wordWrap='CJK'),
 'quote':ParagraphStyle('quote',fontName='Korean',fontSize=9.0,leading=14.7,wordWrap='CJK',splitLongWords=1),
}

def rich(s):
    s = escape(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    s = re.sub(r'`([^`]+)`', r'\1', s)
    return s.replace('&lt;br&gt;', '<br/>')

width = A4[0] - 88
story = []
lines = text.splitlines()
i = 0
while i < len(lines):
    line = lines[i].strip()
    if not line:
        i += 1
        continue
    if line.startswith('# '):
        title = rich(line[2:]).replace('계약 조항 비교 서비스','계약 조항<br/>비교 서비스')
        story.append(Paragraph(title, styles['title']))
        i += 1
        continue
    if line.startswith('## '):
        story.extend([PageBreak(), Paragraph(rich(line[3:]), styles['h1'])])
        i += 1
        continue
    if line.startswith('### '):
        story.append(Paragraph(rich(line[4:]), styles['h2']))
        i += 1
        continue
    if line.startswith('!['):
        match = re.match(r'!\[(.*?)\]\((.*?)\)', line)
        path = OUT / match[2]
        with PILImage.open(path) as im:
            iw, ih = im.size
        w = width
        h = ih * w / iw
        limit = 365 if path.suffix == '.jpg' else 207
        if h > limit:
            w *= limit / h
            h = limit
        story.append(KeepTogether([Image(str(path),width=w,height=h),Spacer(1,6),Paragraph(rich(match[1]),styles['caption'])]))
        i += 1
        continue
    if line.startswith('|'):
        raw = []
        while i < len(lines) and lines[i].strip().startswith('|'):
            row = [c.strip() for c in lines[i].strip().strip('|').split('|')]
            if not all(re.fullmatch(r':?-+:?',c) for c in row):
                raw.append(row)
            i += 1
        cols = len(raw[0])
        weights = {2:[.32,.68],3:[.26,.36,.38],4:[.43,.19,.19,.19],5:[.30,.18,.18,.17,.17]}.get(cols,[1/cols]*cols)
        if raw[0][0] == '表記':
            weights = [.10,.58,.32]
        if raw[0][0] == '표기':
            weights = [.08,.57,.35]
        if raw[0][0] == '요청':
            weights = [.31,.16,.16,.16,.21]
        if raw[0][0] == '남아 있지 않거나 미완료인 근거':
            weights = [.43,.57]
        data = [[Paragraph(rich(c),styles['header'] if ri == 0 else styles['cell']) for c in row] for ri,row in enumerate(raw)]
        table = Table(data,colWidths=[width*x for x in weights],repeatRows=1,hAlign='LEFT')
        table.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2B4C5F')),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F4F5')]),
            ('GRID',(0,0),(-1,-1),.35,colors.HexColor('#D9D9D9')),
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6)
        ]))
        story.extend([table,Spacer(1,9)])
        continue
    if line.startswith('> '):
        box = Table([[Paragraph(rich(line[2:]), styles['quote'])]],colWidths=[width],hAlign='LEFT')
        box.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F3F6F7')),
            ('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),
            ('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
        story.extend([box,Spacer(1,8)])
        i += 1
        continue
    parts = [line]
    i += 1
    while i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith(('#','|','![','>')):
        parts.append(lines[i].strip())
        i += 1
    story.append(Paragraph(rich(' '.join(parts)),styles['body']))

def page_number(canvas, doc):
    canvas.setFont('Korean',8)
    canvas.setFillColor(colors.HexColor('#333333'))
    canvas.drawCentredString(A4[0]/2,24,str(doc.page))

draft = OUT / 'Trapfinder_Report_Revised.pdf'
doc = SimpleDocTemplate(str(draft),pagesize=A4,leftMargin=44,rightMargin=44,topMargin=40,bottomMargin=43,
    title='Trapfinder 영문 계약 조항 비교 서비스 결과 보고서', author='맹동영')
doc.build(story,onFirstPage=page_number,onLaterPages=page_number)
reader = PdfReader(draft)
extracted = '\n'.join(p.extract_text() for p in reader.pages)
compact = lambda x:re.sub(r'\s+','',x)
for response in responses.values():
    assert compact(response) in compact(extracted), '응답 누락 또는 편집됨'
for p in reader.pages:
    assert len(p.extract_text()) > 100, '빈 페이지'
current = {str(p.relative_to(ROOT)).replace('\\', '/'):sha(p) for p in protected}
assert current == original
shutil.copy2(draft,TARGET)

sources = [
    'report_inputs/REPORT_METRICS.csv','report_inputs/REPORT_NOTES_KO.md','report_inputs/REPORT_CASES.json',
    'evaluation/clause_comparison.json','evaluation/inputs.json','evaluation/bge_small_run/benchmark.json',
    'evaluation/bge_small_run/stopped_status.json','evaluation/bge_small_run/WORK_LOG.md',
    'evaluation/gemini_run/run_summary.json','evaluation/gemini_run/RESULTS_REVIEW.md',
    'evaluation/gemini_run/blind_review.json','evaluation/review_apply_20261112/approved_ai_score.json',
    'evaluation/review_apply_20261112/RESULTS_REVIEW_KO.md','evaluation/ui_review_20261116/RESULTS_REVIEW_KO.md',
    '.local/submission_work/VALIDATION_SUMMARY.json',
    *['evaluation/mvp_finish_20261117/'+n for n in ['actual_law.json','actual_renewal.json','actual_renewal_attempt1.json','RESULTS_REVIEW_KO.md','usage_and_cost.json','review_law.jpg','review_renewal.jpg']],
    *[str(p.relative_to(ROOT)).replace('\\','/') for p in (ROOT/'submission/Trapfinder_Submission/src').glob('*.py')]
]
evidence = {
    'revision_date_kst':'2026-12-03','author':'맹동영',
    'base_report':'submission/Trapfinder_Submission/Trapfinder_Report.pdf',
    'base_report_backup':str(backup.relative_to(ROOT)).replace('\\','/'),
    'base_report_pages':len(PdfReader(backup).pages),'revised_pages':len(reader.pages),
    'historical_report_unchanged':'reports/final/Trapfinder_Final_Report.pdf and docx',
    'source_files':[{'path':p,'sha256':sha(ROOT/p)} for p in sources],
    'figures':[{'path':str(p.relative_to(OUT)).replace('\\','/'),'sha256':sha(p)} for p in sorted((OUT/'figures').glob('*'))],
    'original_figure_metric_sources':read('reports/final/REPORT_ARTIFACTS.json')['figure_sources'],
    'verbatim_model_responses':list(responses),
    'source_preservation':{'protected_files':len(protected),'all_hashes_unchanged':True},
    'new_model_api_calls':0,'new_training':0,'new_embeddings':0,'new_search_evaluations':0,'new_ocr':0,
    'zip_repacked':False,
    'visual_review':'pending',
}
(OUT/'REVISION_EVIDENCE.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({'pages':len(reader.pages),'figures':6,'protected_files':len(protected),'responses_verbatim':True},ensure_ascii=False))
for i,p in enumerate(reader.pages,1):
    print(i,len(p.extract_text()),p.extract_text().splitlines()[0][:75])
