"""Evidence based decisions with exclusive source ownership and context binding."""
from collections import Counter,defaultdict
from copy import deepcopy
import re
from .geometry import stable_id,union,center_inside

REVIEWED='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT'
WEAK={'weak_confidence_signal','localized_text_disagreement','very_low_confidence'}

def decide(severity,reasons,reviewed,policy):
    if reviewed:return 'ACCEPTED','SOURCE_SUPPORTED'
    if severity=='P0':return 'QUARANTINED','UNRESOLVED_CRITICAL'
    if severity=='P1':return 'NEEDS_REVIEW','TECHNICAL_REVIEW_REQUIRED'
    if severity=='P2' and (policy=='fine_grained' or not set(reasons)<=WEAK):return 'NEEDS_REVIEW','UNRESOLVED_SIGNAL'
    return 'ACCEPTED','RAW_CONTENT_WITH_AUDIT' if severity else 'RAW_CONTENT'

def semantic_status(statuses):
    return 'QUARANTINED' if 'QUARANTINED' in statuses else 'NEEDS_REVIEW' if 'NEEDS_REVIEW' in statuses else 'ACCEPTED'

def row_dependencies(cells):
    headers={c['structured_payload']['column']:str(c['selected_content'] or '') for c in cells if c['structured_payload']['row']==0}
    columns=[i for i,text in headers.items() if 'điều kiện' in text.casefold()]
    result=[]
    for condition in cells:
        c=condition['structured_payload']
        if c['row']==0 or c['column'] not in columns:continue
        values=[v for v in cells if v['structured_payload']['row']==c['row'] and v['structured_payload']['column']>c['column'] and v['selected_content'] not in {'',None}]
        if values:result.append((condition,values))
    return result

def apply(document,policy,verified_word_ids=()):
    if policy not in {'fine_grained','dependency_aware'}:raise ValueError('Unknown policy')
    doc=deepcopy(document);verified=set(verified_word_ids);units=[];queue=[];audit=[];dependencies=[]
    for page in doc['pages']:
        raw={w['word_id']:w for w in page['raw_words']};words=page['recognition_words'];bykey=defaultdict(list)
        for word in words:
            for key in word['source_word_ids']:bykey[key].append(word)
        states={};text_owner={}
        for b in page['blocks']:
            kind=b['content_type'];ids=b['source_word_ids'];reviewed=b['verification_status']==REVIEWED
            b.update({'content_correctness':'SOURCE_SUPPORTED' if reviewed else 'UNKNOWN','semantic_completeness':'PRESERVED_UNIT',
              'dependency_status':'RESOLVED','index_eligibility':False,'context_dependencies':[]})
            if kind=='page_number':
                b['gate_status']='ACCEPTED';states.update({i:'metadata_only' for i in ids});continue
            if kind=='text':
                for key in ids:
                    r=page['word_risks'][key];is_reviewed=key in verified or r.get('resolved_by_source_review',False)
                    status,reason=decide(r['severity'],r['reasons'],is_reviewed,policy);states[key]=status;text_owner[key]=b['block_id']
                    if r['severity'] and not is_reviewed:
                        alert={'page':page['page_number'],'bbox':raw[key]['bbox'],'source_word_ids':[key],'severity':r['severity'],
                            'reasons':r['reasons'],'block_id':b['block_id'],'verification_status':'UNVERIFIED','disposition':reason,
                            'signal_provenance':deepcopy(r.get('signal_provenance',[]))}
                        (audit if status=='ACCEPTED' or r['severity']=='P3' else queue).append(alert)
                continue
            if kind=='table':
                b['gate_status']='ACCEPTED';states.update({i:'image_only_preserved' for i in ids});continue
            status='ACCEPTED' if reviewed else 'QUARANTINED' if b['risk_priority']=='P0' else 'NEEDS_REVIEW'
            b['gate_status']=status;b['index_eligibility']=status=='ACCEPTED'
            states.update({i:('image_only_preserved' if kind=='figure' else status) for i in ids})
            if status!='ACCEPTED':queue.append({'page':page['page_number'],'bbox':b['bbox'],'source_word_ids':ids,
              'severity':b['risk_priority'] or 'P1','reasons':b['validation_flags'] or ['not_source_verified'],
              'block_id':b['block_id'],'verification_status':b['verification_status'],
              'atomic_risks':[{'word_id':i,**deepcopy(page['word_risks'][i])} for i in b.get('atomic_risk_word_ids',[])]})
        # Paragraphs come from native OCR, never annotation geometry. Complete
        # clauses retain every native source token, including across line breaks.
        paragraphs=defaultdict(list)
        for word in words:
            if all(key in text_owner for key in word['source_word_ids']):paragraphs[tuple(word['line'][:2])].append(word)
        for native,group in paragraphs.items():
            clauses=[];current=[]
            for word in group:
                current.append(word)
                if re.search(r'[.!?]$',word['text']) and not re.search(r'\d\.$',word['text']):clauses.append(current);current=[]
            if current:clauses.append(current)
            for clause in clauses:
                ids=list(dict.fromkeys(i for word in clause for i in word['source_word_ids']))
                status=semantic_status([states[i] for i in ids]);uid=stable_id(doc['source_hash'],page['page_number'],'semantic_unit',ids)
                complete=all(states[i]=='ACCEPTED' for i in ids)
                unit={'unit_id':uid,'page':page['page_number'],'content_type':'clause_or_native_paragraph','source_word_ids':ids,
                  'block_ids':list(dict.fromkeys(text_owner[i] for i in ids)),'bbox':union([word['bbox'] for word in clause]),
                  'selected_content':' '.join(word['text'] for word in clause),'gate_status':status,'index_eligibility':complete,
                  'semantic_completeness':'COMPLETE_NATIVE_UNIT' if complete else 'WITHHELD_AS_COMPLETE_UNIT',
                  'dependency_status':'RESOLVED' if complete else 'UNRESOLVED_MEMBER','native_parent':list(native),
                  'verification_status':REVIEWED if all(i in verified or page['word_risks'][i].get('resolved_by_source_review',False) for i in ids) else 'UNVERIFIED',
                  'content_correctness':'SOURCE_SUPPORTED' if all(i in verified or page['word_risks'][i].get('resolved_by_source_review',False) for i in ids) else 'UNKNOWN'}
                unit['atomic_risk_word_ids']=[i for i in ids if page['word_risks'][i]['severity']=='P0']
                units.append(unit)
                for key in ids:states[key]=status
        # Every value remains bound to a row, header, parameter and condition.
        for table in [b for b in page['blocks'] if b['content_type']=='table']:
            cells=[b for b in page['blocks'] if b['content_type']=='table_cell' and b['parent_id']==table['block_id']]
            for condition,values in row_dependencies(cells):
                unresolved=condition['gate_status']!='ACCEPTED'
                dep={'page':page['page_number'],'condition_block_id':condition['block_id'],'dependent_block_ids':[v['block_id'] for v in values],
                  'dependency_status':'UNRESOLVED' if unresolved else 'RESOLVED'};dependencies.append(dep)
                for value in values:
                    value['context_dependencies']=[condition['block_id'],table['block_id']]
                    value['standalone_export_permitted']=False
                    value['dependency_status']=dep['dependency_status']
                    if unresolved:
                        value['gate_status']='QUARANTINED';value['index_eligibility']=False
                        value['validation_flags'].append('row_condition_unresolved')
                        for key in value['source_word_ids']:states[key]='QUARANTINED'
            for row in sorted({c['structured_payload']['row'] for c in cells}):
                members=[c for c in cells if c['structured_payload']['row']==row]
                units.append({'unit_id':stable_id(doc['source_hash'],page['page_number'],'table_row',[table['block_id'],row]),
                  'page':page['page_number'],'content_type':'table_row','parent_id':table['block_id'],
                  'block_ids':[c['block_id'] for c in members],'source_word_ids':[],
                  'gate_status':semantic_status([c['gate_status'] for c in members]),
                  'index_eligibility':all(c['index_eligibility'] for c in members),
                  'semantic_completeness':'BOUND_ROW_WITH_HEADERS','selected_content':None,
                  'structured_payload':{'headers':[{'column':c['structured_payload']['column'],'text':c['selected_content']} for c in cells if c['structured_payload']['row']==0],
                    'cells':[{'block_id':c['block_id'],'row':row,'column':c['structured_payload']['column'],
                      'text':c['selected_content'],'source_word_ids':c['source_word_ids']} for c in members]}})
        for b in page['blocks']:
            if b['content_type']=='text':
                b['gate_status']=semantic_status([states[i] for i in b['source_word_ids']]);b['index_eligibility']=False
                b['semantic_unit_ids']=[u['unit_id'] for u in units if u.get('page')==page['page_number'] and b['block_id'] in u.get('block_ids',[])]
            elif b['content_type'] not in {'page_number','table','table_cell'}:
                units.append({'unit_id':stable_id(doc['source_hash'],page['page_number'],'structured_unit',b['block_id']),
                  'page':page['page_number'],'content_type':b['content_type'],'block_ids':[b['block_id']],
                  'source_word_ids':b['source_word_ids'],'gate_status':b['gate_status'],'index_eligibility':b['index_eligibility'],
                  'semantic_completeness':'STRUCTURED_PARENT_PRESERVED','selected_content':b['selected_content'],
                  'atomic_risk_word_ids':list(b.get('atomic_risk_word_ids',[]))})
        page['gate_word_status']=states
    counts=Counter(s for p in doc['pages'] for s in p['gate_word_status'].values());total=doc['raw_word_count']
    coverage={'native_word_denominator':total,'by_native_word_status':dict(counts),'raw_source_word_preservation':sum(counts.values())/total if total else None,
      'accepted_native_word_fraction':counts['ACCEPTED']/total if total else None,'quarantined_native_word_fraction':counts['QUARANTINED']/total if total else None,
      'pending_native_word_fraction':counts['NEEDS_REVIEW']/total if total else None,'image_only_native_word_fraction':counts['image_only_preserved']/total if total else None,
      'semantics_scope':'No word holes in accepted native clauses; linguistic and factual completeness beyond native structure is NOT_EVALUABLE',
      'accepted_semantic_units':sum(u['index_eligibility'] for u in units),'semantic_units':len(units)}
    # Merge repeated alerts sharing a source unit; keep all atomic audit records.
    grouped={}
    for alert in queue:
        alert['semantic_unit_ids']=[u['unit_id'] for u in units if u['page']==alert['page'] and set(u['source_word_ids'])&set(alert['source_word_ids'])]
        key=(alert['page'],alert['block_id'],alert['severity'])
        if key not in grouped:grouped[key]=deepcopy(alert)
        else:
            entry=grouped[key];entry['bbox']=union([entry['bbox'],alert['bbox']]);entry['source_word_ids']=sorted(set(entry['source_word_ids']+alert['source_word_ids']));entry['reasons']=sorted(set(entry['reasons']+alert['reasons']))
            entry.setdefault('signal_provenance',[]).extend(deepcopy(alert.get('signal_provenance',[])))
            entry['semantic_unit_ids']=sorted(set(entry['semantic_unit_ids']+alert['semantic_unit_ids']))
    return {'document':doc,'units':units,'coverage':coverage,'dependencies':dependencies,
      'review_queue':{'items':list(grouped.values()),'atomic_items':queue,'audit_only':audit,'count':len(grouped),
        'line_signals':[{'page':p['page_number'],**deepcopy(a)} for p in doc['pages'] for a in p.get('line_alerts',[])],
        'unmapped_line_alerts':[{'page':p['page_number'],**deepcopy(a)} for p in doc['pages'] for a in p.get('unmapped_line_alerts',[])]},'policy':policy}
