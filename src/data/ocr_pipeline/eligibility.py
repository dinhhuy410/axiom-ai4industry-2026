"""One eligibility boundary for canonical units and serialized trusted exports."""
from .storage import sha
from .contracts import valid_box
from PIL import Image,ImageChops
VERSION='source_bound_eligibility_v1'
REVIEWED={'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','INDEPENDENTLY_HUMAN_VERIFIED'}

def relation_supported(graph,page,parent_box=None):
    if not isinstance(graph,dict) or graph.get('coordinate_space')!='source_300dpi_pixels_xyxy':return False
    nodes=graph.get('nodes',[]);ids={n.get('id') for n in nodes};edges=graph.get('edges',[])
    if not nodes or len(ids)!=len(nodes) or not edges or not all(isinstance(i,str) and i for i in ids):return False
    for node in nodes:
        box=node.get('bbox')
        if not valid_box(box,page['width'],page['height']) or not isinstance(node.get('label'),str):return False
        if parent_box and not (parent_box[0]<=box[0]<box[2]<=parent_box[2] and parent_box[1]<=box[1]<box[3]<=parent_box[3]):return False
    proofs=graph.get('relation_evidence',[])
    if len(proofs)!=len(edges):return False
    for edge,proof in zip(edges,proofs):
        if len(edge)!=3:return False
        s,r,t=edge
        if s not in ids or t not in ids or s==t or r not in {'connected_to_undirected','directed_connection','next_field'}:return False
        if proof.get('edge')!=list(edge) or proof.get('verification_status') not in REVIEWED or proof.get('basis')!='source_explicit':return False
        if r!='connected_to_undirected' and proof.get('direction')!=[s,t]:return False
        evidence=proof.get('evidence',{})
        try:
            if evidence.get('source_image_sha256')!=page['source_image_sha256'] or sha(page['source_image'])!=page['source_image_sha256']:return False
            if sha(evidence['image'])!=evidence.get('image_sha256'):return False
            box=evidence['crop_bbox']
            if not valid_box(box,page['width'],page['height']):return False
            with Image.open(page['source_image']) as source,Image.open(evidence['image']) as crop:
                expected=source.crop(box).convert('L');actual=crop.convert('L')
                if expected.size!=actual.size or ImageChops.difference(expected,actual).getbbox() is not None:return False
            endpoints=[n['bbox'] for n in nodes if n['id'] in {s,t}]
            if not all(box[0]<=b[0]<b[2]<=box[2] and box[1]<=b[1]<b[3]<=box[3] for b in endpoints):return False
        except (KeyError,TypeError,ValueError,OSError):return False
    return True

def reconcile(result):
    blocks={b['block_id']:b for p in result['document']['pages'] for b in p['blocks']}
    pages={p['page_number']:p for p in result['document']['pages']};blocked=set()
    for b in blocks.values():
        if b['content_type']!='table' or b.get('review_decision') in {'UNRESOLVED','REJECTED'}:continue
        payload=b.get('structured_payload') or {};cells=[c for c in blocks.values() if c.get('parent_id')==b['block_id'] and c['content_type']=='table_cell']
        if cells and len(cells)==len(payload.get('cells',[])) and payload.get('geometry_status')=='SUCCESS' and all(c.get('verification_status') in REVIEWED and c.get('review_decision') not in {'UNRESOLVED','REJECTED'} for c in cells):
            b['verification_status']='STRUCTURE_VALIDATED_FROM_REVIEWED_CELLS'
    for p in pages.values():
        for b in p['blocks']:
            status=b.get('review_decision',b.get('verification_status'))
            if status in {'UNRESOLVED','FAILED','REJECTED','QUARANTINED'}:blocked.add(b['block_id'])
            if b['content_type']=='figure' and not relation_supported((b.get('structured_payload') or {}).get('graph'),p,b['bbox']):blocked.add(b['block_id'])
    changed=True
    while changed:
        changed=False
        for b in blocks.values():
            deps=b.get('required_dependencies',[])+(b.get('structured_payload') or {}).get('required_condition_ids',[])
            if any(d not in blocks or d in blocked or blocks[d].get('verification_status') not in REVIEWED for d in deps) and b['block_id'] not in blocked:
                blocked.add(b['block_id']);changed=True
    for unit in result['units']:
        members=set(unit['block_ids']);parent=unit.get('parent_id');members.update([parent] if parent else [])
        if unit['content_type']=='table_row' and parent in blocks:
            cells=[b for b in blocks.values() if b.get('parent_id')==parent and b['content_type']=='table_cell']
            headers=[b for b in cells if b['structured_payload']['row'] in (blocks[parent].get('structured_payload') or {}).get('header_rows',[0])]
            members.update(b['block_id'] for b in headers)
            conditions={b['structured_payload']['column'] for b in headers if any(s in str(b['selected_content']).casefold() for s in ['điều kiện','condition'])}
            present={blocks[i]['structured_payload']['column'] for i in unit['block_ids']}
            if not conditions<=present:members.add('__missing_condition__')
        denied=bool(members&blocked) or '__missing_condition__' in members
        if denied:
            unit.update(gate_status='QUARANTINED',index_eligibility=False,dependency_status='UNRESOLVED',eligibility_reason='EXPLICIT_UNRESOLVED_OR_MISSING_DEPENDENCY')
        if unit['gate_status']!='ACCEPTED':unit['index_eligibility']=False
        unit['eligibility_version']=VERSION
        unit['source_references']=[ref for i in unit['block_ids'] for ref in blocks[i].get('source_references',[])]
        if unit['content_type'] in {'figure','formula'} and unit['index_eligibility']:
            b=blocks[unit['block_ids'][0]];payload=b.get('structured_payload') or {}
            unit['structured_payload']={'graph':payload.get('graph')} if unit['content_type']=='figure' else {k:payload.get(k) for k in ['selected_latex','selected_tree']}
    # Synchronize native status after every dependency/eligibility decision.
    for unit in result['units']:
        if unit['index_eligibility']:continue
        for i in unit['block_ids']:
            b=blocks[i];b.update(gate_status=unit['gate_status'],index_eligibility=False)
            if b['content_type']!='figure':
                for wid in (unit['source_word_ids'] if b['content_type']=='text' else b['source_word_ids']):pages[unit['page']]['gate_word_status'][wid]=unit['gate_status']
    for unit in result['units']:
        if not unit['index_eligibility']:continue
        states=pages[unit['page']]['gate_word_status']
        ids=unit['source_word_ids']
        if unit['content_type']=='table_row':ids=[i for c in unit['structured_payload']['cells'] for i in c['source_word_ids']]
        if unit['content_type']!='figure' and any(states.get(i)!='ACCEPTED' for i in ids):unit.update(index_eligibility=False,gate_status='QUARANTINED')
    result['eligibility_version']=VERSION

def eligible(unit):
    return unit.get('eligibility_version')==VERSION and unit.get('gate_status')=='ACCEPTED' and unit.get('index_eligibility') is True

def validate_export(result):
    blocks={b['block_id']:b for p in result['document']['pages'] for b in p['blocks']}
    accepted=[u for u in result['units'] if eligible(u)]
    if result.get('eligibility_version')!=VERSION or result['trusted_export']['units']!=accepted:raise ValueError('Export does not match canonical eligibility')
    seen=set()
    for unit in accepted:
        if any(blocks[i].get('review_decision',blocks[i].get('verification_status')) in {'UNRESOLVED','REJECTED','FAILED','QUARANTINED'} for i in unit['block_ids']):raise ValueError('Unresolved source entered export')
        ids=unit['source_word_ids']
        if unit['content_type']=='table_row':ids=[i for c in unit['structured_payload']['cells'] for i in c['source_word_ids']]
        if seen.intersection(ids):raise ValueError('Duplicated native source in trusted export')
        seen.update(ids)
        if not unit.get('source_references'):raise ValueError('Export lacks source provenance')
    return True
