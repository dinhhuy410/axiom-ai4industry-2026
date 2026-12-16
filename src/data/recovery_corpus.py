"""Apply explicit local source reviews using the existing full corpus builder."""
import argparse,json,sys
from pathlib import Path
from collections import defaultdict,Counter
import cleaning,corpus_cleaning
from recovery_review import apply_recovery
from ocr_pipeline.storage import read_json,sha

def verify_reviews(reviews,receipt):
    records=read_json(reviews)['records'];grouped=defaultdict(list)
    for r in records:grouped[r['page']].append(r)
    manifest=read_json(cleaning.BASE/'source_audit/input_manifest.json');root=Path(manifest['production_root'])
    expected_config=read_json(root/'production_manifest.json')['config_hash']
    run=read_json(sorted((root/'run').glob('processing_manifest-*.json'))[-1]);results=[]
    for page_records in grouped.values():
        page=page_records[0]['page'];entry=next(x for x in run['results'] if x['page_number']==page);path=Path(entry['artifact_directory'])/'automatic_before_gate.json';doc=read_json(path)
        result,gated,audit=apply_recovery(doc,page_records,sha(path),expected_config)
        results.append({'page':page,'records':len(audit),'accepted_words':gated['coverage']['accepted_export_word_count'],'raw_preserved':result['pages'][0]['raw_words']==doc['pages'][0]['raw_words']})
        print('Verified page',page,'records',len(audit),flush=True)
    if not all(r['raw_preserved'] for r in results):raise ValueError('Raw source mutation')
    with receipt.open('x',encoding='utf-8') as f:json.dump({'PASS':True,'reviews_sha256':sha(reviews),'records':len(records),'pages':results,'human_verified':False},f,indent=2)

def validate_structure(structure,source_hash):
    if structure.get('source_hash')!=source_hash or structure.get('human_verified') is not False:raise ValueError('Reviewed hierarchy source binding mismatch')
    nodes=structure['nodes'];ids={n['heading_id'] for n in nodes};checked={}
    if len(ids)!=len(nodes):raise ValueError('Duplicate reviewed heading ID')
    for node in nodes:
        if node['parent_id']!='document' and node['parent_id'] not in ids:raise ValueError('Unknown reviewed heading parent')
        for path,expected in [(node['source_image'],node['source_image_sha256']),(node['snapshot'],node['snapshot_sha256'])]:
            if path not in checked:checked[path]=sha(path)
            if checked[path]!=expected:raise ValueError('Stale reviewed heading evidence')
        doc=read_json(node['snapshot']);p=doc['pages'][0]
        if doc['source_hash']!=source_hash or p['page_number']!=node['page'] or not set(node['source_word_ids'])<={w['word_id'] for w in p['raw_words']}:raise ValueError('Reviewed heading source span mismatch')
        seen={node['heading_id']};parent=node['parent_id'];byid={n['heading_id']:n for n in nodes}
        while parent!='document':
            if parent in seen:raise ValueError('Cyclic hierarchy')
            seen.add(parent);parent=byid[parent]['parent_id']
    return True

def build(source,output,audit,reviews,structure_path=None):
    if output==cleaning.BASE.resolve() or not output.is_relative_to(cleaning.BASE.resolve()):raise ValueError('Recovery output must be a separate corpus under data/structured_corpus/')
    if output.exists():raise FileExistsError('Preserve prior corpus; choose an unused output')
    original=corpus_cleaning.apply_review;original_read=cleaning.read_json
    structure=read_json(structure_path) if structure_path else None
    if structure:validate_structure(structure,read_json(source/'production_manifest.json')['source_hash'])
    def reviewed_read(path):
        if structure and Path(path).resolve()==(audit/'document_structure.json').resolve():return structure
        return original_read(path)
    try:
        corpus_cleaning.apply_review=apply_recovery
        cleaning.read_json=reviewed_read
        cleaning.build(source,output,audit,review_records=reviews)
    finally:
        corpus_cleaning.apply_review=original;cleaning.read_json=original_read
    # Existing output manifest covers the builder; a companion seal also pins adapters.
    paths=[Path(__file__).resolve(),Path(__file__).with_name('recovery_review.py'),Path(__file__).with_name('recovery_math.py'),reviews]
    if structure_path:paths.append(structure_path)
    seal={'implementation_and_reviews':{str(p.resolve()):sha(p) for p in paths},'corpus_manifest_sha256':sha(output/'manifest.json'),'semantic_accuracy':'NOT_EVALUABLE','knowledge_base_authorized':False}
    with (output/'recovery_seal.json').open('x',encoding='utf-8') as f:json.dump(seal,f,indent=2)

def validate(output):
    cleaning.validate(output);seal=read_json(output/'recovery_seal.json')
    cleaning.production.hashes(seal['implementation_and_reviews'])
    if seal['corpus_manifest_sha256']!=sha(output/'manifest.json'):raise ValueError('Recovery corpus manifest changed')
    print('PASS: source recovery implementation and review seal')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['verify-reviews','run','validate','statistics']);p.add_argument('--reviews',type=Path);p.add_argument('--receipt',type=Path);p.add_argument('--source-root',type=Path);p.add_argument('--output',type=Path);p.add_argument('--audit-root',type=Path);p.add_argument('--structure',type=Path);a=p.parse_args()
    if a.command=='verify-reviews':verify_reviews(a.reviews.resolve(),a.receipt.resolve())
    elif a.command=='run':build(a.source_root.resolve(),a.output.resolve(),a.audit_root.resolve(),a.reviews.resolve(),a.structure.resolve() if a.structure else None)
    else:
        validate(a.output.resolve())
        if a.command=='statistics':print(json.dumps(read_json(a.output/'quality_report.json'),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
