"""Source-bound structural revisions followed by the unchanged eligibility gate."""
from copy import deepcopy
from collections import Counter
from PIL import Image
from ocr_pipeline import review
from ocr_pipeline.gate import gate
from ocr_pipeline.geometry import center_inside,stable_id
from ocr_pipeline.storage import canonical
from ocr_pipeline.contracts import valid_box
from recovery_math import parse

REVIEWED=review.REVIEWED

def validate_grid(page,parent,proposal):
    if proposal.get('verification_status')!=REVIEWED or proposal.get('before_structure_sha256')!=canonical(parent['structured_payload']):raise ValueError('Unbound or stale structure review')
    rows,columns=proposal['rows'],proposal['columns'];cells=proposal['cells'];occupied=set()
    if not isinstance(rows,int) or not isinstance(columns,int) or rows<1 or columns<1 or not cells:raise ValueError('Empty reviewed structure')
    for cell in cells:
        r,c,rs,cs=(cell[k] for k in ['row','column','rowspan','colspan'])
        if any(not isinstance(v,int) for v in [r,c,rs,cs]) or min(r,c)<0 or min(rs,cs)<1 or r+rs>rows or c+cs>columns:raise ValueError('Invalid reviewed cell span')
        positions={(i,j) for i in range(r,r+rs) for j in range(c,c+cs)}
        if positions&occupied:raise ValueError('Overlapping reviewed cell spans')
        occupied.update(positions)
        if not valid_box(cell['bbox'],page['width'],page['height']):raise ValueError('Invalid reviewed cell geometry')
        if not isinstance(cell['text'],str) or cell.get('status') not in {'VERIFIED','UNRESOLVED'}:raise ValueError('Explicit cell transcription/decision required')
        box=proposal['bbox'];b=cell['bbox']
        if not (box[0]<=b[0]<b[2]<=box[2] and box[1]<=b[1]<b[3]<=box[3]):raise ValueError('Reviewed cell outside table source scope')
    if occupied!={(r,c) for r in range(rows) for c in range(columns)}:raise ValueError('Reviewed grid has holes')
    headers=proposal['header_rows']
    if not headers or any(not isinstance(r,int) or r<0 or r>=rows for r in headers):raise ValueError('Reviewed headers required')
    if proposal.get('basis')!='source_explicit_ruled_grid':raise ValueError('Unsupported geometry review basis')
    xs,ys=proposal['x_lines'],proposal['y_lines']
    if len(xs)!=columns+1 or len(ys)!=rows+1 or xs!=sorted(set(xs)) or ys!=sorted(set(ys)):raise ValueError('Source border grid mismatch')
    if proposal['bbox']!=[xs[0],ys[0],xs[-1],ys[-1]]:raise ValueError('Table envelope differs from source borders')
    with Image.open(page['source_image']) as image:
        gray=image.convert('L')
        for axis,lines in [('x',xs),('y',ys)]:
            for line in lines:
                box=[max(0,line-12),ys[0],min(page['width'],line+13),ys[-1]] if axis=='x' else [xs[0],max(0,line-12),xs[-1],min(page['height'],line+13)]
                strip=gray.crop(box);pixels=strip.load();w,h=strip.size
                support=sum(any(pixels[x,y]<170 for x in range(w)) for y in range(h))/h if axis=='x' else sum(any(pixels[x,y]<170 for y in range(h)) for x in range(w))/w
                if support<.60:raise ValueError('Reviewed border lacks sufficient source ink support')
    for cell in cells:
        r,c,rs,cs=(cell[k] for k in ['row','column','rowspan','colspan'])
        if cell['bbox']!=[xs[c],ys[r],xs[c+cs],ys[r+rs]]:raise ValueError('Cell geometry differs from source grid')

def revise_table(document,page,parent,record):
    proposal=record['geometry_review'];validate_grid(page,parent,proposal)
    old=[b for b in page['blocks'] if b.get('parent_id')==parent['block_id'] and b['content_type']=='table_cell']
    if not old:raise ValueError('Structural revision requires existing table provenance')
    scope=set(parent['source_word_ids'])|{i for b in old for i in b['source_word_ids']}
    if any(set(w['source_word_ids'])&scope and not set(w['source_word_ids'])<=scope for w in page['recognition_words']):raise ValueError('Table revision crosses recognition ownership')
    native=[w for w in page['raw_words'] if w['word_id'] in scope];assigned=set();children=[];new_payload=[]
    old_positions={(b['structured_payload']['row'],b['structured_payload']['column'],b['structured_payload'].get('rowspan',1),b['structured_payload'].get('colspan',1)):b for b in old}
    for value in proposal['cells']:
        b=deepcopy(old_positions.get(tuple(value[k] for k in ['row','column','rowspan','colspan']),old[0]));payload=deepcopy(b['structured_payload'])
        selected=[]
        for word in native:
            # A raw token crossing a cell border remains owned by the table image.
            box=word['bbox'];target=value['bbox']
            if target[0]<=box[0]<box[2]<=target[2] and target[1]<=box[1]<box[3]<=target[3]:selected.append(word['word_id'])
        if assigned&set(selected):raise ValueError('Native source assigned twice during structural review')
        assigned.update(selected)
        position=tuple(value[k] for k in ['row','column','rowspan','colspan']);previous=old_positions.get(position)
        bid=previous['block_id'] if previous else stable_id(document['source_hash'],page['page_number'],'reviewed_table_cell',[parent['block_id'],position,value['bbox']])
        b.update(block_id=bid,bbox=value['bbox'],source_word_ids=selected,parent_id=parent['block_id'],selected_content=value['text'],verification_status=REVIEWED if value['status']=='VERIFIED' else 'UNRESOLVED',review_decision=value['status'])
        b['source_references']=[{'image':page['source_image'],'sha256':page['source_image_sha256'],'bbox':value['bbox'],'word_ids':selected}]
        b['correction_history']=deepcopy(previous.get('correction_history',[])) if previous else []
        b['correction_history'].append({'kind':'SOURCE_STRUCTURE_REVISION','parent_record_content_id':record['content_id'],'original_snapshot_sha256':record['automatic_snapshot_hash'],'before_structure_sha256':proposal['before_structure_sha256'],'source_word_ids':selected,'human_verified':False})
        payload.update({k:value[k] for k in ['row','column','rowspan','colspan','bbox','text']});payload.update(cell_id=payload.get('cell_id') if previous else bid,unified_block_id=bid,verification_status=b['verification_status'],status='SOURCE_REVIEWED')
        b['structured_payload']=payload;children.append(b);new_payload.append(payload)
        for wid in selected:
            if value['status']=='VERIFIED':page['word_risks'][wid]['resolved_by_source_review']=True
            else:page['word_risks'][wid].pop('resolved_by_source_review',None)
    parent['source_word_ids']=[w['word_id'] for w in native if w['word_id'] not in assigned]
    for wid in parent['source_word_ids']:page['word_risks'][wid].pop('resolved_by_source_review',None)
    parent['source_references']=[{'image':page['source_image'],'sha256':page['source_image_sha256'],'bbox':proposal['bbox'],'word_ids':parent['source_word_ids']}]
    parent['bbox']=proposal['bbox'];parent['structured_payload'].update(rows=proposal['rows'],columns=proposal['columns'],header_rows=proposal['header_rows'],cells=new_payload,bbox=proposal['bbox'],geometry_status='SUCCESS',source_geometry_review=proposal,status='SOURCE_REVIEWED')
    page['blocks']=[b for b in page['blocks'] if b not in old]+children
    page['recognition_words']=[w for w in page['recognition_words'] if not set(w['source_word_ids'])&scope]
    for b in children:
        ids=b['source_word_ids']
        if ids:
            word=deepcopy(next(w for w in native if w['word_id']==ids[0]));word.update(text=b['selected_content'],source_word_ids=ids,bbox=b['bbox'],projection_scope='complete_source_unit',verification_status=b['verification_status']);page['recognition_words'].append(word)
    for word in native:
        if word['word_id'] in parent['source_word_ids']:page['recognition_words'].append(deepcopy(word)|{'source_word_ids':[word['word_id']]})
    owned=Counter(i for b in page['blocks'] for i in b['source_word_ids'])
    if set(owned)!={w['word_id'] for w in page['raw_words']} or any(v!=1 for v in owned.values()):raise ValueError('Structural review lost/duplicated native source')

def apply_recovery(document,records,snapshot_hash,config_hash):
    original_parse=review.parse
    try:
        review.parse=parse
        result,_,audit=review.apply_review(document,records,snapshot_hash,config_hash)
    finally:review.parse=original_parse
    for record in records:
        if record.get('status') not in {'UNRESOLVED','REJECTED'}:continue
        page=next(p for p in result['pages'] if p['page_number']==record['page']);block=next(b for b in page['blocks'] if b['block_id']==record['content_id'])
        if block['content_type']=='text':
            for wid in block['source_word_ids']:
                risk=page['word_risks'][wid];risk['severity']='P0'
                risk['reasons']=list(dict.fromkeys([*risk['reasons'],'explicit_source_review_unresolved']))
    for record in records:
        labels=record.get('label_reviews')
        if labels is None:continue
        page=next(p for p in result['pages'] if p['page_number']==record['page']);parent=next(b for b in page['blocks'] if b['block_id']==record['content_id'])
        if parent['content_type']!='figure' or record.get('status')!='UNRESOLVED' or record['graph'].get('edges'):raise ValueError('Label-only recovery must keep the source figure unresolved')
        nodes={n['id']:n for n in record['graph']['nodes']};claimed=set()
        for label in labels:
            node=nodes.get(label['node_id'])
            if not node or label.get('status')!='VERIFIED' or label.get('complete_visible_text') is not True or label['text']!=node['label']:raise ValueError('Unverified figure label scope')
            ids=[w['word_id'] for w in page['raw_words'] if w['word_id'] in parent['source_word_ids'] and node['bbox'][0]<=w['bbox'][0]<w['bbox'][2]<=node['bbox'][2] and node['bbox'][1]<=w['bbox'][1]<w['bbox'][3]<=node['bbox'][3]]
            if claimed&set(ids):raise ValueError('Overlapping figure label ownership')
            claimed.update(ids);child=deepcopy(parent)
            child.update(block_id=stable_id(result['source_hash'],page['page_number'],'figure_label',[parent['block_id'],node['bbox'],label['text']]),content_type='figure_label',parent_id=parent['block_id'],bbox=node['bbox'],source_word_ids=ids,selected_content=label['text'],verification_status=REVIEWED,review_decision='VERIFIED',validation_status='SOURCE_SUPPORTED',validation_flags=[],required_dependencies=[])
            child['source_references']=[{'image':page['source_image'],'sha256':page['source_image_sha256'],'bbox':node['bbox'],'word_ids':ids}]
            child['structured_payload']={'text':label['text'],'review_scope':'VISIBLE_LABELS_ONLY','parent_figure_id':parent['block_id'],'graph_relations_verified':False}
            child['correction_history']=[{'kind':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','source_parent_record':record['content_id'],'original_snapshot_sha256':record['automatic_snapshot_hash'],'evidence':record['evidence'],'human_verified':False,'review_scope':'VISIBLE_LABELS_ONLY'}]
            native=[w for w in page['raw_words'] if w['word_id'] in ids]
            overlapping=[w for w in page['recognition_words'] if set(w['source_word_ids'])&set(ids)]
            if any(not set(w['source_word_ids'])<=set(ids) for w in overlapping):raise ValueError('Figure label crosses existing recognition projection')
            page['recognition_words']=[w for w in page['recognition_words'] if w not in overlapping]
            if native:
                projected=deepcopy(native[0]);projected.update(text=label['text'],bbox=node['bbox'],source_word_ids=ids,projection_scope='complete_source_unit',verification_status=REVIEWED)
                page['recognition_words'].append(projected)
            for wid in ids:page['word_risks'][wid]['resolved_by_source_review']=True
            page['blocks'].append(child)
        parent['source_word_ids']=[i for i in parent['source_word_ids'] if i not in claimed]
        for ref in parent['source_references']:ref['word_ids']=[i for i in ref.get('word_ids',[]) if i not in claimed]
        parent['structured_payload']['label_child_ids']=[b['block_id'] for b in page['blocks'] if b.get('parent_id')==parent['block_id'] and b['content_type']=='figure_label']
    for record in records:
        if 'geometry_review' not in record:continue
        page=next(p for p in result['pages'] if p['page_number']==record['page']);parent=next(b for b in page['blocks'] if b['block_id']==record['content_id'])
        original=next(b for p in document['pages'] for b in p['blocks'] if b['block_id']==parent['block_id'])
        if record.get('status')!='VERIFIED' or original['content_type']!='table':raise ValueError('Only verified source tables support structural revision')
        box=record['geometry_review']['bbox'];coverage=record['evidence']['crop_bbox']
        if not (coverage[0]<=box[0]<box[2]<=coverage[2] and coverage[1]<=box[1]<box[3]<=coverage[3]):raise ValueError('Structural revision exceeds reviewed source evidence')
        # Core source binding/evidence validation above precedes structural mutation.
        if record['geometry_review']['before_structure_sha256']!=canonical(original['structured_payload']):raise ValueError('Stale original table structure')
        proposal=deepcopy(record['geometry_review']);proposal['before_structure_sha256']=canonical(parent['structured_payload'])
        applied=deepcopy(record);applied['geometry_review']=proposal;revise_table(result,page,parent,applied)
        parent['structured_payload']['source_geometry_review']['original_before_structure_sha256']=record['geometry_review']['before_structure_sha256']
    for page in result['pages']:
        owned=Counter(i for b in page['blocks'] for i in b['source_word_ids'])
        if set(owned)!={w['word_id'] for w in page['raw_words']} or any(v!=1 for v in owned.values()):raise ValueError('Recovery lost or duplicated native source ownership')
    return result,gate(result),audit
