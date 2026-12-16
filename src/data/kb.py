"""Load, search and validate the prebuilt Data/KB candidate without OCR resources."""
import argparse,json,sys
from pathlib import Path
from kb_candidate.common import canonical,read,lines,write,file_sha
from kb_candidate.package import Candidate,build
from kb_handoff import Resources,validate_corpus,verify_delivery

def main():
    root=Path(__file__).resolve().parents[2];p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['status','search','validate','verify-data','resolve-source','rebuild']);p.add_argument('--root',type=Path,default=root);p.add_argument('--candidate',type=Path,default=Path('data/knowledge_base_candidates/selected_candidate'));p.add_argument('--corpus',type=Path,default=Path('data/structured_corpus/corpus_source_refined'));p.add_argument('--manifest',type=Path,default=Path('data/handoff/delivery_manifest.json'));p.add_argument('--resources',type=Path,default=Path('data/handoff/resource_manifest.json'));p.add_argument('--query',default='Điều kiện truyền thông RS-485');p.add_argument('--top-k',type=int,default=3);p.add_argument('--deep',action='store_true');p.add_argument('--resource-id');p.add_argument('--source-root',type=Path);p.add_argument('--output',type=Path);a=p.parse_args();root=a.root.resolve()
    def location(path):return path if path.is_absolute() else root/path
    if a.command=='verify-data':print(canonical(verify_delivery(root,location(a.manifest))));return 0
    if a.command=='resolve-source':
        if not a.resource_id:raise ValueError('--resource-id is required')
        print(Resources(root,location(a.resources)).resolve(a.resource_id,a.source_root));return 0
    candidate=Candidate(location(a.candidate),verify_index=a.deep)
    if a.command=='search':
        if not a.query.strip() or not 1<=a.top_k<=100:raise ValueError('Provide a nonempty query and top-k between 1 and 100')
        print(canonical(candidate.search(a.query,a.top_k)))
    elif a.command=='status':print(canonical({'status':candidate.manifest['release_status'],'chunks':len(candidate.chunks),'eligible_units':len(candidate.units),'configuration':candidate.config,'knowledge_base_authorized':False,'load_policy':'prebuilt JSON postings; no OCR, chunk packing or index construction'}))
    elif a.command=='validate':
        corpus=validate_corpus(root,location(a.corpus),candidate,location(a.resources));print(canonical({'PASS':True,'candidate':candidate.integrity,'corpus':corpus,'index_parity_rebuilt':a.deep,'knowledge_base_authorized':False}))
    elif a.command=='rebuild':
        if a.output is None:raise ValueError('--output is required and must be a new directory')
        output=location(a.output);manifest=build(output,candidate.units,read(location(a.candidate)/'documents.json'),candidate.config,candidate.manifest['source_corpus_manifest_sha256'],candidate.manifest['dataset_seal_sha256'])
        if manifest!=candidate.manifest:raise ValueError('Deterministic rebuild mismatch')
        print(canonical({'PASS':True,'manifest_sha256':file_sha(output/'manifest.json'),'canonical_artifacts_identical':True}))
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,OSError,KeyError,TypeError,json.JSONDecodeError) as error:
        print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(2)
