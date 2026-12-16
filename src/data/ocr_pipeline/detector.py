"""Flag geometric and textual risks without ground truth or automatic correction."""
from collections import defaultdict
import difflib
import re
import unicodedata
from .geometry import union,intersect as intersection,area,iou

TECHNICAL_TERMS = ('Ethernet','Modbus','PROFIBUS','PROFINET','DeviceNet','CANopen','RS-232','RS-485','CSMA/CD','CSMA/CA')
VIETNAMESE_TERMS = ('truyền','thông','mạng','trường','điều','khiển','điện','tần','số','đồng','bộ')

def normalized(text):
    return ' '.join(unicodedata.normalize('NFC',text).split())

def distorted_token(text):
    known={term.casefold() for term in TECHNICAL_TERMS+VIETNAMESE_TERMS}
    return any(len(token)>=4 and token.casefold() not in known and
        difflib.SequenceMatcher(None,token.casefold(),term.casefold()).ratio()>=.82
        for token in re.findall(r'[\w/-]+',text) for term in TECHNICAL_TERMS+VIETNAMESE_TERMS)

def lines(words):
    grouped = defaultdict(list)
    for word in words:
        grouped[tuple(word['line'])].append(word)
    return [{'id':f'line_{i:04d}','words':ws,'text':normalized(' '.join(w['text'] for w in ws)),
        'bbox':union([w['bbox'] for w in ws]),'native_index':min(w['native_index'] for w in ws)} for i,ws in enumerate(grouped.values())]

def detect(primary,alternate,width,height,layout=None):
    """Return all flagged lines; confidence and agreement remain risk signals only."""
    source_lines,other_lines = lines(primary),lines(alternate)
    flags = []
    for line in source_lines:
        text = line['text']
        reasons = []
        if any(w['confidence']<75 for w in line['words']):
            reasons.append('low_confidence_word')
        candidates = [r for r in other_lines if intersection(line['bbox'],r['bbox'])/max(1,min(area(line['bbox']),area(r['bbox'])))>.35]
        compared = normalized(' '.join(r['text'] for r in candidates))
        if candidates and compared!=text:
            reasons.append('fast_best_disagreement')
        if re.search(r'\d[OIlQ](?=\W|$)|\d\s*[≤≥]\s*[≤≥]|\ufffd',text):reasons.append('critical_numeric_symbol_risk')
        if re.search(r'(?:\d[.,]?\d*\s*[OoIl]|[OoIl]\s*\d|\d\s*(?:Ω|µ|μ|u)[A-Za-z]?)',text):
            reasons.append('numeric_unit_or_confusable_symbol')
        if re.search(r'(?<!\w)[+-]?\d{2,}(?:[.,]\d+)?(?:\s*[A-Za-zΩµμ%/]+)?',text):
            reasons.append('numeric_unit_review')
        if re.match(r'^[Hh#][iìíịỉĩ]nh\s+\d',text):
            reasons.append('caption_text_review')
        if any(c in text for c in ['\ufffd','□','�']) or any(unicodedata.category(c)=='Cc' for c in text):
            reasons.append('missing_or_extra_character_risk')
        if any(unicodedata.combining(c) for c in unicodedata.normalize('NFC',text)):
            reasons.append('unusual_combining_mark')
        for token in re.findall(r'[\w/-]+',text):
            if len(token)<4:
                continue
            for term in TECHNICAL_TERMS+VIETNAMESE_TERMS:
                if token.casefold()!=term.casefold() and difflib.SequenceMatcher(None,token.casefold(),term.casefold()).ratio()>=.82:
                    reasons.append('possible_technical_or_diacritic_distortion')
                    break
        for earlier in source_lines:
            if earlier['native_index']>=line['native_index']:
                break
            if len(text)>15 and earlier['text']==text:
                reasons.append('duplicate_line_or_caption')
                break
        if reasons:
            flags.append({k:v for k,v in line.items() if k!='words'}|{'reasons':sorted(set(reasons)),
                'alternate_text':compared,'word_indices':[w['native_index'] for w in line['words']],
                'suspect_word_indices':[w['native_index'] for w in line['words'] if distorted_token(w['text'])],
                'status':'NEEDS_REVIEW','automatic_correction':False})
    for region in layout or []:
        if region['label'] not in {'paragraph_title','doc_title'}:
            continue
        b = region['bbox']
        overlap = [r for r in source_lines if intersection(r['bbox'],b)/max(1,area(r['bbox']))>.5]
        if not overlap:
            flags.append({'id':region['region_id'],'bbox':b,'text':'','word_indices':[],
                'native_index':None,'reasons':['possible_omitted_heading'],'status':'NEEDS_REVIEW',
                'automatic_correction':False,'alternate_text':''})
    # Missing headings visible in an alternate OCR are candidates, never accepted automatically.
    for other in other_lines:
        if not re.match(r'^\d+(?:\.\d+){0,4}\s+\D',other['text']):
            continue
        if other['bbox'][1]>.35*height:
            continue
        if any(intersection(other['bbox'],r['bbox'])/max(1,area(other['bbox']))>.3 for r in source_lines):
            continue
        flags.append({'id':'alternate_'+other['id'],'bbox':other['bbox'],'text':'','alternate_text':other['text'],
            'word_indices':[],'native_index':None,'reasons':['possible_omitted_heading'],'status':'NEEDS_REVIEW','automatic_correction':False})
    return flags
