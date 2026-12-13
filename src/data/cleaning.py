"""Deterministic reference-free audit and structured corpus preparation."""
import argparse,json,sys,re
from collections import Counter,defaultdict
from pathlib import Path
from ocr_pipeline.storage import Store,read_json,sha,canonical,install_guard
from ocr_pipeline.geometry import stable_id
import production
from corpus_cleaning import analyze,clean_page,normalize

BASE=production.MODULE_ROOT.parents[1]/'data/structured_corpus'

def inputs(root):
    manifest,run,rid=production.collect(root)
    reports=sorted((root/'reports').glob('integrity-*.json'),key=lambda p:p.stat().st_mtime_ns)
    if not reports:raise ValueError('Production integrity report required')
    report=read_json(reports[-1])
    if not report.get('PASS') or sorted(r['page'] for r in report['pages'])!=production.PAGES:raise ValueError('Full production integrity required')
    production.hashes(report['files'])
    files=dict(report['files']);files[str(reports[-1])]=sha(reports[-1]);files[str(root/'production_config.json')]=sha(root/'production_config.json')
    latest=sorted((root/'run').glob('processing_manifest-*.json'))[-1]
    if str(latest) not in report['files']:raise ValueError('Latest production run not covered by integrity report')
    return manifest,run,files

def hierarchy(analyses):
    nodes=[];stack=[];warnings=[];chapter='unassigned';per_chapter=defaultdict(lambda:Counter());last_chapter=None
    for page in analyses:
        for h in sorted(page['headings'],key=lambda x:(x['bbox'][1],x['bbox'][0])):
            if h['role']=='chapter':
                number=int(h['number']) if h.get('number') else None
                if last_chapter is None and number!=1:
                    warnings.append({'heading_id':h['heading_id'],'reason':'chapter_listing_before_first_chapter; front matter candidate'})
                    nodes.append(h|{'role':'chapter_listing_candidate','parent_id':'document'});continue
                if last_chapter is not None and number is not None and number!=last_chapter+1:warnings.append({'heading_id':h['heading_id'],'reason':'chapter_sequence_requires_review'})
                chapter=h['text'];stack=[];last_chapter=number
            while stack and stack[-1]['level']>=h['level']:stack.pop()
            if h['level']>1 and (not stack or stack[-1]['level']!=h['level']-1):warnings.append({'heading_id':h['heading_id'],'reason':'missing_or_skipped_parent'})
            nodes.append(h|{'parent_id':stack[-1]['heading_id'] if stack else 'document'});stack.append(h)
        page['chapter_candidate']=chapter;page['matter']='glossary_candidate' if stack and stack[-1]['role']=='glossary' else 'front_matter_candidate' if chapter=='unassigned' else 'main_matter_candidate'
        per_chapter[chapter].update(native_words=page['native_words'],accepted_words=page['accepted_export_words'],review_items=len(page['review_items']))
    return {'nodes':nodes,'warnings':warnings,'chapter_statistics':{k:dict(v) for k,v in per_chapter.items()},'verification':'INFERRED; hierarchy consistency checked, visual correctness not asserted'}

def summarize(analyses):
    types=Counter();priority=Counter();classes=Counter();reasons=Counter();totals=Counter()
    for a in analyses:
        types.update(a['block_types']);totals.update(native_words=a['native_words'],accepted_words=a['accepted_export_words'],review_items=len(a['review_items']),review_bundles=len(a['bundles']))
        priority.update(q['severity'] for q in a['review_items']);classes.update(q['classification'] for q in a['review_items'])
        for q in a['review_items']:reasons.update(q['reasons'])
    return {'counts':dict(totals),'content_types':dict(types),'review_priority':dict(priority),'review_classification':dict(classes),'review_reasons':dict(reasons),
        'accepted_coverage':totals['accepted_words']/totals['native_words'] if totals['native_words'] else None,'accuracy':'NOT_EVALUABLE: no ground truth used','knowledge_base_authorized':False}

def audit(root,output):
    manifest,run,files=inputs(root);analyses=[];margins=defaultdict(set)
    for r in run['results']:
        page,gated=production.inspect_page(Path(r['artifact_directory']),r,manifest['source_hash']);a=analyze(page,gated);analyses.append(a)
        for b in page['blocks']:
            if b['content_type']=='text' and (b['bbox'][3]<page['height']*.12 or b['bbox'][1]>page['height']*.92):
                text,_=normalize(b['selected_content'])
                if text:margins[text].add(page['page_number'])
    tree=hierarchy(analyses);summary=summarize(analyses)
    noise=[{'text':text,'pages':sorted(pages),'status':'REPEATED_MARGIN_CANDIDATE_NOT_DELETED'} for text,pages in sorted(margins.items()) if len(pages)>=max(3,len(analyses)//5)]
    output.mkdir(parents=True);store=Store(output)
    store.json('audit.json',summary);store.json('document_structure.json',tree);store.json('page_audit.json',analyses);store.json('margin_candidates.json',noise)
    store.json('input_manifest.json',{'production_root':str(root),'source_hash':manifest['source_hash'],'files':files})
    store.json('audit_seal.json',{'files':store.files()})
    print(json.dumps(summary,ensure_ascii=False))

def write_lines(path,values):
    with path.open('x',encoding='utf-8') as stream:
        for value in values:stream.write(json.dumps(value,ensure_ascii=False,sort_keys=True)+'\n')

def build(root,output,audit_root,pages=None,review_records=None):
    manifest,run,files=inputs(root);audit_manifest=read_json(audit_root/'input_manifest.json')
    if audit_manifest['source_hash']!=manifest['source_hash'] or audit_manifest['production_root']!=str(root):raise ValueError('Audit source mismatch')
    production.hashes({str(audit_root/p):h for p,h in read_json(audit_root/'audit_seal.json')['files'].items()})
    production.hashes(audit_manifest['files'])
    selection=production.PAGES if pages is None else pages
    if len(selection)!=len(set(selection)) or not set(selection)<=set(production.PAGES):raise ValueError('Invalid cleaning page selection')
    records=[]
    if review_records:
        data=read_json(review_records);records=data['records'] if isinstance(data,dict) else data;files[str(review_records)]=sha(review_records)
        for r in records:
            if r['page'] not in selection:raise ValueError('Review outside cleaning selection')
            files[r['evidence']['image']]=sha(r['evidence']['image'])
    dictionary_path=read_json(root/'production_config.json')['dictionary'];dictionary=[e['term'] for e in read_json(dictionary_path)['entries']]
    noise=[x['text'] for x in read_json(audit_root/'margin_candidates.json')];analyses=[];index=[];normalizations=corrections=0
    tree=read_json(audit_root/'document_structure.json')
    output.mkdir(parents=True);store=Store(output)
    # Runtime forbids dataset/benchmark reads and mutation of production inputs.
    config=read_json(root/'production_config.json');install_guard(output,config['access_policy'])
    for r in run['results']:
        if r['page_number'] not in selection:continue
        folder=Path(r['artifact_directory']);page,gated=production.inspect_page(folder,r,manifest['source_hash']);document=read_json(folder/'automatic_before_gate.json')
        one=clean_page(document,gated,manifest['config_hash'],sha(folder/'automatic_before_gate.json'),[x for x in records if x['page']==r['page_number']],dictionary,noise)
        if not one['raw_preserved']:raise ValueError('Raw source mutation during cleaning')
        byblock={b['content_id']:b for b in one['blocks']}
        for unit in one['units']:
            box=unit.get('bbox') or next((byblock[i]['bbox'] for i in unit['block_ids'] if i in byblock),[0,0,0,0])
            preceding=[h for h in tree['nodes'] if h['role']!='chapter_listing_candidate' and (h['page']<r['page_number'] or h['page']==r['page_number'] and h['bbox'][1]<=box[1])]
            unit['section_candidate_id']=preceding[-1]['heading_id'] if preceding else 'document'
            unit['structure_verification']='INFERRED_SOURCE_AUDIT; requires source review'
        prefix=f"pages/page-{r['page_number']:04d}/";dest=store.path(prefix+'blocks.jsonl');write_lines(dest,one['blocks']);write_lines(store.path(prefix+'units.jsonl'),one['units'])
        write_lines(store.path(prefix+'transformations.jsonl'),one['transformations']);store.json(prefix+'review.json',{'items':one['analysis']['review_items'],'bundles':one['analysis']['bundles']})
        eligible=[u['unit_id'] for u in one['units'] if u['corpus_eligible']];unresolved=[u['unit_id'] for u in one['units'] if not u['corpus_eligible']]
        store.json(prefix+'eligibility.json',{'eligible_unit_ids':eligible,'unresolved_unit_ids':unresolved,'knowledge_base_authorized':False})
        analyses.append(one['analysis']);normalizations+=sum(t['kind']=='NORMALIZATION' for t in one['transformations']);corrections+=one['corrections']
        index.append({'pdf_page':r['page_number'],'blocks':prefix+'blocks.jsonl','units':prefix+'units.jsonl','eligibility':prefix+'eligibility.json','printed_page_candidates':one['analysis']['printed_page_candidates'],
            'source_snapshot':str(folder/'automatic_before_gate.json'),'source_snapshot_sha256':sha(folder/'automatic_before_gate.json'),'source_image':page['source_image'],'source_image_sha256':page['source_image_sha256']})
    if sorted(p['pdf_page'] for p in index)!=sorted(selection):raise ValueError('Missing selected corpus pages')
    before=summarize([p for p in read_json(audit_root/'page_audit.json') if p['page'] in selection]);after=summarize(analyses)
    store.json('document.json',{'document_id':'corpus_'+manifest['source_hash'][:20],'source_hash':manifest['source_hash'],'pages':index,'structure':tree,'structure_scope':'Source audit context, including headings outside pilot selection','knowledge_base_authorized':False})
    store.json('quality_report.json',{'before':before,'after':after,'normalizations':normalizations,'source_review_corrections':corrections,'restored_native_words':max(0,after['counts']['accepted_words']-before['counts']['accepted_words']),'reviewed_restoration_scope':'Explicit valid new source review only','semantic_accuracy':'NOT_EVALUABLE','full_document':selection==production.PAGES})
    production.hashes(files)
    store.json('manifest.json',{'source_hash':manifest['source_hash'],'pages':selection,'inputs':files,'audit_seal_sha256':sha(audit_root/'audit_seal.json'),
        'implementation':{str(p):sha(p) for p in [Path(__file__).resolve(),Path(__file__).with_name('corpus_cleaning.py')]},'outputs':store.files(),'knowledge_base_authorized':False})
    print('Corpus prepared:',len(index),'pages; normalization',normalizations,'source reviews',corrections)

def validate(output):
    m=read_json(output/'manifest.json');production.hashes(m['inputs']);production.hashes(m['implementation']);production.hashes({str(output/p):h for p,h in m['outputs'].items()})
    doc=read_json(output/'document.json');global_ids=set()
    for entry in doc['pages']:
        blocks=[json.loads(x) for x in (output/entry['blocks']).read_text('utf-8').splitlines()];units=[json.loads(x) for x in (output/entry['units']).read_text('utf-8').splitlines()]
        snapshot=read_json(entry['source_snapshot']);raw={w['word_id'] for w in snapshot['pages'][0]['raw_words']};owned=[i for b in blocks for i in b['source_word_ids']]
        if set(owned)!=raw or len(owned)!=len(raw) or global_ids&raw:raise ValueError('Source span loss/duplication')
        global_ids.update(raw);e=read_json(output/entry['eligibility']);yes={u['unit_id'] for u in units if u['corpus_eligible']}
        if yes!=set(e['eligible_unit_ids']) or yes&set(e['unresolved_unit_ids']):raise ValueError('Corpus eligibility index mismatch')
        if any(u['corpus_eligible']!=eligible_local(u) for u in units):raise ValueError('Corpus gate eligibility changed')
    if sorted(p['pdf_page'] for p in doc['pages'])!=sorted(m['pages']):raise ValueError('Corpus page index mismatch')
    print('PASS: corpus hashes, source spans, stable eligibility and provenance; semantic accuracy not evaluated')

def eligible_local(unit):
    from ocr_pipeline.eligibility import eligible
    return eligible(unit)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['audit','run','validate','statistics']);p.add_argument('--source-root',type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--audit-root',type=Path);p.add_argument('--pages');p.add_argument('--reviews',type=Path);a=p.parse_args()
    output=a.output.resolve()
    if output==BASE.resolve() or not output.is_relative_to(BASE.resolve()):raise ValueError('Use a separate output under data/structured_corpus/')
    if a.command in {'audit','run'}:
        if output.exists():raise FileExistsError('Preserve history: choose an unused output directory')
        if not a.source_root:p.error('--source-root required')
        root=a.source_root.resolve()
        if a.command=='audit':audit(root,output)
        else:
            if not a.audit_root:p.error('--audit-root required')
            pages=[int(n) for n in a.pages.split(',')] if a.pages else None
            build(root,output,a.audit_root.resolve(),pages,a.reviews.resolve() if a.reviews else None)
    elif a.command=='validate':validate(output)
    else:validate(output);print(json.dumps(read_json(output/'quality_report.json'),ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as error:print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(2)
