"""Source-derived regions and explicit empty/failure candidates for any page."""
from copy import deepcopy
import math,re,time
from PIL import Image,ImageOps
from .storage import sha,stable_id
from .contracts import component,error,clip_box
from .geometry import center_inside,area,intersect,iou,union
from .risk import native_lines
from .latex_syntax import flags

def crop(page,box,store,name,border=0,gray=False):
    valid=clip_box(box,page['width'],page['height'])
    if valid is None:raise ValueError('Invalid source crop coordinates')
    path=store.path(name)
    with Image.open(page['source_image']) as source:
        image=source.crop(valid)
        if gray:image=image.convert('L')
        if border:image=ImageOps.expand(image,border=border,fill='white')
        image.save(path,dpi=(page['dpi'],page['dpi']))
    return {'image':str(path),'image_sha256':sha(path),'bbox':valid,
      'coordinate_transform':{'scale_to_source':[1,1],'offset_in_source':[valid[0]-border,valid[1]-border]},
      'source_image':page['source_image'],'source_image_sha256':page['source_image_sha256']}

def normalize_layout(payload,page):
    valid=[];errors=[]
    for raw in payload.get('boxes',[]):
        box=clip_box(raw.get('coordinate',raw.get('bbox')),page['width'],page['height'])
        if box is None:errors.append(error('layout','Invalid model bounding box',kind='INVALID_CROP'));continue
        valid.append({'region_id':stable_id(page['source_hash'],page['page_number'],'layout',[raw['label'],box]),
          'label':raw['label'],'score':float(raw.get('score',0)),'bbox':box,'coordinate_space':'source_300dpi_pixels_xyxy'})
    return component('SUCCESS' if valid else 'NOT_DETECTED',valid,errors)

def deduplicate(regions,threshold=.8):
    selected=[]
    for region in sorted(regions,key=lambda r:(-r.get('score',0),r['bbox'])):
        if any(intersect(region['bbox'],p['bbox'])/max(1,min(area(region['bbox']),area(p['bbox'])))>threshold for p in selected):continue
        selected.append(region)
    return sorted(selected,key=lambda r:(r['bbox'][1],r['bbox'][0],r.get('label','')))

def formula_regions(page,words,layout,config):
    layout_regions=deduplicate([r for r in layout if r['label']=='formula'],config['formula_iou_dedup'])
    result=[r|{'roi_strategy':'layout_formula','confidence_basis':'independent_detector'} for r in layout_regions]
    for line in native_lines(words):
        text=line['text']
        signal=bool(re.search(r'[=≤≥∑Σ√]',text) and re.search(r'[A-Za-zΑ-ω]',text))
        if not signal:continue
        if any(r['label'] in {'table','image','figure','chart'} and intersect(line['bbox'],r['bbox'])/max(1,area(line['bbox']))>.8 for r in layout):continue
        if any(intersect(line['bbox'],r['bbox'])/max(1,area(line['bbox']))>.5 for r in result):continue
        anchors=[i for i,w in enumerate(line['words']) if re.search(r'[=≤≥∑Σ√]',w['text'])]
        selected=[]
        for i in anchors:
            lo=hi=i
            math_token=lambda t:bool(re.fullmatch(r'[A-Za-zΑ-ω0-9_{}().,+*/^=≤≥∑Σ√−-]+',t)) and (len(t)==1 or bool(re.search(r'\d|[=≤≥_/^{}()+*-]',t)) or t in {'sin','cos','log','ln','lim'} or bool(re.fullmatch(r'[A-Z][A-Za-z]?',t)))
            while lo and math_token(line['words'][lo-1]['text']):lo-=1
            while hi+1<len(line['words']) and math_token(line['words'][hi+1]['text']):hi+=1
            selected+=line['words'][lo:hi+1]
        box=union([w['bbox'] for w in selected]) if selected else line['bbox']
        result.append({'label':'formula','score':0.,'bbox':box,'roi_strategy':'ocr_math_line',
          'confidence_basis':'unverified OCR mathematical signal; inline/missed formulas may remain undetected'})
    return result

def select_formula(candidates):
    nonempty=[c for c in candidates if c.get('raw_latex','').strip()]
    selected=next((c for c in nonempty if flags(c['raw_latex'])[0] is not None),nonempty[0] if nonempty else None)
    return {'status':'UNRESOLVED' if selected else 'EMPTY','selected':selected,
      'reason':'Syntax-supported candidate preferred; source verification still required' if selected else 'No nonempty formula candidate; source image retained'}

def extract_formulas(page,words,layout,backend,store,config):
    records=[];errors=[];regions=formula_regions(page,words,layout,config)
    for index,region in enumerate(regions):
        box=region['bbox'];identifier=stable_id(page['source_hash'],page['page_number'],'formula',box)
        record={'candidate_id':identifier,'page':page['page_number'],'bbox':box,'roi_strategy':region['roi_strategy'],
          'candidates':[],'verification_status':'UNRESOLVED','status':'UNRESOLVED','raw_latex':None,'tree':None}
        try:
            evidence=crop(page,box,store,f'formula/{identifier}/input.png',config['formula_padding'],True);record['evidence']=evidence
            if index>=config['formula_limit']:
                record['error']='Formula inference resource limit reached; candidate still preserved for review'
            else:
                result=backend.call('formula',evidence['image'],identifier);raw=result['payload'].get('rec_formula','')
                context=' '.join(w['text'] for w in words if center_inside(w['bbox'],box));tree,warnings=flags(raw,context) if raw else (None,['empty_formula_output'])
                record['candidates'].append({'raw_latex':raw,'tree':tree,'validation_flags':warnings,'evidence':evidence,
                  'source':'fresh_padded_gray_PP-FormulaNet-S','inference_seconds':result.get('inference_seconds')})
                if tree is None and config.get('formula_retry_limit',1)>0:
                    retry=crop(page,box,store,f'formula/{identifier}/retry.png',config['formula_padding']*2,True)
                    with Image.open(retry['image']) as im:enlarged=im.resize((im.width*2,im.height*2));enlarged.save(retry['image'],dpi=(page['dpi']*2,page['dpi']*2))
                    retry['image_sha256']=sha(retry['image']);retry['coordinate_transform']['scale_to_source']=[.5,.5]
                    alternate=backend.call('formula',retry['image'],identifier+'_retry')['payload'].get('rec_formula','')
                    alt_tree,alt_warnings=flags(alternate,context) if alternate else (None,['empty_formula_output'])
                    record['candidates'].append({'raw_latex':alternate,'tree':alt_tree,'validation_flags':alt_warnings,'evidence':retry,'source':'fresh_scaled_formula_retry'})
                selected=select_formula(record['candidates']);record.update({'status':selected['status'],'selection_reason':selected['reason']})
                if selected['selected']:record.update({k:selected['selected'][k] for k in ['raw_latex','tree','validation_flags']})
        except Exception as failure:
            record['status']='FAILED';record['error']=str(failure);errors.append(error('formula',failure))
        records.append(record)
    return component('NOT_DETECTED' if not regions else 'FAILED' if records and all(r['status']=='FAILED' for r in records) else 'UNRESOLVED',records,errors,
      detection_limitations='Layout and OCR math-line signals may miss inline or poorly recognized formulas; NOT_DETECTED is not proof of absence')

def extract_figures(page,words,layout,store,ocr_callback):
    records=[];errors=[];regions=deduplicate([r for r in layout if r['label'] in {'image','figure','chart'}]);lines=native_lines(words)
    captions=[line for line in lines if re.match(r'^\s*(?:[Hh#][iìíịỉĩ]nh|Hinh|Fig(?:ure)?\.?)\s+\d',line['text'],re.I)]
    used_captions=set()
    for region in regions:
        box=region['bbox'];identifier=stable_id(page['source_hash'],page['page_number'],'figure',box)
        try:
            evidence=crop(page,box,store,f'figure/{identifier}/source.png');labels=[w for w in words if center_inside(w['bbox'],box)]
            sparse=ocr_callback(evidence['image'],f'figure/{identifier}/sparse',psm=11,offset=box[:2])
            distance=lambda line:min(abs(line['bbox'][1]-box[3]),abs(box[1]-line['bbox'][3]))
            possible=[line for line in captions if tuple(line['line_key']) not in used_captions and (line['bbox'][1]>=box[3]-20 or line['bbox'][3]<=box[1]+20) and distance(line)<250
              and max(0,min(box[2],line['bbox'][2])-max(box[0],line['bbox'][0]))>.25*min(box[2]-box[0],line['bbox'][2]-line['bbox'][0])]
            possible=[line for line in possible if not any(other is not region and other['bbox'][0]<= (line['bbox'][0]+line['bbox'][2])/2 <=other['bbox'][2] and min(abs(line['bbox'][1]-other['bbox'][3]),abs(other['bbox'][1]-line['bbox'][3]))<distance(line) for other in regions)]
            caption=min(possible,key=lambda line:(distance(line),line['first_index'])) if possible else None
            if caption:used_captions.add(tuple(caption['line_key']))
            records.append({'candidate_id':identifier,'page':page['page_number'],'bbox':box,'evidence':evidence,'caption':caption,
              'labels':sparse.get('words') or labels,'whole_page_label_candidates':labels,'graph':{'nodes':[],'edges':[],'status':'NOT_SUPPORTED'},
              'status':'UNRESOLVED','verification_status':'UNRESOLVED','relation_status':'NOT_SUPPORTED',
              'caption_status':'UNRESOLVED' if caption else 'NOT_DETECTED','label_ocr_status':sparse['status']})
        except Exception as failure:
            records.append({'candidate_id':identifier,'page':page['page_number'],'bbox':box,'status':'FAILED','error':str(failure),
              'verification_status':'UNRESOLVED','graph':{'nodes':[],'edges':[],'status':'NOT_SUPPORTED'},'labels':[],'caption':None})
            errors.append(error('figure',failure))
    return component('NOT_DETECTED' if not regions else 'FAILED' if all(r['status']=='FAILED' for r in records) else 'UNRESOLVED',records,errors)
