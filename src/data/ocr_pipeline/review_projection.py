"""Project evidence-bound review onto existing source geometry, never reference regions."""
from copy import deepcopy
from difflib import SequenceMatcher
import unicodedata
from .geometry import union

REVIEWED='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT'

def normalized(value):return ' '.join(unicodedata.normalize('NFC',value).split())

def boundaries_preserved(before,after):
    a,b=normalized(before),normalized(after)
    return all(tag=='equal' or not any(c.isspace() for c in a[i:j]+b[k:l])
        for tag,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes())

def project(page,block,record):
    ids=block['source_word_ids'];scope=set(ids)
    words=[w for w in page['recognition_words'] if set(w['source_word_ids'])&scope]
    if not words:return [],{'mode':'no_native_words','subregion_scoring':'LIMITED'}
    native=[w for w in page['raw_words'] if w['word_id'] in scope]
    source={w['word_id']:w for w in native};ordered=[w['word_id'] for w in native]
    alignment=record.get('source_alignment')
    if alignment is not None:
        if alignment.get('verification_status')!=REVIEWED:raise ValueError('Source alignment must be explicitly source-reviewed')
        spans=alignment.get('spans',[])
        flattened=[]
        for span in spans:
            keys=span.get('source_word_ids',[])
            if not keys or not isinstance(span.get('text'),str) or 'bbox' in span:raise ValueError('Alignment needs existing source IDs and text, not supplied geometry')
            flattened.extend(keys)
        if flattened!=ordered:raise ValueError('Alignment must partition the complete ordered source span without gaps or duplicates')
        if normalized(' '.join(s['text'] for s in spans))!=normalized(record['after']):raise ValueError('Alignment text does not preserve complete reviewed content')
        mode='explicit_source_spans'
    else:
        tokens=record['after'].split()
        # Equal ordered token counts plus the verified complete-unit transcription support
        # positional substitutions. Existing multi-token/merged words are not guessed apart.
        unambiguous=(record.get('alignment_mode')!='complete_unit' and len(tokens)==len(words) and
            all(len(w['text'].split())==1 and len(w['source_word_ids'])==1 for w in words) and
            [i for w in words for i in w['source_word_ids']]==ordered and
            normalized(' '.join(w['text'] for w in words))==normalized(record['before']) and
            boundaries_preserved(record['before'],record['after']))
        if unambiguous:
            result=[deepcopy(w)|{'text':t,'verification_status':REVIEWED,'projection_scope':'source_word'} for w,t in zip(words,tokens)]
            return result,{'mode':'review_supported_one_to_one','subregion_scoring':'SOURCE_WORD_GEOMETRY'}
        projection=deepcopy(words[0]);projection.update(text=record['after'],source_word_ids=list(ids),
            bbox=list(block['bbox']),verification_status=REVIEWED,projection_scope='complete_source_unit',subregion_scoring='LIMITED')
        return [projection],{'mode':'complete_source_unit','subregion_scoring':'LIMITED',
            'reason':'No reliable token/span alignment; no inferred internal bounding boxes'}
    result=[]
    for span in spans:
        keys=span['source_word_ids']
        original=next(w for w in words if keys[0] in w['source_word_ids'])
        projection=deepcopy(original);projection.update(text=span['text'],source_word_ids=list(keys),
            bbox=list(source[keys[0]]['bbox']) if len(keys)==1 else union([source[i]['bbox'] for i in keys]),
            verification_status=REVIEWED,projection_scope='source_word' if len(keys)==1 and len(span['text'].split())==1 else 'explicit_source_span')
        if projection['projection_scope']=='explicit_source_span':projection['subregion_scoring']='LIMITED_WITHIN_SPAN'
        result.append(projection)
    return result,{'mode':mode,'subregion_scoring':'SOURCE_SPANS_ONLY'}
