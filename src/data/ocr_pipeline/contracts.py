"""Page contracts and source coordinate validation independent of evaluation data."""
import math
from .storage import stable_id

STATUSES={'EMPTY','NOT_DETECTED','FAILED','UNRESOLVED','NOT_APPLICABLE','SUCCESS'}

def valid_box(box,width,height):
    return isinstance(box,(list,tuple)) and len(box)==4 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in box) and 0<=box[0]<box[2]<=width and 0<=box[1]<box[3]<=height

def clip_box(box,width,height):
    if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(math.isfinite(float(v)) for v in box):return None
    result=[max(0,math.floor(box[0])),max(0,math.floor(box[1])),min(width,math.ceil(box[2])),min(height,math.ceil(box[3]))]
    return result if valid_box(result,width,height) else None

def component(status,items=None,errors=None,**extra):
    if status not in STATUSES:raise ValueError('Unknown component status')
    return {'status':status,'items':items or [],'errors':errors or [],**extra}

def error(stage,message,severity='component',kind='PROCESSING_ERROR'):
    return {'stage':stage,'message':str(message),'level':severity,'kind':kind}

def validate_page(page):
    required=['document_id','source_pdf','source_hash','page_number','source_image','source_image_sha256','width','height','dpi','config_hash']
    if any(k not in page for k in required):raise ValueError('Incomplete page provenance contract')
    if page['page_number']<1 or page['dpi']<=0 or page['width']<=0 or page['height']<=0:raise ValueError('Invalid page coordinates')
    return page

def word_ids(page,words):
    for index,word in enumerate(words):
        word.update({'native_index':index,'word_id':stable_id(page['source_hash'],page['page_number'],'word',index),'original_text':word['text']})
    return words
