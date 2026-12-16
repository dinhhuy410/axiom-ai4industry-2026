"""Apply explicit source review and tightly constrained whitespace candidates."""
from copy import deepcopy
import difflib
import re
import unicodedata
from .geometry import iou,center_inside,union
from collections import defaultdict
def native_lines(words):
    grouped=defaultdict(list)
    for word in words:grouped[tuple(word["line"])].append(word)
    return [{"text":" ".join(w["text"] for w in ws),"bbox":union([w["bbox"] for w in ws]),"words":ws,"line_key":list(key),"first_index":min(w["native_index"] for w in ws)} for key,ws in grouped.items()]


def lexical(value):return re.sub(r'^\W+|\W+$','',unicodedata.normalize('NFC',value)).casefold()
def accent_base(value):return ''.join(c for c in unicodedata.normalize('NFD',lexical(value)) if not unicodedata.combining(c))

def risk_for_word(word,fast,context,dictionary_terms=(),role=None):
    best=max(fast,key=lambda w:iou(word['bbox'],w['bbox'])) if fast else None
    overlap=iou(word['bbox'],best['bbox']) if best else 0
    other=best['text'] if best and overlap>=.3 else None
    raw=word['text'];reasons=[];severity=None
    known={lexical(t) for t in dictionary_terms if t.isalpha() and len(t)>=4}
    token=lexical(raw)
    if len(token)>=4 and token not in known and any(accent_base(token)==accent_base(t) for t in known):
        severity='P1';reasons.append('independent_dictionary_diacritic_risk')
    if role=='heading' and other and lexical(other)!=token and accent_base(other)==accent_base(token):
        severity='P1';reasons.append('heading_diacritic_disagreement')
    if re.search(r'\d[OIlQ](?=\W|$)|\ufffd',raw):severity='P0';reasons.append('critical_numeric_symbol_risk')
    if re.search(r'\btừ\s+[OIl]\s+tới\b',context) and raw in {'O','I','l'}:
        severity='P0';reasons.append('letter_in_numeric_range')
    if other and other!=raw:
        number=lambda s:re.findall(r'\d+(?:[.,]\d+)*',s)
        symbols=lambda s:tuple(c for c in s if c in 'Ωµμ≤≥-−*/^_')
        if (number(raw) or number(other)) and (number(raw)!=number(other) or symbols(raw)!=symbols(other)):
            severity='P0';reasons.append('numeric_or_unit_disagreement')
        elif any(len(raw)>=4 and raw.casefold()!=term.casefold() and difflib.SequenceMatcher(None,raw.casefold(),term.casefold()).ratio()>=.8 for term in dictionary_terms if term.isalpha() and len(term)>=4):
            severity=severity or 'P1';reasons.append('technical_accent_risk')
        else:
            severity=severity or 'P2';reasons.append('localized_text_disagreement')
    if word['confidence']<50:
        severity=severity or 'P2';reasons.append('very_low_confidence')
    elif word['confidence']<75:
        severity=severity or 'P3';reasons.append('weak_confidence_signal')
    return {'severity':severity,'reasons':reasons,'alternative':other,'confidence_is_accuracy':False}

def route_alerts(words,risks,alerts,dictionary_terms=()):
    """Keep all source-bound alerts, independently of the selective inference budget."""
    from .detector import distorted_token,TECHNICAL_TERMS,VIETNAMESE_TERMS
    unmapped=[];known={lexical(t) for t in dictionary_terms}
    anchors=known|{lexical(t) for t in TECHNICAL_TERMS+VIETNAMESE_TERMS}
    for alert in alerts:
        matches=[w for w in words if w['native_index'] in alert.get('word_indices',[])]
        if not matches:unmapped.append(alert);continue
        for word in matches:
            risk=risks[word['word_id']]
            risk.setdefault('signal_provenance',[]).append({'source':'line_detector','alert_id':alert['id'],'bbox':alert['bbox'],'word_id':word['word_id'],'reasons':alert['reasons']})
            suspects=alert.get('suspect_word_indices')
            suspect=word['native_index'] in suspects if suspects is not None else distorted_token(word['text'])
            token=lexical(word['text'])
            # Edit distance alone also flags legitimate common words and protocol suffixes.
            # Require an independent diacritic/confusable anchor before changing eligibility.
            anchored=any(accent_base(token)==accent_base(t) for t in anchors) or (
                any(c.isdigit() for c in token) and token.translate(str.maketrans({'0':'o','1':'i'})) in anchors)
            if 'possible_technical_or_diacritic_distortion' in alert['reasons'] and suspect and token not in anchors and (anchored or risk['severity']=='P1'):
                risk['severity']=risk['severity'] if risk['severity'] in {'P0','P1'} else 'P1'
                risk['reasons']=sorted(set(risk['reasons']+['line_technical_distortion_corroboration']))
            elif set(alert['reasons'])&{'missing_or_extra_character_risk','possible_omitted_heading','duplicate_line_or_caption'}:
                risk['severity']=risk['severity'] if risk['severity'] in {'P0','P1'} else 'P1'
                risk['reasons']=sorted(set(risk['reasons']+['source_bound_line_alert']))
    return unmapped

def safe_spacing(word,fast):
    if not word['text'].isalpha():return None
    parts=[w for w in fast if center_inside(w['bbox'],word['bbox'])]
    if len(parts)!=2 or not all(w['text'].isalpha() for w in parts):return None
    if ''.join(w['text'] for w in parts)!=word['text']:return None
    if parts[1]['bbox'][0]-parts[0]['bbox'][2]<3:return None
    if iou(union([w['bbox'] for w in parts]),word['bbox'])<.6:return None
    return deepcopy(parts)
