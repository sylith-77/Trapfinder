"""조항 의미 판정·필드와 근거 ID 추출입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .text_utils import SECTION_HEADER, normalize, section_at, sentences
import re
LAW_CONSTRUCTION = '(?:construed|interpreted|enforced)'
LAW_JOIN = '(?:,\\s*(?:and\\s+)?|\\s+(?:and\\s+)?)'
LAW_DIRECTION = '\\s+(?:in accordance with|under(?: and in accordance with)?|according to|by)'
LAW_OF = '(?:the\\s+)?(?:(?:internal|substantive|domestic)\\s+)?laws?\\s+of\\s+'
LAW_WORD = "(?!(?i:applicable|without|excluding|regardless|notwithstanding|subject|which|as|save|that|shall|will|where|with|except|but|for|in|and|the|parties|courts)\\b)[A-Z][A-Za-z.'’-]*"
LAW_PLACE = f'(?:the\\s+)?(?:(?:State|Commonwealth|Province|Kingdom|Republic|District)\\s+of\\s+)?(?-i:{LAW_WORD}(?:\\s+(?:(?:of|and)\\s+)?{LAW_WORD}){{0,6}})'
LAW_VERB = '(?:governed|construed|interpreted|enforced)(?:\\s+in all respects)?'
LAW_LINK = f'(?:\\s+(?:by|in accordance with|according to))?{LAW_JOIN}(?:(?:will|shall)\\s+be\\s+|its\\s+performance\\s+)?'
LAW = re.compile(f'\\b(?:{LAW_VERB}(?:{LAW_LINK}{LAW_VERB})*(?:\\s+exclusively)?{LAW_DIRECTION}|subject\\s+to)\\s*,?\\s+(?:{LAW_OF}(?P<place>{LAW_PLACE}(?:\\s+and\\s+the\\s+federal\\s+laws?\\s+of\\s+{LAW_PLACE})?)|(?P<named>(?-i:{LAW_WORD}(?:\\s+{LAW_WORD}){{0,3}})\\s+laws?)\\b(?!\\s+of\\b))', re.I)
CONTRACT_SUBJECT = '(?:this|the)\\s+(?:(?!(?:of|in|under|this|the)\\b)[a-z-]+\\s+){0,2}(?:agreement|contract|instrument|lease|amendment)\\b'
LAW_SUBJECT = re.compile(f"(?:^\\s*(?:(?:\\d+(?:\\.\\d+)*[.)]?\\s*)|(?:\\([a-z0-9]+\\)\\s*)|(?:(?:general|applicable law|governing law|choice of law)\\s*[:.-]?\\s*)){{0,8}}(?:(?:[a-z]+\\s+){{0,4}}(?:governing law|choice of law|applicable law)\\s*[:.-]?\\s*)?|[,;:]\\s*|\\bagree(?:d|s)?\\s+that\\s+)(?:{CONTRACT_SUBJECT}(?:\\s+\\([^()]*\\))?(?:\\s+and\\s+(?:the|any|all)\\s+(?:(?!\\b(?:governed|construed|interpreted|enforced)\\b)[^;])+?)?|(?:the\\s+)?(?:validity|construction|interpretation|performance|enforcement)\\b[^;]*?\\bof\\s+{CONTRACT_SUBJECT}|(?:the\\s+)?parties['’]?\\s+rights(?:\\s+and\\s+obligations)?\\s+hereunder)\\s*,?\\s+(?:(?:is|are)(?:\\s+to\\s+be)?|(?:shall|will|must)\\s+be)\\s+(?:(?:exclusively|solely|hereby)\\s+)*(?:{LAW_CONSTRUCTION}{LAW_DIRECTION}\\s+and\\s+)?$", re.I)
LAW_ACTIVE = re.compile(f'^\\s*(?:\\d+(?:\\.\\d+)*[.)]?\\s*)?{LAW_OF}(?P<place>{LAW_PLACE})(?:,\\s*[A-Z][a-z]+,)?\\s+(?:\\([^()]*\\)\\s+)?(?:(?:shall|will)\\s+)?governs?\\s+(?:{CONTRACT_SUBJECT}|(?:all|any)\\s+issues\\s+arising\\s+under\\s+or\\s+relating\\s+to\\s+{CONTRACT_SUBJECT})', re.I)
AUTO = re.compile('\\b(?:automatic(?:ally)?\\b.{0,65}\\b(?:renew|extend|extension)|(?:renew|extend)\\w*\\s+automatically\\b|without (?:further action|notice).{0,50}\\brenew)', re.I)
NO_AUTO = re.compile('\\b(?:shall|will|does|do|may|is|are)\\s+not\\s+(?:be\\s+)?(?:automatically\\s+(?:be\\s+)?(?:renew|extend)\\w*|(?:renew|extend)\\w*\\s+automatically\\b)|\\bno\\s+automatic\\s+(?:renewal|extension)\\b', re.I)
OPTIONAL_RENEW = re.compile('\\b(?:option to renew|(?:renewed|renewal)\\b.{0,70}\\bmutual(?:ly)?\\b.{0,30}\\bagree\\w*|may (?:be )?renew(?:ed)?\\b.{0,90}\\b(?:mutual|written agreement|consent|option|elect))', re.I)
NO_RENEW = re.compile('\\b(?:shall|will)\\s+not\\s+(?:be\\s+)?renew(?:ed)?\\b', re.I)
NOTICE = re.compile('\\b(?:non[- ]?renew\\w*|not\\s+(?:to\\s+)?renew|(?:notice|elect\\w*|intent\\w*|terminat\\w*).{0,100}\\b(?:renew|extend|expir)\\w*|(?:renew|extend|expir)\\w*.{0,100}\\bnotice)\\b', re.I)
NUMBER_WORD = '(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)'
DURATION = f'(?:\\d+|{NUMBER_WORD}(?:(?:[- ](?:hundred|{NUMBER_WORD})){{0,3}}\\s*\\(\\d+\\)|(?:-{NUMBER_WORD})?))\\s+(?:(?:business|calendar|working)\\s+)?(?:day|week|month|year)s?'
DEADLINE_TERM = '(?:(?:the|such|any|its|each|initial|current|then[- ](?:current|applicable)|applicable|relevant|respective|original|successive|renewal|extension|extended|or)\\s+|' + DURATION + '\\s+)*(?:term|period|renewal)s?\\b'
DEADLINE = re.compile('\\b(?:(?:at least|no (?:later|less) than|not (?:later|less) than|within|minimum of)\\s+)?' + DURATION + f'\\s+(?:prior to|before|in advance of|from|after)\\s+(?:the\\s+)?(?:(?:scheduled|then[- ]current|date of)\\s+)?(?:expiration|expiry|end|renewal|anniversary|beginning)\\b(?:\\s+date\\b)?(?:\\s+of\\s+{DEADLINE_TERM}(?:\\s+or\\s+{DEADLINE_TERM})?)?', re.I)
METHOD = re.compile('\\b(?:written notice|written notification|notice in writing|registered mail|certified mail|overnight (?:courier|delivery)|personal delivery|e-?mail|facsimile|hand delivery)\\b', re.I)
TERM = re.compile('\\b(?:successive|additional|renewal)\\s+(?:periods?\\s+of\\s+|terms?\\s+of\\s+)?' + DURATION + '|\\b' + DURATION + '\\s+(?:renewal\\s+)?(?:term|period)s?\\b', re.I)
REF = re.compile('\\b(?:section|clause|article)\\s+(\\d+(?:\\.\\d+)*)(?![\\d]|\\.\\d)', re.I)
CONDITIONAL = re.compile('\\b(?:except|unless|provided (?:that|however)|subject to|notwithstanding)\\b', re.I)
OTHER_TERMINATION = re.compile('\\b(?:for cause|breach|convenience|force majeure|at any time)\\b', re.I)
APPLICATION_NOTICE = re.compile('\\b(?:wish(?:ing|es)?\\s+to\\s+renew|elect\\w*\\b.{0,100}\\b(?:renew|extend)|intent\\s+to\\s+(?:so\\s+)?renew|(?:renewal|extension)\\s+(?:application|request))\\b', re.I)
REJECTION_NOTICE = re.compile('\\b(?:non[- ]?renew\\w*|not\\s+(?:(?:wish|intend)\\s+to\\s+|to\\s+)?renew|(?:notice|notif\\w*)\\b.{0,60}\\b(?:terminat\\w*|discontinu\\w*))\\b', re.I)
AFFIRMATIVE_RENEWAL = re.compile('^\\s*If\\b.{0,100}\\bnotif(?:ies|y)\\b.{0,100}\\b(?:intent\\s+to\\s+(?:so\\s+)?renew|elect\\w*\\b.{0,30}renew)', re.I)
APPLICATION_WINDOW = re.compile('\\bbetween\\s+(?:\\d+|' + NUMBER_WORD + '\\s*\\(\\d+\\))\\s+and\\s+' + DURATION + '\\s+prior\\s+to\\s+(?:the\\s+)?end\\s+of\\s+[^,;.]{1,90}', re.I)
REDACTED = re.compile('\\[\\s*\\*+(?:\\s*\\*)*\\s*\\]|\\*{3,}|\\[\\s*(?:redacted|omitted)\\s*\\]', re.I)
SCHEDULE_LAW = re.compile(f'\\bGoverning\\s+Law\\s*:\\s*(?:{LAW_OF})?(?P<place>{LAW_PLACE})', re.I)

def application_notice(text):
    return APPLICATION_NOTICE.search(text) if not REJECTION_NOTICE.search(text) else None

def law_value(value):
    return '잉글랜드법' if value.casefold().rstrip('.') == 'english law' else value.rstrip('.')

def find_refs(text):
    return {match.group(1).rstrip('.') for match in REF.finditer(text)}

def text_evidence(page, start, end, kind, fields, *, anchor=None):
    anchor = start if anchor is None else anchor
    return {'id': f'U{page.number}:{start}-{end}:{kind}:{anchor}', 'page': page.number, 'start': start, 'end': end, 'anchor': anchor, 'kind': kind, 'fields': fields, 'quote': page.text[start:end], 'text_version': 'OCR' if page.text == page.original else '교정본'}

class ClauseExtractor:
    """부정문·적용 대상·통지 목적을 구분하여 필드와 원문 근거를 추출합니다."""

    @staticmethod
    def presentation(question, evidence):
        fields = {key for row in evidence for key in row['fields']}
        warnings = []
        if not any((row['kind'] == question for row in evidence)):
            return {'display_status': '근거 미확인', 'comparison_status': '미확인', 'warnings': []}
        if question == 'law':
            values = {row['fields']['적용 법'].casefold() for row in evidence if '적용 법' in row['fields']}
            scopes = {row['fields'].get('적용 범위', '') for row in evidence}
            if len(values) > 1:
                warnings.append('서로 다른 적용 법이 확인되었습니다. 본문·주별 수정·Schedule의 적용 범위와 우선순위는 원문 검토가 필요합니다.')
            if any(('수정' in scope or 'Schedule' in scope or '미확인' in scope or ('예외' in scope) for scope in scopes)):
                warnings.append('특정 범위의 참고 조항입니다. 사용자 계약에 해당 범위가 적용되는지 확인해야 합니다.')
            return {'display_status': '적용 범위 확인 필요' if warnings else '근거 문구 확인', 'comparison_status': '범위 참고 / 검토 필요' if warnings else '준거법 문구 확인', 'warnings': warnings}
        modes = {row['fields']['갱신 방식'] for row in evidence if '갱신 방식' in row['fields']}
        if '신청 통지 기한 문구' in fields:
            warnings.append('갱신 신청·선택 통지 기한입니다. 갱신 거절 기한으로 비교하지 않습니다.')
        if '조건부/선택 갱신' in modes and '신청 통지 기한 문구' not in fields:
            warnings.append('적극적 통지가 필요한 조건부 갱신입니다. 검색된 문맥에서 신청 기한은 미확인입니다.')
        if len(modes) > 1:
            warnings.append('자동 갱신과 합의·선택 갱신 표현이 함께 있습니다. 복합 조항으로 원문 검토가 필요합니다.')
        redacted = '수치 기한' in fields
        if redacted:
            warnings.append('기한이 마스킹되어 수치 기한은 미확인입니다. 자동 갱신 정보만 부분 참고할 수 있습니다.')
        passive = modes == {'자동 갱신 문구 확인'}
        complete = passive and {'갱신 기간 문구', '거절 통지 기한 문구', '통지 방법 문구'} <= fields and (not redacted) and (not warnings)
        if passive and (not complete) and (not redacted):
            warnings.append('갱신 기간·거절 기한·통지 방법 중 검색된 문맥에서 미확인인 항목이 있습니다.')
        return {'display_status': '복합 갱신 / 검토 필요' if len(modes) > 1 else '근거 문구 확인' if complete else '일부 정보 확인 필요', 'comparison_status': '정규식 규칙상 비교 필드 확인' if complete else '부분 참고 / 수치 기한 비교 미완료', 'warnings': warnings}

    @staticmethod
    def extract(pages, question):
        evidence, references, notice_rows = ([], set(), [])
        for page in pages:
            headers = list(SECTION_HEADER.finditer(page.text))
            units = list(sentences(page.text))
            for idx, (start, end) in enumerate(units):
                text, offsets = normalize(page.text[start:end])
                if question == 'law':
                    active = LAW_ACTIVE.search(text)
                    matches = [active] if active else []
                    matches.extend((law for law in LAW.finditer(text) if LAW_SUBJECT.search(text[:law.start()]) or (re.match('^\\s*(?:This|The) Agreement\\b', text, re.I) and re.search(';\\s*it\\s+(?:shall|will)\\s+be\\s*$', text[:law.start()], re.I))))
                    for law in matches:
                        value = law.groupdict().get('named') or law['place']
                        evidence.append(text_evidence(page, start, end, 'law', {'적용 법': law_value(value)}, anchor=start + offsets[law.start()]))
                    continue
                automatic = AUTO.search(text)
                negative = NO_AUTO.search(text) or NO_RENEW.search(text)
                option = OPTIONAL_RENEW.search(text)
                application = application_notice(text)
                affirmative = AFFIRMATIVE_RENEWAL.search(text)
                if negative and (condition := re.search('\\bunless\\b', text[:negative.start()], re.I)):
                    automatic = AUTO.search(text, 0, condition.start())
                    negative = None
                    option = None
                if automatic or negative or option or application:
                    references.update(find_refs(text))
                    display_end = end
                    if idx + 1 < len(units):
                        next_start, next_end = units[idx + 1]
                        if CONDITIONAL.match(page.text[next_start:next_end]):
                            display_end = next_end
                    if negative:
                        mode = '자동 갱신 없음' if NO_AUTO.search(text) else '비갱신 명시'
                    elif affirmative:
                        mode = '조건부/선택 갱신'
                    elif automatic:
                        mode = '자동 갱신 문구 확인'
                    else:
                        mode = '조건부/선택 갱신' if application else '선택 갱신 문구 확인'
                    fields = {'갱신 방식': mode}
                    if affirmative:
                        fields['갱신 조건 문구'] = affirmative.group()
                    if (term := TERM.search(text, automatic.start() if automatic else 0)):
                        fields['갱신 기간 문구'] = term.group()
                    evidence.append(text_evidence(page, start, display_end, 'renewal', fields))
                heading = section_at(page.text, start, headers) or ''
                number = re.match('(?i)(?:section\\s+|article\\s+)?(\\d+(?:\\.\\d+)*)', heading)
                prior = normalize(page.text[units[idx - 1][0]:units[idx - 1][1]])[0] if idx else ''
                notice_rows.append((page, start, end, text, heading, number.group(1) if number else None, prior))
        for page, start, end, text, heading, number, prior in notice_rows:
            same_unit = any((row['page'] == page.number and row['start'] <= start < row['end'] and (row['fields'].get('갱신 방식') == '자동 갱신 문구 확인') for row in evidence))
            other = OTHER_TERMINATION.search(text)
            if other and (not (application_notice(text) and other.group().casefold() == 'at any time')):
                continue
            explicitly_related = bool(application_notice(text) or (NOTICE.search(text) and (re.search('\\b(?:non[- ]?renew\\w*|not\\s+(?:to\\s+)?renew)\\b', text, re.I) or not OPTIONAL_RENEW.search(text))))
            cross_reference = number in references and ('notice' in heading.lower() or METHOD.search(text))
            follows_notice = bool(re.search('^(?:\\d+\\s+)?(?:Agreement,?\\s+)?(?:which|such)\\s+notice\\b', text, re.I))
            prior_rejection = follows_notice and bool(REJECTION_NOTICE.search(prior))
            prior_application = follows_notice and bool(application_notice(prior))
            if not (same_unit or explicitly_related or cross_reference or prior_rejection or prior_application):
                continue
            fields = {}
            application = bool(application_notice(text) or prior_application)
            deadline = (APPLICATION_WINDOW.search(text) if application else None) or DEADLINE.search(text)
            if deadline:
                if application:
                    fields['신청 통지 기한 문구'] = deadline.group()
                    fields['통지 목적'] = '갱신 신청·선택'
                elif same_unit or REJECTION_NOTICE.search(text) or cross_reference or prior_rejection:
                    fields['거절 통지 기한 문구'] = deadline.group()
            if not deadline and REDACTED.search(text) and NOTICE.search(text):
                fields['수치 기한'] = '마스킹으로 미확인'
            methods = list(dict.fromkeys((match.group() for match in METHOD.finditer(text))))
            if methods:
                fields['통지 방법 문구'] = ' / '.join(methods)
            if fields:
                evidence.append(text_evidence(page, start, end, 'notice', fields))
        if question == 'law':
            for page in pages:
                for match in SCHEDULE_LAW.finditer(page.text):
                    evidence.append(text_evidence(page, match.start(), match.end(), 'law', {'적용 법': law_value(match['place']), '적용 범위': 'Schedule/표제 조항 · 적용 범위 검토 필요'}))
            for row in evidence:
                page = next((page for page in pages if page.number == row['page']))
                context = page.text[:row['end']]
                scope = row['fields'].get('적용 범위')
                if scope:
                    continue
                if re.search('(?i)(?:state[- ]specific|(?:amendment|addendum|rider)[^.]{0,160}for the state of)', context[-2500:]):
                    scope = '주별 수정 조항 · 적용 조건 검토 필요'
                elif re.search('(?i)(?:deleted|amended|substituted|replaced).{0,160}(?:section|governing law)|(?:section|governing law).{0,160}(?:deleted|amended|substituted|replaced)', context[-2500:]):
                    scope = '수정 조항 · 적용 범위 미확인'
                elif re.search('(?i)(?:provided|however).{0,100}covenants|covenants.{0,160}(?:enforced|interpreted)', row['quote']):
                    scope = '특정 조항 집행 예외 · 적용 범위 검토 필요'
                else:
                    scope = '검색 문맥의 계약 조항 · 별도 적용 조건 추론 안 함'
                row['fields']['적용 범위'] = scope
            evidence = list({(row['page'], row['anchor'], row['fields']['적용 법']): row for row in evidence}.values())
        if not evidence:
            return ('제공 사진에서 미확인', [])
        kinds = {row['kind'] for row in evidence}
        if question == 'law':
            return (evidence_presentation(question, evidence)['display_status'], evidence)
        modes = {row['fields']['갱신 방식'] for row in evidence if row['kind'] == 'renewal'}
        if modes == {'비갱신 명시'}:
            return ('비갱신 문구 확인', evidence)
        if modes == {'자동 갱신 없음'} or modes == {'선택 갱신 문구 확인'}:
            return (next(iter(modes)), evidence)
        return (evidence_presentation(question, evidence)['display_status'], evidence)
evidence_presentation = ClauseExtractor.presentation
extract_evidence = ClauseExtractor.extract
