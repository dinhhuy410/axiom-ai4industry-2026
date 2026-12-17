"""Load authoritative eligible units with exact owned native spans."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from .common import read,lines,file_sha,digest,canonical,portable_image
from ocr_pipeline.eligibility import eligible,VERSION,REVIEWED

def check_unit(unit,yes,no):
    uid=unit['unit_id'];state=eligible(unit)
    if (uid in yes)!=state or unit.get('corpus_eligible') is not state or (uid in no)==state:raise ValueError('Conflicting unit eligibility '+uid)
    if unit.get('dependency_status') not in {None,'RESOLVED'} and state:raise ValueError('Unresolved dependency '+uid)
    if unit.get('eligibility_version')!=VERSION:raise ValueError('Unknown eligibility version')
    return state

def table_parts(unit,blocks,eligible_block_ids):
    parent=blocks[unit['parent_id']];p=parent['structured'];cells=[b for b in blocks.values() if b['type']=='table_cell' and b['parent_id']==parent['content_id']]
    if p.get('geometry_status')!='SUCCESS':raise ValueError('Eligible table has unverified geometry')
    headers=[b for b in cells if b['structured']['row'] in p.get('header_rows',[])];members=[blocks[i] for i in unit['block_ids']]
    if not headers:raise ValueError('Missing table headers')
    for c in headers+members:
        if c['content_id'] not in eligible_block_ids or c['verification_status'] not in REVIEWED or c['gate_status']!='ACCEPTED':raise ValueError('Table dependency not eligible/reviewed')
    parts=[]
    for c in sorted({c['content_id']:c for c in headers+members}.values(),key=lambda b:(b['structured']['row'],b['structured']['column'])):
        value=c['structured'];parts.append({'block_id':c['content_id'],'row':value['row'],'column':value['column'],'rowspan':value.get('rowspan',1),'colspan':value.get('colspan',1),'text':c['text'],'is_header':value['row'] in p['header_rows'],'source_word_ids':c['source_word_ids']})
    return parts,headers,members,parent

def load(corpus):
    corpus=Path(corpus).resolve();doc=read(corpus/'document.json');trusted=read(corpus/'trusted_index.json');unresolved=read(corpus/'unresolved_index.json');tp={x['page']:x for x in trusted['pages']};np={x['page']:x for x in unresolved['pages']}
    if doc['knowledge_base_authorized'] is not False or trusted['knowledge_base_authorized'] is not False:raise ValueError('Source candidate authorization changed')
    if len(doc['pages'])!=len(tp) or set(tp)!=set(np):raise ValueError('Index page mismatch')
    result=[];all_eligible_ids=set();unresolved_ids=set();native_all=set();owned_eligible=set();metadata=[]
    for entry in doc['pages']:
        page=entry['pdf_page'];units=lines(corpus/entry['units']);bs=lines(corpus/entry['blocks']);blocks={b['content_id']:b for b in bs};ei=read(corpus/entry['eligibility']);yes=set(ei['eligible_unit_ids']);no=set(ei['unresolved_unit_ids'])
        if yes&no or yes|no!={u['unit_id'] for u in units} or yes!=set(tp[page]['eligible_unit_ids']) or no!=set(np[page]['unresolved_unit_ids']):raise ValueError('Trusted/unresolved index mismatch')
        snapshot=read(entry['source_snapshot']);source=snapshot['pages'][0];raw={w['word_id']:w for w in source['raw_words']}
        if snapshot['source_hash']!=doc['source_hash'] or file_sha(entry['source_snapshot'])!=entry['source_snapshot_sha256']:raise ValueError('Snapshot source mismatch')
        owners=Counter(i for b in bs for i in b['source_word_ids'])
        if set(owners)!=set(raw) or any(n!=1 for n in owners.values()) or native_all&set(raw):raise ValueError('Invalid source ownership')
        native_all.update(raw);good=[u for u in units if check_unit(u,yes,no)];all_eligible_ids.update(yes);unresolved_ids.update(no);eligible_blocks={i for u in good for i in u['block_ids']};page_records=[]
        for order,u in enumerate(units):
            if u['unit_id'] not in yes:continue
            members=[blocks[i] for i in u['block_ids']]
            if any(b['verification_status'] in {'UNRESOLVED','REJECTED','FAILED','QUARANTINED'} for b in members):raise ValueError('Denied block in eligible unit')
            primary_ids=list(u['source_word_ids']);parts=None;support_ids=[];parent_id=u.get('parent_id');scope='CANONICAL_UNIT'
            if u['content_type']=='table_row':
                parts,headers,members,parent=table_parts(u,blocks,eligible_blocks);primary_ids=list(dict.fromkeys(i for b in members for i in b['source_word_ids']));support_ids=list(dict.fromkeys(i for b in headers for i in b['source_word_ids'] if i not in primary_ids));scope='ROW_WITH_ELIGIBLE_HEADERS'
                dependency_units=[v['unit_id'] for v in good if v['content_type']=='table_row' and v.get('parent_id')==parent_id and any(i in {h['content_id'] for h in headers} for i in v['block_ids'])]
            else:dependency_units=[]
            for ref in u['source_references']:
                if ref['sha256']!=source['source_image_sha256']:raise ValueError('Image provenance hash mismatch')
            ids=list(dict.fromkeys(primary_ids+support_ids))
            if not set(ids)<=set(raw):raise ValueError('Unknown native source ID')
            exact=[{'word_id':i,'bbox':raw[i]['bbox'],'native_index':raw[i]['native_index']} for i in ids]
            proof=[]
            if not primary_ids:
                if u['content_type']!='figure_label' or any(b['verification_status'] not in REVIEWED or b.get('structured',{}).get('review_scope')!='VISIBLE_LABELS_ONLY' for b in members):raise ValueError('No native ownership or reviewed image scope')
                proof=[{'block_id':b['content_id'],'bbox':b['bbox'],'basis':'explicit_source_reviewed_label_region','mapping':'region_transcription; no token geometry asserted'} for b in members]
            text=u['selected_content']
            rendered='\n'.join(p['text'] for p in parts) if parts is not None else text
            if not isinstance(rendered,str):raise ValueError('Missing canonical representation')
            verified=all(b['verification_status'] in REVIEWED for b in members) if u['content_type']=='table_row' else u.get('verification_status') in REVIEWED
            record={'unit_id':u['unit_id'],'source_id':doc['document_id'],'source_hash':doc['source_hash'],'pdf_page':page,'canonical_selected_content':text,'canonical_parts':parts,'canonical_text':rendered,'content_type':u['content_type'],'primary_source_word_ids':primary_ids,'support_source_word_ids':support_ids,'source_spans':exact,'image_evidence':proof,'source_resource':portable_image(page,source['source_image_sha256']),'block_ids':u['block_ids'],'parent_id':parent_id,'dependency_unit_ids':dependency_units,'gate_metadata':{k:u[k] for k in ['corpus_eligible','index_eligibility','gate_status','eligibility_version']},'dependency_status':u.get('dependency_status'),'dependency_validation':'EXISTING_GATE_AND_REQUIRED_HEADERS_PASSED','verification_status':u.get('verification_status',members[0]['verification_status'] if verified else 'UNVERIFIED'),'source_supported':verified,'structure_verification':u.get('structure_verification'),'section_candidate_id':u.get('section_candidate_id'),'structured_payload':_portable_payload(u.get('structured_payload')),'context_scope':scope,'native_parent':u.get('native_parent'),'original_order':order,'ordinal_start':min((raw[i]['native_index'] for i in primary_ids),default=10**9+order),'ordinal_end':max((raw[i]['native_index'] for i in primary_ids),default=10**9+order),'index_policy':'INDEXED_CANONICAL_ELIGIBLE_UNIT'}
            owned_eligible.update(primary_ids);page_records.append(record)
        page_records.sort(key=lambda r:(r['ordinal_start'],r['original_order']));segment=-1;previous=None
        owner_by_id={i:b for b in bs for i in b['source_word_ids']}
        allowed_words={i for r in page_records for i in r['primary_source_word_ids']}
        for r in page_records:
            # A packing boundary never asserts a semantic relationship.
            contiguous=previous is not None and r['content_type']==previous['content_type'] and r['ordinal_start']>=previous['ordinal_end']
            if contiguous:
                lo,hi=previous['ordinal_end'],r['ordinal_start'];gap=[w for w in raw.values() if lo<w['native_index']<hi and w['word_id'] not in allowed_words and owner_by_id[w['word_id']]['type']!='page_number']
                contiguous=not gap
            if not contiguous:segment+=1
            r['safe_segment']=f'{page}:{segment}';previous=r;result.append(r)
        metadata.append({'pdf_page':page,'source_resource':portable_image(page,source['source_image_sha256']),'source_snapshot_sha256':entry['source_snapshot_sha256']})
    if len(result)!=len(all_eligible_ids) or len({r['unit_id'] for r in result})!=len(result):raise ValueError('Eligible unit loss/duplication')
    return {'units':result,'document':{'source_id':doc['document_id'],'source_hash':doc['source_hash'],'pages':metadata,'hierarchy':_portable_payload(doc['structure']),'knowledge_base_authorized':False},'summary':{'eligible_units':len(result),'eligible_native_source_words_including_image_only':len(owned_eligible),'native_word_denominator':len(native_all),'unresolved_units':len(unresolved_ids),'by_type':dict(Counter(r['content_type'] for r in result))},'unresolved_unit_ids':sorted(unresolved_ids)}

def _portable_payload(value):
    if isinstance(value,list):return [_portable_payload(v) for v in value]
    if isinstance(value,dict):return {k:_portable_payload(v) for k,v in value.items() if k not in {'image','source_image','snapshot','evidence','source_toc_evidence'}}
    if isinstance(value,str) and (':\\' in value or value.startswith('/')):return 'EXTERNAL_RESOURCE_REFERENCE_OMITTED'
    return value
