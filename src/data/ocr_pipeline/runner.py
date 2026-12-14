"""Explicit-input sequential extraction with immutable attempts and validated resume."""
import argparse,datetime,math,os,time
from pathlib import Path
from PIL import Image
from .storage import Store,read_json,sha,canonical,stable_id,install_guard
from .contracts import component,error,word_ids,validate_page
from .backend import ModelBackend
from .text import run_ocr
from .specialized import normalize_layout,extract_formulas,extract_figures,crop
from .tables import extract_tables
from .fusion import fuse
from .gate import gate
from .detector import detect
from .risk import native_lines
from .eligibility import VERSION as ELIGIBILITY_VERSION,validate_export

def priority(flag):
    reasons=flag['reasons']
    return (0 if 'possible_omitted_heading' in reasons else 1 if 'duplicate_line_or_caption' in reasons or 'caption_text_review' in reasons else
      2 if 'numeric_unit_or_confusable_symbol' in reasons else 3 if 'fast_best_disagreement' in reasons else 4,flag['bbox'][1],flag['bbox'][0])

def selective(page,primary,fast,layout,store,config):
    flags=detect(primary,fast,page['width'],page['height'],layout);selected=sorted(flags,key=priority)[:config['selective_limit']];records=[]
    for flag in selected:
        try:
            b=flag['bbox'];box=[b[0]-12,b[1]-12,b[2]+12,b[3]+12];key=stable_id(page['source_hash'],page['page_number'],'reocr',[flag['id'],box])
            evidence=crop(page,box,store,f'selective/{key}/input.png',gray=True)
            psm=6 if flag['native_index'] is None and b[3]-b[1]>70 else 7
            result=run_ocr(evidence['image'],store.path(f'selective/{key}/ocr'),config,psm=psm,language='vie',offset=evidence['bbox'][:2])
            records.append({'flag':flag,'evidence':evidence,'candidate_text':result['raw_text'],'words':result['words'],'status':result['status'],
              'automatic_replacement':False,'selection':'RETAIN_PRIMARY_PENDING_SOURCE_REVIEW'})
        except Exception as failure:records.append({'flag':flag,'status':'FAILED','error':str(failure),'automatic_replacement':False})
    return {'status':'SUCCESS' if all(r['status']!='FAILED' for r in records) else 'FAILED','flags':flags,'candidates':records,
      'policy':'At most six fresh alternate OCR sidecars; primary words unchanged'}

def technical_recovery(page,words,tables,backend,store,config):
    targets=[]
    for table in tables['items']:
        for cell in table['cells']:
            if cell.get('evidence') and cell.get('text') and __import__('re').search(r'\d.*[Q0Ω]',cell['text']):targets.append(cell)
    records=[]
    for cell in targets[:config['selective_limit']]:
        try:
            result=backend.call('recognition',cell['evidence']['image'],cell['cell_id']);candidate=result['payload'];text=candidate['rec_text'];current=__import__('re').sub(r'\s+','',cell['text'] or '');clean=__import__('re').sub(r'\s+','',text)
            cell['alternatives'].append({'text':text,'source':'fresh_Paddle_line','confidence':candidate['rec_score'],'bbox':cell['bbox'],'native_unit':'line'})
            accepted=bool(__import__('re').fullmatch(r'[+-]?\d+(?:[.,]\d+)?[kMmµ]?Ω',clean) and candidate['rec_score']>=.9 and current in {clean[:-1]+'Q',clean[:-1]+'0'})
            if accepted:cell['text']=text;cell['selected_source']='fresh_native_numeric_conflict_candidate'
            records.append({'cell_id':cell['cell_id'],'candidate':candidate,'selected_existing_candidate':accepted,'verification_status':'UNRESOLVED'})
        except Exception as failure:records.append({'cell_id':cell['cell_id'],'status':'FAILED','error':str(failure)})
    return {'status':'NOT_APPLICABLE' if not targets else 'FAILED' if records and all(r.get('status')=='FAILED' for r in records) else 'SUCCESS','records':records,'candidate_limit':config['selective_limit']}

def required_valid(attempt,identity):
    try:
        checkpoint=attempt/'completion.json'
        if not checkpoint.exists():return False
        data=read_json(checkpoint)
        if data.get('eligibility_version')!=ELIGIBILITY_VERSION:return False
        mandatory={'page_input.json','automatic_before_gate.json','automatic_after_gate.json','components.json','timings.json',
          'trusted_export_candidate.json','unresolved_content.json','review_queue.json','correction_audit.json','selective_reocr.json','technical_recovery.json',
          'ocr/best/result.json','ocr/best/raw.txt','ocr/best/raw.tsv','ocr/fast/result.json','ocr/fast/raw.txt','ocr/fast/raw.tsv'}
        if not mandatory<={Path(name).as_posix() for name in data.get('files',{})}:return False
        if any(not (attempt/name).resolve().is_relative_to(attempt.resolve()) for name in data['files']):return False
        if not (data['identity']==identity and data['status'] in {'COMPLETE','COMPLETE_WITH_UNRESOLVED'} and all((attempt/p).is_file() and sha(attempt/p)==h for p,h in data['files'].items())):return False
        source=read_json(attempt/'page_input.json');validate_page(source)
        gated=read_json(attempt/'automatic_after_gate.json');validate_export(gated)
        if read_json(attempt/'trusted_export_candidate.json')!=gated['trusted_export']:return False
        return Path(source['source_image']).is_file() and sha(source['source_image'])==source['source_image_sha256']
    except (OSError,ValueError,KeyError,TypeError):return False

def next_attempt(store,number,identity):
    page_root=store.path(f'pages/page-{number:04d}');page_root.mkdir(exist_ok=True)
    existing=sorted(page_root.glob('attempt-*'))
    for attempt in reversed(existing):
        if required_valid(attempt,identity):return attempt,True
    indices=[int(p.name.rsplit('-',1)[1]) for p in existing if p.name.rsplit('-',1)[1].isdigit()]
    return page_root/f'attempt-{max(indices,default=0)+1:04d}',False

def execute(source_pdf,numbers,output_root,config_path,image_manifest=None,backend_factory=None):
    config=read_json(config_path);store=Store(output_root);store.root.mkdir(parents=True,exist_ok=True)
    install_guard(store.root,config['access_policy']);start=time.perf_counter();source_pdf=Path(source_pdf).resolve();source_hash=sha(source_pdf)
    if config.get('source_pdf_sha256') and source_hash!=config['source_pdf_sha256']:raise ValueError('Source PDF identity mismatch; extraction stopped')
    for name,digest in config.get('algorithm_sources',{}).items():
        path=Path(__file__).resolve().parent/name
        if sha(path)!=digest:raise ValueError('Algorithm source version changed; create a new candidate config and output root')
    if len(set(numbers))!=len(numbers) or any(n<1 for n in numbers):raise ValueError('Invalid or duplicate PDF page selection')
    denied=config['access_policy'].get('denied_pages_by_source',{}).get(source_hash,[])
    if set(numbers)&set(denied):raise PermissionError('Selected PDF pages are isolated from this extraction run')
    for model in config['models'].values():
        if any(sha(p)!=h for p,h in model['files'].items()):raise ValueError('Pinned local model integrity failure')
    for p,h in config['traineddata'].items():
        if sha(p)!=h:raise ValueError('Traineddata integrity failure')
    if sha(config['engine'])!=config['engine_sha256'] or sha(config['dictionary'])!=config['dictionary_sha256']:raise ValueError('Pinned executable/dictionary changed')
    images=read_json(image_manifest) if image_manifest else {'pages':{}}
    if images.get('source_pdf_sha256',source_hash)!=source_hash:raise ValueError('Rendered-image source PDF mismatch')
    identity={'source_hash':source_hash,'config_hash':canonical(config),'pages':numbers,
      'image_manifest_hash':sha(image_manifest) if image_manifest else None};run_id=canonical(identity)
    identity_path=store.path('run_identity.json')
    if identity_path.exists():
        if read_json(identity_path)['identity']!=identity:raise ValueError('Resume identity mismatch; choose a new output root')
    else:store.json('run_identity.json',{'identity':identity,'run_id':run_id,'source_pdf':str(source_pdf)})
    if not store.path('resolved_config.json').exists():store.json('resolved_config.json',config)
    config_for_worker=store.path('resolved_config.json');backend=(backend_factory or ModelBackend)(store.root,config,config_for_worker)
    dictionary=read_json(config['dictionary']);terms=[e['term'] for e in dictionary['entries']];results=[];resumed=[]
    try:
        for number in numbers:
            if time.perf_counter()-start>config['budget_seconds']:break
            page_identity=canonical([run_id,number]);attempt,is_resumed=next_attempt(store,number,page_identity)
            if is_resumed:
                results.append(read_json(attempt/'completion.json'));resumed.append(number);continue
            local=Store(attempt);attempt.mkdir(parents=True,exist_ok=True);before=time.perf_counter();timings={};errors=[]
            try:
                entry=images.get('pages',{}).get(str(number));render_start=time.perf_counter()
                if entry:
                    image_path=Path(entry['image']).resolve()
                    if sha(image_path)!=entry['sha256']:raise ValueError('Source image checksum mismatch')
                    with Image.open(image_path) as im:width,height=im.size
                    if [width,height]!=[entry['width'],entry['height']] or entry['dpi']!=config['dpi']:raise ValueError('Rendered image coordinate contract mismatch')
                    render_status='REUSED_VERIFIED_RENDER'
                else:
                    import pymupdf
                    with pymupdf.open(source_pdf) as pdf:
                        if number>len(pdf):raise ValueError('PDF page out of range')
                        pix=pdf[number-1].get_pixmap(dpi=config['dpi'],colorspace=pymupdf.csRGB,alpha=False);image_path=local.path('source.png');pix.save(image_path);width,height=pix.width,pix.height
                    render_status='FRESH_RENDER'
                page={'document_id':stable_id(source_hash,0,'document',source_hash),'source_pdf':str(source_pdf),'source_hash':source_hash,
                  'page_number':number,'source_image':str(image_path),'source_image_sha256':sha(image_path),'width':width,'height':height,'dpi':config['dpi'],'config_hash':identity['config_hash']}
                validate_page(page);local.json('page_input.json',page);timings['render_seconds']=time.perf_counter()-render_start;timings['render_status']=render_status
                def ocr(image,relative,**kwargs):return run_ocr(image,local.path(relative),config,**kwargs)
                t=time.perf_counter();best=ocr(image_path,'ocr/best');fast=run_ocr(image_path,local.path('ocr/fast'),config,family='fast');timings['whole_page_OCR_seconds']=time.perf_counter()-t
                if best['status']=='FAILED':raise RuntimeError('Mandatory whole-page OCR failed')
                words=word_ids(page,best['words']);fast_words=fast['words'];components={}
                t=time.perf_counter()
                try:components['layout']=normalize_layout(backend.call('layout',image_path,f'page-{number}')['payload'],page)
                except Exception as failure:components['layout']=component('FAILED',errors=[error('layout',failure)])
                timings['layout_seconds']=time.perf_counter()-t;layout=components['layout']['items']
                t=time.perf_counter();components['tables']=extract_tables(page,words,layout,backend,local,config,ocr);timings['table_seconds']=time.perf_counter()-t
                t=time.perf_counter();components['formulas']=extract_formulas(page,words,layout,backend,local,config);timings['formula_seconds']=time.perf_counter()-t
                t=time.perf_counter();components['figures']=extract_figures(page,words,layout,local,ocr);timings['figure_seconds']=time.perf_counter()-t
                t=time.perf_counter();recovery=technical_recovery(page,words,components['tables'],backend,local,config);local.json('technical_recovery.json',recovery);timings['technical_recovery_seconds']=time.perf_counter()-t
                t=time.perf_counter();reocr=selective(page,words,fast_words,layout,local,config);local.json('selective_reocr.json',reocr);timings['selective_reocr_seconds']=time.perf_counter()-t
                t=time.perf_counter();doc=fuse(page,words,fast_words,components,config,terms,reocr['flags']);local.json('automatic_before_gate.json',doc);timings['fusion_seconds']=time.perf_counter()-t
                t=time.perf_counter();gated=gate(doc);timings['gate_seconds']=time.perf_counter()-t
                local.json('automatic_after_gate.json',gated);local.json('trusted_export_candidate.json',gated['trusted_export']);local.json('unresolved_content.json',gated['unresolved_content']);local.json('review_queue.json',gated['review_queue']);local.json('correction_audit.json',doc['pages'][0]['correction_audit'])
                local.json('components.json',components);local.json('timings.json',timings)
                if sha(image_path)!=page['source_image_sha256']:raise ValueError('Source image changed during extraction')
                failed=[k for k,c in components.items() if c['status']=='FAILED']
                if reocr['status']=='FAILED':failed.append('selective_reocr')
                if recovery['status']=='FAILED':failed.append('technical_recovery')
                if best['status']=='EMPTY':failed.append('empty_primary_OCR')
                status='PARTIAL' if failed else 'COMPLETE_WITH_UNRESOLVED' if gated['unresolved_content']['units'] else 'COMPLETE'
                metadata={'page_number':number,'identity':page_identity,'status':status,'failed_components':failed,'seconds':time.perf_counter()-before,'source_image_sha256':page['source_image_sha256']}
            except Exception as failure:
                critical=isinstance(failure,(ValueError,PermissionError));metadata={'page_number':number,'identity':page_identity,'status':'FAILED' if critical else 'PARTIAL',
                  'errors':[error('page',failure,'document' if critical else 'page','SOURCE_INTEGRITY' if critical else 'PROCESSING_ERROR')],'seconds':time.perf_counter()-before}
                local.json('page_error.json',metadata)
                if critical:
                    metadata['files']=local.files();local.json('completion.json',metadata);results.append(metadata);raise
            metadata['eligibility_version']=ELIGIBILITY_VERSION
            metadata['artifact_directory']=str(attempt);metadata['files']=local.files();local.json('completion.json',metadata);results.append(metadata)
            print('Page',number,metadata['status'],round(metadata['seconds'],2),flush=True)
    finally:backend.close()
    if sha(source_pdf)!=source_hash:raise ValueError('Source PDF changed during extraction; do not use exports')
    final={'run_id':run_id,'identity':identity,'results':results,'resumed_pages':resumed,'seconds':time.perf_counter()-start,'model_resource_records':backend.records,
      'processed_page_count':len(results),'all_required_outputs_present':all(r['status'] in {'COMPLETE','COMPLETE_WITH_UNRESOLVED'} for r in results) and len(results)==len(numbers),
      'no_review_input':True,'annotation_input':False,'human_verified':0}
    if final['all_required_outputs_present']:
        files={str(p.relative_to(store.root)):sha(p) for item in results for p in Path(item['artifact_directory']).glob('*.json')
          if p.name in {'automatic_before_gate.json','automatic_after_gate.json','components.json','completion.json'}}
        lock_name='automatic_prediction_lock.json'
        if store.path(lock_name).exists():
            existing=read_json(store.path(lock_name))
            if existing.get('files')!=files:
                number=1
                while store.path(f'automatic_prediction_lock-{number:03d}.json').exists():number+=1
                lock_name=f'automatic_prediction_lock-{number:03d}.json'
        if not store.path(lock_name).exists():
            store.json(lock_name,{'config_hash':identity['config_hash'],'run_id':run_id,'pages':numbers,'files':files,
              'evaluation_not_started':True,'all_required_outputs_present':True})
        final['prediction_lock_file']=lock_name
    index=0
    while store.path(f'processing_manifest-{index:03d}.json').exists():index+=1
    store.json(f'processing_manifest-{index:03d}.json',final)
    return final

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-pdf',required=True);p.add_argument('--pages',required=True,nargs='+',type=int);p.add_argument('--output-root',required=True)
    p.add_argument('--config',required=True);p.add_argument('--images');a=p.parse_args();result=execute(a.source_pdf,a.pages,a.output_root,a.config,a.images)
    print('Processed',result['processed_page_count'],'complete',result['all_required_outputs_present'])
    if not result['all_required_outputs_present']:raise SystemExit(2)

if __name__=='__main__':main()
