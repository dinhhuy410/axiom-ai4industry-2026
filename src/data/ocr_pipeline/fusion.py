"""Canonical ownership for arbitrary lists of new table, formula and figure candidates."""
from collections import Counter,defaultdict
from copy import deepcopy
import re
from .storage import stable_id
from .geometry import union,center_inside,normalized_box,column_order
from .risk import risk_for_word,safe_spacing,native_lines,route_alerts
from .contracts import validate_page

def new_block(page,kind,key,bbox,raw,selected,payload=None):
    return {'block_id':stable_id(page['source_hash'],page['page_number'],kind,key),'page_number':page['page_number'],
      'content_type':kind,'bbox':bbox,'bbox_normalized':normalized_box(bbox,page['width'],page['height']),
      'coordinate_space':'source_300dpi_pixels_xyxy','reading_order':None,'source_word_ids':[],'raw_content':raw,'selected_content':selected,
      'candidate_content':[],'structured_payload':payload,'source_references':[{'image':page['source_image'],'sha256':page['source_image_sha256'],'bbox':bbox,'word_ids':[]}],
      'extraction_method':'generic_fresh_page_extraction','validation_flags':[],'verification_status':'UNRESOLVED' if kind not in {'text','page_number'} else 'RAW_OCR',
      'correction_history':[],'index_eligibility':False,'gate_status':'NEEDS_REVIEW','risk_priority':'P0' if kind in {'formula','table_cell','figure'} else None,'parent_id':None}

def fuse(page,raw_words,fast_words,components,config,dictionary_terms=(),line_alerts=None):
    validate_page(page);raw=deepcopy(raw_words);recognized=[];audit=[];claimed=set();blocks=[]
    for original in raw:
        parts=safe_spacing(original,fast_words)
        if parts:
            for index,part in enumerate(parts):
                part.update({'word_id':original['word_id']+'_part_'+str(index),'source_word_ids':[original['word_id']],
                  'original_text':original['text'],'verification_status':'AUTOMATICALLY_CORRECTED','native_index':original['native_index'],'line':original['line']})
                recognized.append(part)
            audit.append({'source_word_ids':[original['word_id']],'before':original['text'],'after':' '.join(p['text'] for p in parts),
              'method':'letter_preserving_native_spacing','verification_status':'AUTOMATICALLY_CORRECTED','human_verified':False})
        else:recognized.append(deepcopy(original)|{'source_word_ids':[original['word_id']],'verification_status':'RAW_OCR'})
    def claim(block,explicit=None):
        ids=explicit if explicit is not None else [w['word_id'] for w in raw if center_inside(w['bbox'],block['bbox'])]
        ids=[i for i in ids if i not in claimed];block['source_word_ids']=ids;claimed.update(ids)
        block['raw_content']=' '.join(w['text'] for w in raw if w['word_id'] in set(ids));block['source_references'][0]['word_ids']=ids
        blocks.append(block);return block
    for table in components['tables']['items']:
        payload=deepcopy(table);parent=new_block(page,'table',table['candidate_id'],table['bbox'],'','Source table with unresolved cells',payload)
        parent['risk_priority']='P0';parent['validation_flags']=['table_source_review_required']
        for cell in payload['cells']:
            child=claim(new_block(page,'table_cell',cell['cell_id'],cell['bbox'],cell.get('raw_ocr',''),cell.get('text'),cell),[] if cell.get('status')=='FAILED' else None)
            child['parent_id']=parent['block_id'];child['candidate_content']=cell.get('alternatives',[]);child['validation_flags']=['unverified_table_value_or_condition']
            cell['unified_block_id']=child['block_id']
        parent=claim(parent)
        if not payload['cells']:parent['validation_flags'].append('table_structure_unresolved')
    for formula in components['formulas']['items']:
        payload=deepcopy(formula)|{'selected_latex':formula.get('raw_latex'),'selected_tree':formula.get('tree')}
        block=claim(new_block(page,'formula',formula['candidate_id'],formula['bbox'],'',formula.get('raw_latex'),payload))
        block['candidate_content']=formula['candidates'];block['validation_flags']=['formula_not_source_verified',*formula.get('validation_flags',[])]
    for figure in components['figures']['items']:
        payload=deepcopy(figure)|{'source_image':page['source_image']}
        block=claim(new_block(page,'figure',figure['candidate_id'],figure['bbox'],'','Original figure image; graph relations unresolved',payload))
        block['candidate_content']=figure.get('labels',[]);block['validation_flags']=['graph_relations_not_supported']
        caption=figure.get('caption')
        if caption:
            child=claim(new_block(page,'caption',figure['candidate_id']+'_caption',caption['bbox'],caption['text'],caption['text']))
            child['parent_id']=block['block_id'];child['risk_priority']='P1';child['verification_status']='RAW_OCR';child['validation_flags']=['caption_association_unverified']
    for line in native_lines(raw):
        remaining=[w for w in line['words'] if w['word_id'] not in claimed]
        if not remaining:continue
        ids=[w['word_id'] for w in remaining];selected=' '.join(w['text'] for w in recognized if set(w['source_word_ids'])&set(ids));box=union([w['bbox'] for w in remaining])
        kind='page_number' if selected.strip().isdigit() and (box[1]<.08*page['height'] or box[1]>.96*page['height']) else 'text'
        claim(new_block(page,kind,[line['line_key'],remaining[0]['native_index']],box,line['text'],selected),ids)
    indices={w['word_id']:w['native_index'] for w in raw}
    def order(block):
        ids=block['source_word_ids'] or [i for b in blocks if b['parent_id']==block['block_id'] for i in b['source_word_ids']]
        return (min(indices[i] for i in ids) if ids else sum(w['bbox'][1]<block['bbox'][1] for w in raw),block['bbox'][1],block['bbox'][0],block['block_id'])
    blocks.sort(key=order)
    blocks=column_order(blocks,page['width'])
    for index,block in enumerate(blocks):block['reading_order']=index
    context={w['word_id']:line['text'] for line in native_lines(raw) for w in line['words']}
    layout=components['layout'].get('items',[])
    def role(w):return 'heading' if any(r['label'] in {'paragraph_title','doc_title'} and center_inside(w['bbox'],r['bbox']) for r in layout) else None
    risks={w['word_id']:risk_for_word(w,fast_words,context[w['word_id']],dictionary_terms,role(w)) for w in raw}
    if line_alerts is None:
        from .detector import detect
        line_alerts=detect(raw,fast_words,page['width'],page['height'],layout)
    unmapped=route_alerts(raw,risks,line_alerts,dictionary_terms)
    for block in blocks:
        if block['content_type'] not in {'caption','text'}:continue
        atomic=[i for i in block['source_word_ids'] if risks[i]['severity']=='P0']
        if atomic:
            block['risk_priority']='P0';block['validation_flags']=sorted(set(block['validation_flags']+['atomic_critical_risk']))
            block['atomic_risk_word_ids']=atomic
    for change in audit:
        for i in change['source_word_ids']:risks[i]['resolved_by_machine_candidate']=True
    if components['layout']['status']=='FAILED':
        for risk in risks.values():risk['severity']=risk['severity'] or 'P1';risk['reasons'].append('layout_failed_unverified_scope')
    counts=Counter(i for b in blocks for i in b['source_word_ids'])
    if set(counts)!={w['word_id'] for w in raw} or any(n!=1 for n in counts.values()):raise ValueError('Source word ownership/provenance failure')
    result=deepcopy(page)|{'raw_words':raw,'recognition_words':recognized,'word_risks':risks,'blocks':blocks,
      'layout_metadata':components['layout'],'raw_word_count':len(raw),'claimed_word_count':len(claimed),
      'components':components,'line_alerts':deepcopy(line_alerts),'unmapped_line_alerts':unmapped,'correction_audit':audit,'errors':[e for c in components.values() for e in c.get('errors',[])]}
    return {'schema':'generic_unified_document_v1','document_id':page['document_id'],'source_hash':page['source_hash'],
      'source':{'pdf':page['source_pdf'],'sha256':page['source_hash']},'pages':[result],'raw_word_count':len(raw),'variant':'automatic'}
