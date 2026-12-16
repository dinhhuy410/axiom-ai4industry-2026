"""Conservative, lineage-preserving corpus normalization and review structuring."""
from collections import Counter,defaultdict
from copy import deepcopy
import re,unicodedata
import statistics
from ocr_pipeline.risk import native_lines
from pathlib import Path
from ocr_pipeline.storage import canonical
from ocr_pipeline.geometry import center_inside
from ocr_pipeline.eligibility import eligible,validate_export
from ocr_pipeline.review import apply_review
from reading_groups import prediction_groups

def normalize(text):
    """NFC/whitespace only; opaque controls and technical glyphs are never guessed away."""
    if text is None:return None,[]
    flags=['control_character_requires_review'] if any(unicodedata.category(c) in {'Cc','Cf'} and not c.isspace() for c in text) else []
    return ' '.join(unicodedata.normalize('NFC',text).split()),flags

def bundle(items,blocks):
    groups={};parents=list(range(len(items)))
    def find(i):
        while parents[i]!=i:parents[i]=parents[parents[i]];i=parents[i]
        return i
    for i,item in enumerate(items):
        b=blocks[item['block_id']];keys=[]
        if b['content_type'] in {'table_cell','caption'}:keys.append(b.get('parent_id') or b['block_id'])
        elif b['content_type'] in {'figure','formula'}:keys.append(b['block_id'])
        else:keys+=item.get('semantic_unit_ids',[]) or [b['block_id']]
        for key in keys:
            if key in groups:parents[find(i)]=find(groups[key])
            else:groups[key]=i
    result=defaultdict(list)
    for i,item in enumerate(items):result[find(i)].append(item)
    return [{'bundle_id':'bundle_'+canonical(sorted(x['item_id'] for x in group))[:20],
        'item_ids':sorted(x['item_id'] for x in group),'block_ids':sorted({x['block_id'] for x in group}),
        'priority':min(x['severity'] for x in group),'eligibility_changed':False,
        'instruction':'Inspect shared context; decide each source unit independently, never approve a whole parent implicitly'} for group in result.values()]

def heading_candidates(page):
    result=[];words=page['recognition_words']
    regions=list(page.get('layout_metadata',{}).get('items',[]))
    median=statistics.median([w['bbox'][3]-w['bbox'][1] for w in words]) if words else 0
    # Large source-native chapter titles may have been omitted by the layout detector.
    for line in native_lines(words):
        box=line['bbox']
        if re.match(r'^Chương\s*\d+\s*:',line['text'],re.I) and box[1]<page['height']*.35 and box[3]-box[1]>=median*1.35:
            if not any(center_inside(box,r['bbox']) for r in regions if r['label'] in {'paragraph_title','doc_title'}):regions.append({'label':'doc_title','bbox':box})
    for region in regions:
        if region['label'] not in {'paragraph_title','doc_title'}:continue
        selected=[w for w in words if center_inside(w['bbox'],region['bbox'])]
        text=' '.join(w['text'] for w in selected)
        if not text:continue
        chapter=re.match(r'^Chương\s*(\d+)\s*[:.]?',text,re.I)
        numbered=re.match(r'^(\d+(?:\.\d+){1,4})\s+',text)
        glossary=bool(re.search(r'\b(bảng tra|thuật ngữ|glossary)\b',text,re.I))
        if chapter or numbered or glossary:
            result.append({'heading_id':'heading_'+canonical([page['source_hash'],page['page_number'],region['bbox'],text])[:20],
                'page':page['page_number'],'bbox':region['bbox'],'text':text,'number':chapter[1] if chapter else numbered[1] if numbered else None,
                'level':1 if chapter or glossary else len(numbered[1].split('.')),
                'role':'chapter' if chapter else 'glossary' if glossary else 'section','verification':'INFERRED_REQUIRES_SOURCE_REVIEW',
                'source_word_ids':list(dict.fromkeys(i for w in selected for i in w['source_word_ids']))})
    return result

def review_classification(block,item):
    kind=block['content_type']
    if kind=='figure':return 'graph_evidence_missing'
    if kind=='formula':return 'formula_source_or_structure_unverified'
    if kind=='table_cell':return 'table_value_header_condition_unverified'
    if kind=='caption':return 'caption_association_or_text_unverified'
    if set(item['reasons'])<={'weak_confidence_signal','localized_text_disagreement','very_low_confidence'}:return 'signal_only_not_proof_of_OCR_error'
    return 'technical_source_review_required'

def analyze(page,gated):
    validate_export(gated);blocks={b['block_id']:b for b in gated['document']['pages'][0]['blocks']};items=[]
    for q in gated['review_queue']['items']:
        item=deepcopy(q);item['item_id']='review_'+canonical([page['source_hash'],page['page_number'],q])[:20]
        item['classification']=review_classification(blocks[q['block_id']],q)
        item['source_image']=page['source_image'];item['source_image_sha256']=page['source_image_sha256']
        item['dependencies']=blocks[q['block_id']].get('context_dependencies',[])
        folder=Path(page['source_image']).parent
        item['evidence_candidates']={name:str(folder/name) for name in ['ocr/best/result.json','ocr/fast/result.json','selective_reocr.json','components.json']}
        item['evidence_policy']='OCR candidates/consensus are suggestions, not source verification'
        items.append(item)
    groups=prediction_groups(page);interleaved=[]
    for i,a in enumerate(groups):
        for b in groups[i+1:]:
            if a['first_order'] is not None and b['first_order'] is not None and not (a['last_order']<b['first_order'] or b['last_order']<a['first_order']):interleaved.append([a['id'],b['id']])
    return {'page':page['page_number'],'native_words':len(page['raw_words']),
        'accepted_export_words':gated['coverage']['accepted_export_word_count'],'review_items':items,'bundles':bundle(items,blocks),
        'headings':heading_candidates(page),'block_types':dict(Counter(b['content_type'] for b in blocks.values())),
        'printed_page_candidates':[b['selected_content'] for b in blocks.values() if b['content_type']=='page_number'],
        'reading_order':{'source':'immutable production block order','interleaved_native_groups':interleaved,'visual_verification':'NOT_VERIFIED'}}

def clean_page(document,gated,config_hash,snapshot_hash,records=(),dictionary=(),noise=()):
    """Only explicit new source review may alter canonical eligibility."""
    doc=deepcopy(document);result=deepcopy(gated);corrections=[]
    if records:doc,result,corrections=apply_review(doc,records,snapshot_hash,config_hash)
    validate_export(result);page=result['document']['pages'][0];analysis=analyze(page,result);transforms=[];blocks=[];units=[]
    dictionary={unicodedata.normalize('NFC',t).casefold():t for t in dictionary}
    for b in page['blocks']:
        text=b['selected_content'];clean,flags=normalize(text) if b['content_type'] in {'text','caption','page_number'} else (text,[])
        if clean!=text:transforms.append({'kind':'NORMALIZATION','content_id':b['block_id'],'before':text,'after':clean,'reason':'Unicode NFC and whitespace only','source_word_ids':b['source_word_ids']})
        payload=deepcopy(b.get('structured_payload'))
        if b['content_type']=='table' and payload:
            payload.pop('cells',None);payload['cell_ids']=[x['block_id'] for x in page['blocks'] if x.get('parent_id')==b['block_id'] and x['content_type']=='table_cell']
        text_neighbors=sorted([x for x in page['blocks'] if x['content_type']=='text'],key=lambda x:abs(x['reading_order']-b['reading_order']))[:2]
        blocks.append({'content_id':b['block_id'],'page':page['page_number'],'type':b['content_type'],'parent_id':b.get('parent_id'),
            'bbox':b['bbox'],'reading_order':b['reading_order'],'source_word_ids':b['source_word_ids'],'source_references':b['source_references'],
            'text':clean,'structured':payload,'verification_status':b['verification_status'],'gate_status':b['gate_status'],
            'classification':'page_metadata' if b['content_type']=='page_number' else 'repeated_margin_candidate' if clean in noise else 'content',
            'context_candidate_ids':[x['block_id'] for x in text_neighbors] if b['content_type'] in {'table','formula','figure','caption'} else [],
            'context_link_basis':'reading adjacency only; semantic relationship NOT_VERIFIED',
            'normalization_warnings':flags,'term_links':sorted({dictionary[t.strip('.,:;()').casefold()] for t in (clean or '').split() if t.strip('.,:;()').casefold() in dictionary}) if b['content_type'] in {'text','caption'} else []})
    for u in result['units']:
        value=deepcopy(u);text=u.get('selected_content');clean,flags=normalize(text) if u['content_type']=='clause_or_native_paragraph' or u['content_type']=='caption' else (text,[])
        if clean!=text:transforms.append({'kind':'NORMALIZATION','content_id':u['unit_id'],'before':text,'after':clean,'reason':'Unicode NFC and whitespace only','source_word_ids':u['source_word_ids']})
        value['selected_content']=clean
        # Keep payload once in source blocks; row records reference the same cells/headers.
        if u['content_type']=='table_row':value['structured_payload']={'cell_ids':u['block_ids'],'header_source':'parent table cell records','dependencies':u.get('context_dependencies',[])}
        value['normalization_warnings']=flags;value['corpus_eligible']=eligible(u);units.append(value)
    owned=Counter(i for b in blocks for i in b['source_word_ids'])
    if set(owned)!={w['word_id'] for w in page['raw_words']} or any(n!=1 for n in owned.values()):raise ValueError('Corpus lost/duplicated source ownership')
    verified=[r for r in corrections if r.get('status') not in {'UNRESOLVED','REJECTED'}]
    for correction in corrections:transforms.append({'kind':'REVIEW_DISPOSITION' if correction.get('status') in {'UNRESOLVED','REJECTED'} else 'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','record':correction,'human_verified':False})
    return {'blocks':blocks,'units':units,'transformations':transforms,'analysis':analysis,'corrections':sum(r['before']!=r['after'] for r in verified),
        'coverage':result['coverage'],'raw_preserved':doc['pages'][0]['raw_words']==document['pages'][0]['raw_words']}
