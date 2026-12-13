"""Optional evidence-bound review; automatic extraction has no dependency on it."""
from copy import deepcopy
from pathlib import Path
from .storage import canonical,sha
from .geometry import center_inside
from .latex_syntax import parse
from .gate import gate
from .contracts import valid_box
from .review_projection import project
from PIL import Image,ImageChops

REVIEWED='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT'

def apply_review(document,records,automatic_snapshot_hash,config_hash):
    result=deepcopy(document);verified=set();audit=[]
    if not records:return result,gate(result),audit
    pages={p['page_number']:p for p in result['pages']};blocks={b['block_id']:(p,b) for p in result['pages'] for b in p['blocks']}
    # Validate the complete transaction before mutating a selected value.
    targets=set();projections={}
    for record in records:
        required=['document_id','source_hash','config_hash','automatic_snapshot_hash','content_id','before','after','evidence','reason']
        if any(key not in record for key in required):raise ValueError('Review record lacks binding fields')
        if not isinstance(record['after'],str):raise ValueError('Reviewed content must be an explicit string, including an explicitly verified blank')
        if record['document_id']!=result['document_id'] or record['source_hash']!=result['source_hash'] or record['config_hash']!=config_hash or record['automatic_snapshot_hash']!=automatic_snapshot_hash:raise ValueError('Review source/config/snapshot mismatch')
        if record['content_id'] not in blocks:raise ValueError('Unknown reviewed content ID')
        if record['content_id'] in targets:raise ValueError('Duplicate or conflicting correction target')
        targets.add(record['content_id'])
        page,block=blocks[record['content_id']];proof=record['evidence']
        if record.get('bbox',block['bbox'])!=block['bbox']:raise ValueError('Review bounding box or correction scope mismatch')
        if record.get('status') not in {None,'VERIFIED','UNRESOLVED','REJECTED'}:raise ValueError('Unsupported review decision')
        if record.get('human_verified') or record.get('verification_status')=='INDEPENDENTLY_HUMAN_VERIFIED':raise ValueError('Independent human verification is not provided by assistant review')
        if record.get('page',page['page_number'])!=page['page_number'] or record.get('source_word_ids',block['source_word_ids'])!=block['source_word_ids']:raise ValueError('Review page or source span mismatch')
        if proof.get('source_image_sha256')!=page['source_image_sha256'] or sha(page['source_image'])!=page['source_image_sha256']:raise ValueError('Review source image mismatch')
        if not proof.get('image') or sha(proof['image'])!=proof.get('image_sha256'):raise ValueError('Review crop checksum mismatch')
        coverage=proof.get('crop_bbox',[0,0,0,0]);box=block['bbox']
        if not valid_box(coverage,page['width'],page['height']):raise ValueError('Invalid review evidence coordinates')
        with Image.open(page['source_image']) as source,Image.open(proof['image']) as crop:
            expected=source.crop(coverage).convert('L');actual=crop.convert('L')
            if expected.size!=actual.size or ImageChops.difference(expected,actual).getbbox() is not None:raise ValueError('Review crop does not match its declared source span')
        if not (coverage[0]<=box[0] and coverage[1]<=box[1] and coverage[2]>=box[2] and coverage[3]>=box[3]):raise ValueError('Review evidence does not cover the complete content unit')
        if block['selected_content']!=record['before']:raise ValueError('Review content is stale')
        if block['content_type'] in {'text','caption','table_cell'}:
            words=[w for w in page['recognition_words'] if set(w['source_word_ids'])&set(block['source_word_ids'])]
            if any(not set(w['source_word_ids'])<=set(block['source_word_ids']) for w in words):raise ValueError('Correction crosses source unit boundary')
            if record.get('status') not in {'UNRESOLVED','REJECTED'}:projections[record['content_id']]=project(page,block,record)
        if block['content_type']=='figure':
            graph=record.get('graph')
            if not isinstance(graph,dict) or graph.get('coordinate_space')!='source_300dpi_pixels_xyxy':raise ValueError('Reviewed graph requires explicit source-pixel coordinates')
            nodes=graph.get('nodes',[]);ids={n['id'] for n in nodes}
            if len(ids)!=len(nodes) or not nodes:raise ValueError('Reviewed graph needs unique visible nodes')
            for node in nodes:
                b=node.get('bbox')
                if not valid_box(b,page['width'],page['height']) or not (block['bbox'][0]<=b[0]<b[2]<=block['bbox'][2] and block['bbox'][1]<=b[1]<b[3]<=block['bbox'][3]):raise ValueError('Graph node lies outside its source figure')
                if not isinstance(node.get('label'),str):raise ValueError('Graph label missing')
            if any(s not in ids or t not in ids for s,_,t in graph.get('edges',[])):raise ValueError('Graph relation points to unknown source node')
    for record in records:
        page,block=blocks[record['content_id']]
        if record.get('status') in {'UNRESOLVED','REJECTED'}:
            block['review_decision']=record['status'];block['verification_status']=record['status']
            for wid in block['source_word_ids']:page['word_risks'][wid].pop('resolved_by_source_review',None)
            change=record|{'verification_status':record['status'],'human_verified':False};block['correction_history'].append(change);audit.append(change)
            continue
        block['selected_content']=record['after'];block['verification_status']=REVIEWED;block['review_decision']='VERIFIED'
        block['validation_status']='SOURCE_SUPPORTED'
        change=record|{'verification_status':REVIEWED,'human_verified':False};block['correction_history'].append(change);audit.append(change)
        if block['content_type'] in {'text','caption','table_cell'}:
            words=[w for w in page['recognition_words'] if set(w['source_word_ids'])&set(block['source_word_ids'])]
            if words:
                first=min(page['recognition_words'].index(w) for w in words)
                projected,metadata=projections[record['content_id']];block['review_projection']=metadata
                page['recognition_words']=[w for w in page['recognition_words'] if w not in words]
                page['recognition_words'][first:first]=projected
            verified.update(block['source_word_ids'])
            for wid in block['source_word_ids']:page['word_risks'][wid]['resolved_by_source_review']=True
            if block['content_type']=='caption':block['structured_payload']={'text':record['after']}
        if block['content_type']=='table_cell':
            block['structured_payload']['text']=record['after']
            if block['parent_id'] not in blocks:raise ValueError('Reviewed cell has no structured parent')
            parent=blocks[block['parent_id']][1]
            linked=[c for c in parent['structured_payload']['cells'] if c.get('unified_block_id')==block['block_id'] or c['cell_id']==block['structured_payload']['cell_id']]
            if len(linked)!=1:raise ValueError('Reviewed cell is not uniquely linked to parent structure')
            linked[0]['text']=record['after'];linked[0]['verification_status']=REVIEWED
        elif block['content_type']=='formula':
            block['structured_payload']['selected_latex']=record['after']
            try:block['structured_payload']['selected_tree']=parse(record['after'])
            except ValueError:block['structured_payload']['selected_tree']=None
        elif block['content_type']=='figure':
            block['structured_payload']['graph']=record['graph']
    return result,gate(result,verified),audit
