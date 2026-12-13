"""Replay fusion/gate from sealed Development caches; never run OCR or freeze a candidate."""
import argparse
from copy import deepcopy
from pathlib import Path
from ocr_pipeline.storage import read_json,sha,canonical,Store,install_guard
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.eligibility import validate_export
from production_metrics import score_views

MODULE=Path(__file__).resolve().parent

def verify_files(files):
    for path,digest in files.items():
        if sha(path)!=digest:raise ValueError('Checksum mismatch: '+str(path))

def verify(root):
    seal=read_json(root/'diagnostic_receipt.json')
    verify_files(seal['inputs']);verify_files({str(root/p):h for p,h in seal['outputs'].items()})
    verify_files(seal['implementation'])
    for p in (root/'pages').glob('*/automatic_after_gate.json'):validate_export(read_json(p))
    print('PASS: cached diagnostic inputs, outputs, implementation and canonical export')

def replay(run_root,output):
    run_root=run_root.resolve();output=output.resolve()
    if output.exists():raise FileExistsError('Choose a new diagnostics directory; history is immutable')
    repo=MODULE.parents[1]
    if output.is_relative_to(repo) or output.is_relative_to(run_root) or run_root.is_relative_to(output):
        raise ValueError('Diagnostics must be outside the repository and the historical run')
    candidate=read_json(run_root/'candidate/manifest.json');config=read_json(run_root/'candidate/resolved_config.json')
    historical_seal=read_json(run_root/'prediction_seal.json')
    if historical_seal['candidate_sha256']!=sha(run_root/'candidate/manifest.json'):raise ValueError('Historical seal/candidate mismatch')
    verify_files(historical_seal['files'])
    if sha(run_root/'candidate/resolved_config.json')!=candidate['config_sha256']:raise ValueError('Historical configuration mismatch')
    if sha(candidate['source_pdf'])!=candidate['source_pdf_sha256']:raise ValueError('Source PDF mismatch')
    manifest_path=sorted((run_root/'run').glob('processing_manifest-*.json'))[-1]
    run=read_json(manifest_path)
    if not run['all_required_outputs_present'] or sorted(p['page_number'] for p in run['results'])!=sorted(candidate['pages']):
        raise ValueError('Incomplete or inconsistent cached Development selection')
    implementation={str(p):sha(p) for p in MODULE.rglob('*.py')}
    implementation[str(MODULE/'config/ocr.json')]=sha(MODULE/'config/ocr.json')
    inputs={str(run_root/'candidate/manifest.json'):sha(run_root/'candidate/manifest.json'),
        str(run_root/'candidate/resolved_config.json'):candidate['config_sha256'],
        str(run_root/'prediction_seal.json'):sha(run_root/'prediction_seal.json'),str(manifest_path):sha(manifest_path),
        str(run_root/'evaluation/metrics.json'):sha(run_root/'evaluation/metrics.json'),candidate['source_pdf']:candidate['source_pdf_sha256'],
        config['dictionary']:config['dictionary_sha256'],**historical_seal['files']}
    verify_files({config['dictionary']:config['dictionary_sha256']})
    store=Store(output);output.mkdir(parents=True)
    dataset=Path(candidate['dataset_root']);dataset_manifest=dataset/'dataset_manifest.json'
    # Only explicitly sealed Development annotation files may be opened, after replay snapshots are written.
    install_guard(output,config['access_policy'],list(candidate['reference_hashes_opaque'])+[str(dataset_manifest)])
    config=deepcopy(config)
    config['algorithm_sources']={p.name:sha(p) for p in (MODULE/'ocr_pipeline').glob('*.py')}
    store.json('diagnostic_config.json',config)
    terms=[entry['term'] for entry in read_json(config['dictionary'])['entries']]
    olddocs=[];oldgates=[];docs=[];gates=[];preservation=[]
    for item in run['results']:
        folder=Path(item['artifact_directory'])
        verify_files({str(folder/p):h for p,h in item['files'].items()})
        inputs.update({str(folder/p):h for p,h in item['files'].items()})
        old=read_json(folder/'automatic_before_gate.json');oldgate=read_json(folder/'automatic_after_gate.json')
        page=read_json(folder/'page_input.json');page['config_hash']=canonical(config)
        raw=old['pages'][0]['raw_words'];fast=read_json(folder/'ocr/fast/result.json')['words']
        components=read_json(folder/'components.json');flags=read_json(folder/'selective_reocr.json')['flags']
        updated=fuse(page,raw,fast,components,config,terms,flags);updated['variant']='cached_automatic_diagnostic'
        gated=gate(updated);validate_export(gated)
        if updated['pages'][0]['raw_words']!=raw:raise ValueError('Raw source words changed')
        if updated['pages'][0]['recognition_words']!=old['pages'][0]['recognition_words']:raise ValueError('Automatic text changed in risk-only replay')
        if [b['source_word_ids'] for b in updated['pages'][0]['blocks']]!=[b['source_word_ids'] for b in old['pages'][0]['blocks']]:raise ValueError('Source ownership/order changed')
        prefix=f"pages/page-{page['page_number']:04d}/"
        store.json(prefix+'automatic_before_gate.json',updated);store.json(prefix+'automatic_after_gate.json',gated)
        preservation.append({'page':page['page_number'],'raw_preserved':True,'automatic_text_preserved':True,'ownership_and_order_preserved':True})
        olddocs.append(old);oldgates.append(oldgate);docs.append(updated);gates.append(gated)
    store.json('cached_snapshot_receipt.json',{'files':store.files(),'candidate_created':False,'inference_performed':False})
    # Scoring is a separate step: no reference text or geometry participates in fusion or grouping.
    refs={}
    for p in read_json(dataset_manifest)['pages']:
        if p['split']!='development' or p['pdf_page_1based'] not in candidate['pages']:continue
        path=dataset/p['annotation_file'];expected=candidate['reference_hashes_opaque'].get(str(path))
        if not expected or sha(path)!=expected:raise ValueError('Development reference mismatch')
        refs[p['pdf_page_1based']]=p|{'annotations':[a for a in read_json(path)['annotations'] if a['verification_status']=='verified' and a.get('metric_eligible',True)]}
    inputs.update(candidate['reference_hashes_opaque']);inputs[str(dataset_manifest)]=sha(dataset_manifest)
    if len(refs)!=len(candidate['pages']):raise ValueError('Incomplete Development reference scope')
    before=score_views(olddocs,oldgates,refs);after=score_views(docs,gates,refs)
    frozen=read_json(run_root/'evaluation/metrics.json')
    for key in before:
        if key!='reading_order_grouped_v1' and before[key]!=frozen[key]:raise ValueError('Legacy metric replay differs: '+key)
    store.json('before_metrics.json',before);store.json('after_metrics.json',after)
    summary={'scope':'CACHED DEVELOPMENT DIAGNOSTICS ONLY; not fresh production validation','pages':candidate['pages'],
        'metric_definition_preserved':True,'source_preservation':preservation,'human_verified':0,'assistant_review_applied':False,
        'before':{k:before[k] for k in ['known_critical_false_acceptance','critical_annotated_errors','critical_false_negatives','critical_recall','detector','safe_content_false_rejection','coverage','review','reading_order_blocks']},
        'after':{k:after[k] for k in ['known_critical_false_acceptance','critical_annotated_errors','critical_false_negatives','critical_recall','detector','safe_content_false_rejection','coverage','review','reading_order_blocks']},
        'new_reading_order':after['reading_order_grouped_v1']}
    store.json('summary.json',summary)
    verify_files(inputs)
    store.json('diagnostic_receipt.json',{'inputs':inputs,'outputs':store.files(),'implementation':implementation,'candidate_created':False})
    print('PASS: cache replay; critical false acceptance',len(before['known_critical_false_acceptance']),'->',len(after['known_critical_false_acceptance']))

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['replay','verify'])
    parser.add_argument('--run-root',type=Path);parser.add_argument('--output-root',required=True,type=Path)
    args=parser.parse_args()
    if args.command=='verify':verify(args.output_root.resolve())
    else:
        if args.run_root is None:parser.error('--run-root is required for replay')
        replay(args.run_root,args.output_root)

if __name__=='__main__':main()
