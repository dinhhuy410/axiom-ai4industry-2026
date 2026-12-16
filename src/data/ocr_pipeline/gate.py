"""Dependency gate with export bookkeeping and cross-structure context safety."""
from collections import Counter
from copy import deepcopy
from .gate_core import apply
from .eligibility import reconcile,eligible,validate_export

def gate(document,verified_word_ids=()):
    document=deepcopy(document)
    for p in document['pages']:
        for b in p['blocks']:
            if b['content_type']=='formula' and b['structured_payload'].get('selected_tree') is None:
                b['verification_status']='UNRESOLVED';b['validation_flags'].append('formula_structure_not_supported')
    result=apply(document,'dependency_aware',verified_word_ids)
    page_map={p['page_number']:p for p in result['document']['pages']}
    for p in result['document']['pages']:
        for b in p['blocks']:
            if b['content_type']=='table' and not b['structured_payload'].get('cells'):
                b.update({'gate_status':'QUARANTINED','index_eligibility':False})
                result['review_queue']['items'].append({'page':p['page_number'],'bbox':b['bbox'],'block_id':b['block_id'],
                  'source_word_ids':b['source_word_ids'],'severity':'P0','reasons':['table_structure_unresolved'],'verification_status':'UNRESOLVED'})
                result['units'].append({'unit_id':b['block_id']+'_unresolved','page':p['page_number'],'content_type':'table_image',
                  'block_ids':[b['block_id']],'source_word_ids':b['source_word_ids'],'gate_status':'QUARANTINED','index_eligibility':False,'selected_content':b['selected_content']})
    # A native paragraph filtered through a structured region must not silently
    # reconnect text across missing table/formula/image words.
    for unit in result['units']:
        if unit['content_type']!='clause_or_native_paragraph' or not unit['source_word_ids']:continue
        p=page_map[unit['page']];raw={w['word_id']:w for w in p['raw_words']};indices=[raw[i]['native_index'] for i in unit['source_word_ids']]
        owner={i:b for b in p['blocks'] for i in b['source_word_ids']}
        gaps=[w for w in p['raw_words'] if min(indices)<w['native_index']<max(indices) and w['word_id'] not in unit['source_word_ids'] and owner[w['word_id']]['content_type'] not in {'text','page_number'}]
        if gaps:
            status='QUARANTINED' if unit['gate_status']=='QUARANTINED' else 'NEEDS_REVIEW'
            unit.update({'gate_status':status,'index_eligibility':False,'semantic_completeness':'STRUCTURED_CONTENT_INTERRUPTS_NATIVE_CLAUSE',
              'context_dependencies':sorted({owner[w['word_id']]['block_id'] for w in gaps})})
            for i in unit['source_word_ids']:p['gate_word_status'][i]=status
    blocks={b['block_id']:b for p in result['document']['pages'] for b in p['blocks']}
    for unit in result['units']:
        if unit['content_type']!='table_row' or not unit['index_eligibility']:continue
        parent=blocks[unit['parent_id']];payload=parent['structured_payload']
        headers=[b for b in blocks.values() if b['parent_id']==parent['block_id'] and b['content_type']=='table_cell' and b['structured_payload']['row'] in payload.get('header_rows',[])]
        if not headers or any(b['gate_status']!='ACCEPTED' for b in headers) or payload.get('geometry_status')!='SUCCESS':
            unit.update({'gate_status':'NEEDS_REVIEW','index_eligibility':False,'semantic_completeness':'TABLE_HEADERS_OR_STRUCTURE_UNVERIFIED'})
    reconcile(result)
    accepted=set();trusted=[];unresolved=[]
    for unit in result['units']:
        if eligible(unit):
            accepted.update(unit['source_word_ids'])
            if unit['content_type']=='table_row':
                for cell in unit['structured_payload']['cells']:accepted.update(cell['source_word_ids'])
            trusted.append(unit)
        else:unresolved.append(unit)
    states={i:s for p in result['document']['pages'] for i,s in p['gate_word_status'].items()};counts=Counter(states.values());total=document['raw_word_count']
    result['coverage'].update({'by_native_word_status':dict(counts),'accepted_native_word_fraction':counts['ACCEPTED']/total if total else None,
      'quarantined_native_word_fraction':counts['QUARANTINED']/total if total else None,'pending_native_word_fraction':counts['NEEDS_REVIEW']/total if total else None,
      'accepted_export_word_count':sum(states[i]=='ACCEPTED' for i in accepted),
      'accepted_export_fraction':sum(states[i]=='ACCEPTED' for i in accepted)/total if total else None})
    result['trusted_export']={'units':trusted,'coverage':result['coverage'],'candidate_only':True,'human_verified':False}
    result['unresolved_content']={'units':unresolved,'dependencies':result['dependencies']}
    result['review_queue']['count']=len(result['review_queue']['items'])
    validate_export(result)
    return result
