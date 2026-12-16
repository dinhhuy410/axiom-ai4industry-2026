"""Read-only cached Development diagnostics and fixed synthetic quality metrics; no inference."""
import argparse,json,sys,time
from copy import deepcopy
from pathlib import Path

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-root',type=Path,required=True)
    parser.add_argument('--package-root',type=Path,default=Path(__file__).resolve().parents[2]/'src/data')
    parser.add_argument('--development-run',type=Path);args=parser.parse_args()
    if args.output_root.exists() and any(args.output_root.iterdir()):raise ValueError('Use a fresh output directory')
    args.output_root.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(args.package_root.resolve()))
    from quality_cases import measure
    from ocr_pipeline.storage import sha
    from ocr_pipeline.gate import gate
    from ocr_pipeline.risk import risk_for_word,native_lines
    import psutil
    start=time.perf_counter();synthetic=measure(args.output_root/'synthetic');cached=[]
    if args.development_run:
        manifests=sorted(args.development_run.glob('processing_manifest-*.json'))
        if not manifests:raise ValueError('No cached processing manifest')
        manifest=json.loads(manifests[-1].read_text(encoding='utf-8'))
        if not {i['page_number'] for i in manifest['results']}<={69,102}:raise ValueError('This validation accepts only Development 69 and 102')
        from ocr_pipeline import table_geometry
        proposal=getattr(table_geometry,'detect_table_regions',lambda path:[])
        for item in manifest['results']:
            folder=Path(item['artifact_directory']);doc=json.loads((folder/'automatic_before_gate.json').read_text(encoding='utf-8'));p=doc['pages'][0]
            if sha(p['source_image'])!=p['source_image_sha256']:raise ValueError('Cached source image hash mismatch')
            regions=proposal(p['source_image']);layout=json.loads((folder/'components.json').read_text(encoding='utf-8'))['layout']['items']
            from ocr_pipeline.geometry import iou
            fast=json.loads((folder/'ocr/fast/result.json').read_text(encoding='utf-8'))['words']
            context={w['word_id']:line['text'] for line in native_lines(p['raw_words']) for w in line['words']}
            p['word_risks']={w['word_id']:risk_for_word(w,fast,context[w['word_id']]) for w in p['raw_words']}
            result=gate(doc);preserved=p['raw_words']==result['document']['pages'][0]['raw_words']
            cached.append({'page':item['page_number'],'native_denominator':len(p['raw_words']),'geometry_candidates':len(regions),
              'maximum_overlap_with_cached_layout_not_ground_truth':max([iou(r['bbox'],l['bbox']) for r in regions for l in layout if l['label']=='table'] or [0]),
              'accepted_export_words':result['coverage']['accepted_export_word_count'],'coverage':result['coverage']['accepted_export_fraction'],
              'review_regions':len(result['review_queue']['items']),'source_preservation':preserved,'image_hash':sha(p['source_image']),
              'CER_WER_Technical_TableIntegrity_CellAccuracy_FormulaIntegrity_Figure_Label_ReadingOrder':'NOT_EVALUABLE: no verified annotation input to this diagnostic',
              'scope':'Risk/gate replay and independent geometry only; no recognition output changed'})
    report={'synthetic':synthetic,'cached_development':cached,'seconds':time.perf_counter()-start,'RSS_after_MiB':psutil.Process().memory_info().rss/2**20,
      'available_RAM_after_MiB':psutil.virtual_memory().available/2**20,'model_inference':False,'references_read':False,'human_verified':0,
      'metric_scope':'Synthetic denominators fixed in protocol; cached ROI overlap is diagnostic only, not formal detection accuracy'}
    with (args.output_root/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':main()
