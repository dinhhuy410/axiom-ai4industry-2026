"""Six atomic-unit packing strategies with identical source constraints."""
from collections import Counter
from .common import SCHEMA,LENGTH_ID,digest,length

STRATEGIES=['fixed','sliding','recursive','semantic','structure','adaptive']
def initial_configs():
    values=[]
    for name in STRATEGIES:
        for size in ([256,512] if name=='sliding' else [128,256,512]):
            for overlap in ([.1,.2] if name=='sliding' else [0.]):
                values.append({'strategy':name,'target':size,'minimum':64,'soft_maximum':round(size*1.5) if name=='adaptive' else size,'overlap':overlap,'tokenizer':'unicode','phrases':[],'accent_fold':False,'header_enrichment':False,'k1':1.5,'b':.75,'length_estimator':LENGTH_ID,'query_policy':'question_only','context_budget':1024})
    assert len(values)==19
    return values

def unit_text(unit):return unit['canonical_text']
def compatible(a,b,config):
    if a['pdf_page']!=b['pdf_page'] or a['safe_segment']!=b['safe_segment']:return False
    if a['content_type']!=b['content_type']:return False
    kind=a['content_type'];strategy=config['strategy']
    if kind in {'formula','figure','figure_label','caption'}:return False
    if kind=='table_row':
        if a['parent_id']!=b['parent_id']:return False
        return strategy in {'structure','adaptive'} and config.get('group_table_rows',True)
    if strategy=='semantic':return a['native_parent']==b['native_parent']
    if strategy in {'structure','adaptive'}:return a['section_candidate_id']==b['section_candidate_id']
    return True

def pack(units,config):
    if config['strategy'] not in STRATEGIES or config['target']<=0 or not 0<=config['overlap']<1:raise ValueError('Invalid packing configuration')
    chunks=[];pending=[];size=0
    def emit():
        nonlocal pending,size
        if pending:chunks.append(make_chunk(pending,config))
        pending=[];size=0
    for u in units:
        n=length(unit_text(u));safe=not pending or compatible(pending[-1],u,config);limit=config['target'];soft=config['soft_maximum']
        if config['strategy']=='adaptive':
            limit=soft if pending and size<config['minimum'] else config['target']
        # Recursive prefers existing paragraph/clause punctuation boundaries;
        # atomic units always remain complete even above a requested size.
        boundary=config['strategy']=='recursive' and pending and size>=config['target']*.7 and pending[-1]['canonical_text'].rstrip().endswith(('.', '?', '!', ':'))
        if pending and (not safe or size+n>limit or boundary):
            prior=list(pending);emit()
            if safe and config['overlap']:
                budget=config['target']*config['overlap'];tail=[];total=0
                for item in reversed(prior):
                    if total+length(unit_text(item))>budget:break
                    tail.insert(0,item);total+=length(unit_text(item))
                if total+n<=soft:pending=tail;size=total
        pending.append(u);size+=n
    emit();validate_chunks(units,chunks,config);return chunks

def make_chunk(units,config):
    ids=[u['unit_id'] for u in units];parts=[{'unit_id':u['unit_id'],'text':unit_text(u),'support_unit_ids':u['dependency_unit_ids']} for u in units]
    # Headers are context dependencies and remain exact canonical cells.
    text='\n\n'.join(p['text'] for p in parts);source_ids=list(dict.fromkeys(i for u in units for i in u['primary_source_word_ids']));support_ids=list(dict.fromkeys(i for u in units for i in u['support_source_word_ids'] if i not in source_ids));spans=list({(u['pdf_page'],s['word_id']):dict(s,pdf_page=u['pdf_page']) for u in units for s in u['source_spans']}.values())
    identity={'source_identity':units[0]['source_hash'],'ordered_units':ids,'ordered_source_spans':[(s['pdf_page'],s['word_id'],s['bbox']) for s in spans],'canonical_content':text,'configuration':config,'schema':SCHEMA}
    n=length(text);return {'chunk_id':'chunk_'+digest(identity),'source_id':units[0]['source_id'],'source_hash':units[0]['source_hash'],'canonical_text':text,'search_representation':text,'content_type':units[0]['content_type'],'canonical_unit_ids':ids,'support_unit_ids':list(dict.fromkeys(i for u in units for i in u['dependency_unit_ids'] if i not in ids)),'source_word_ids':source_ids,'support_source_word_ids':support_ids,'source_spans':spans,'pdf_pages':sorted({u['pdf_page'] for u in units}),'source_references':[u['source_resource'] for u in units],'unit_parts':parts,'per_unit_verification':{u['unit_id']:u['verification_status'] for u in units},'section_metadata':[{'candidate_id':u['section_candidate_id'],'verification':u['structure_verification'],'semantic_relation_verified':False} for u in units],'image_evidence':[v for u in units for v in u['image_evidence']],'dependency_status':'RESOLVED_BY_CANONICAL_GATE','length_estimator':LENGTH_ID,'estimated_length':n,'oversized':n>config['soft_maximum'],'atomic_exception':n>config['soft_maximum'] and len(units)==1,'content_hash':digest(text),'configuration_hash':digest(config),'schema_version':SCHEMA,'knowledge_base_authorized':False}

def validate_chunks(units,chunks,config):
    byid={u['unit_id']:u for u in units};valid_ids=set(byid);covered=set();seen=set();primary=set();support=set();oversized=0
    if len(byid)!=len(units):raise ValueError('Duplicated canonical units')
    owners=set()
    for u in units:
        gate=u['gate_metadata']
        if gate['corpus_eligible'] is not True or gate['index_eligibility'] is not True or gate['gate_status']!='ACCEPTED':raise ValueError('Ineligible canonical unit')
        if not set(u['dependency_unit_ids'])<=valid_ids:raise ValueError('Missing eligible dependency')
        current=set(u['primary_source_word_ids'])
        if owners&current:raise ValueError('Duplicate primary source ownership')
        owners.update(current)
        if {s['word_id'] for s in u['source_spans']}!=current|set(u['support_source_word_ids']):raise ValueError('Invalid unit source span mapping')
    for chunk in chunks:
        ids=chunk['canonical_unit_ids']
        if not ids or len(ids)!=len(set(ids)) or not set(ids)<=valid_ids:raise ValueError('Invalid canonical unit membership')
        members=[byid[i] for i in ids]
        expected=make_chunk(members,config)
        if chunk!=expected:raise ValueError('Unsupported content/provenance modification')
        if chunk['chunk_id'] in seen:raise ValueError('Duplicated chunk ID')
        if any(not compatible(a,b,config) for a,b in zip(members,members[1:])):raise ValueError('Unsafe packing across source gap/type/page')
        seen.add(chunk['chunk_id']);covered.update(ids);primary.update(chunk['source_word_ids']);support.update(chunk['support_source_word_ids']);oversized+=chunk['oversized']
    wanted={i for u in units for i in u['primary_source_word_ids']}
    if covered!=set(byid) or primary!=wanted:raise ValueError('Eligible unit/source span loss')
    lengths=sorted(c['estimated_length'] for c in chunks);total_occurrences=sum(len(c['canonical_unit_ids']) for c in chunks)
    return {'PASS':True,'eligible_unit_preservation':len(covered)/len(byid) if byid else 1,'source_span_preservation':len(primary)/len(wanted) if wanted else 1,'eligible_units':len(byid),'primary_native_words':len(primary),'chunks':len(chunks),'unresolved_leakage':0,'atomic_violations':0,'dependency_violations':0,'invalid_provenance':0,'unsupported_content_modifications':0,'unit_redundancy_rate':(total_occurrences-len(covered))/total_occurrences if total_occurrences else 0,'oversized_chunks':oversized,'oversized_rate':oversized/len(chunks) if chunks else 0,'length_distribution':{'min':lengths[0] if lengths else 0,'p50':lengths[len(lengths)//2] if lengths else 0,'p95':lengths[min(len(lengths)-1,int(len(lengths)*.95))] if lengths else 0,'max':lengths[-1] if lengths else 0,'mean':sum(lengths)/len(lengths) if lengths else 0},'content_types':dict(Counter(c['content_type'] for c in chunks))}
