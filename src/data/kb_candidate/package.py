"""Portable candidate package and provisional Data/KB-only adapter."""
from pathlib import Path
from .common import SCHEMA,read,lines,write,write_lines,digest,inventory,verify_files
from .chunking import pack,validate_chunks
from .lexical import BM25

def build_index(documents,config):
    """Candidate adapter; does not implement or modify the team's Retrieval module."""
    return BM25(list(documents),config)

def context_links(units):
    good={u['unit_id'] for u in units}
    for u in units:
        if not set(u['dependency_unit_ids'])<=good:raise ValueError('Unresolved context dependency')
        yield {'unit_id':u['unit_id'],'eligible_dependency_unit_ids':u['dependency_unit_ids'],'relation':'SOURCE_REVIEWED_TABLE_HEADERS' if u['dependency_unit_ids'] else 'NO_EXPANSION','section_candidate_id':u['section_candidate_id'],'section_relation_verified':False,'parent_id':u['parent_id'],'parent_auto_expansion':False,'context_scope':u['context_scope']}

def build(root,units,documents,config,input_hash,dataset_hash):
    root=Path(root)
    if root.exists():raise FileExistsError('Preserve existing candidate package')
    root.mkdir(parents=True);chunks=pack(units,config);stats=validate_chunks(units,chunks,config);index=build_index(chunks,config)
    write_lines(root/'chunks.jsonl',chunks);write_lines(root/'canonical_collection.jsonl',units)
    write(root/'documents.json',documents);write(root/'configuration.json',config)
    write_lines(root/'source_map.jsonl',({'unit_id':u['unit_id'],'pdf_page':u['pdf_page'],'source_hash':u['source_hash'],'source_resource':u['source_resource'],'primary_source_word_ids':u['primary_source_word_ids'],'support_source_word_ids':u['support_source_word_ids'],'source_spans':u['source_spans'],'image_evidence':u['image_evidence']} for u in units))
    write_lines(root/'context_map.jsonl',context_links(units));write(root/'index'/'inverted.json',index.payload());write(root/'reports'/'integrity.json',stats)
    write(root/'reports'/'policy.json',{'release_status':'VALIDATED_CANDIDATE','selection_status':'PROVISIONAL_INTERNAL_EVALUATION','knowledge_base_authorized':False,'semantic_accuracy':'NOT_ESTABLISHED','official_retrieval_integration':False,'external_resources':'Source image resource IDs require authorized external resolver; PDF and images not redistributed','pending_approvals':['independent peer review','mentor approval','official Retrieval contract agreement','licensing/source distribution authorization before redistribution'],'canonical_vs_search':'Search normalization is applied only at tokenization; canonical text unchanged','eligibility_policy':'Inherited source-bound canonical gate; eligible does not imply human verified','source_word_count_note':'Includes image-derived figure-owned words; compare accepted native OCR words separately'})
    files=inventory(root);manifest={'schema':SCHEMA,'candidate_id':'kb_'+digest({'input':input_hash,'config':config,'schema':SCHEMA}),'source_corpus_manifest_sha256':input_hash,'dataset_seal_sha256':dataset_hash,'configuration_sha256':digest(config),'release_status':'VALIDATED_CANDIDATE','knowledge_base_authorized':False,'files':files}
    write(root/'manifest.json',manifest);return manifest

class Candidate:
    def __init__(self,root,*,verify_index=False):
        self.root=Path(root);self.manifest=read(self.root/'manifest.json')
        if self.manifest.get('schema')!=SCHEMA or self.manifest.get('knowledge_base_authorized') is not False or self.manifest.get('release_status') not in {'CANDIDATE','VALIDATED_CANDIDATE'}:raise ValueError('Invalid candidate release authorization/schema')
        required={'chunks.jsonl','canonical_collection.jsonl','documents.json','configuration.json','source_map.jsonl','context_map.jsonl','index/inverted.json','reports/integrity.json','reports/policy.json'}
        if set(self.manifest.get('files',{}))!=required:raise ValueError('Incomplete or unknown candidate artifact inventory')
        verify_files(self.root,self.manifest['files']);self.config=read(self.root/'configuration.json')
        policy=read(self.root/'reports/policy.json')
        if policy.get('knowledge_base_authorized') is not False or policy.get('release_status')!=self.manifest['release_status']:raise ValueError('Candidate policy/authorization conflict')
        if digest(self.config)!=self.manifest['configuration_sha256']:raise ValueError('Config hash mismatch')
        self.units=lines(self.root/'canonical_collection.jsonl');self.chunks=lines(self.root/'chunks.jsonl');self.integrity=validate_chunks(self.units,self.chunks,self.config);self.bychunk={c['chunk_id']:c for c in self.chunks}
        self.index=BM25.from_payload(read(self.root/'index'/'inverted.json'))
        if self.index.ids!=[c['chunk_id'] for c in self.chunks] or self.index.config!=self.config:raise ValueError('Invalid index/chunk mapping')
        if verify_index:
            expected=build_index(self.chunks,self.config)
            if digest(expected.payload())!=digest(self.index.payload()):raise ValueError('Index content/ranking parity failed')
        source_map=lines(self.root/'source_map.jsonl');context=lines(self.root/'context_map.jsonl')
        wanted=[{'unit_id':u['unit_id'],'pdf_page':u['pdf_page'],'source_hash':u['source_hash'],'source_resource':u['source_resource'],'primary_source_word_ids':u['primary_source_word_ids'],'support_source_word_ids':u['support_source_word_ids'],'source_spans':u['source_spans'],'image_evidence':u['image_evidence']} for u in self.units]
        if source_map!=wanted or context!=list(context_links(self.units)):raise ValueError('Source/context map consistency failed')
    def search(self,query,k=10):
        if not isinstance(query,str) or type(k) is not int or k<0:raise ValueError('Search requires a text query and a nonnegative integer k')
        return [{'source_id':self.bychunk[cid]['source_id'],'chunk_id':cid,'source_span':self.bychunk[cid]['source_spans'],'text':self.bychunk[cid]['canonical_text'],'query_variant':query,'retriever':'candidate_bm25_reference','rank':rank,'raw_score':score,'selected_reason':'lexical BM25; candidate-only; semantic correctness not established','canonical_unit_ids':self.bychunk[cid]['canonical_unit_ids'],'source_references':self.bychunk[cid]['source_references']} for rank,(cid,score) in enumerate(self.index.search(query,k),1)]

def offline_probe(root,output):
    """Run after caller blocks sockets, before constructing Candidate."""
    import socket
    blocked=False
    try:socket.create_connection(('example.invalid',443),timeout=.01)
    except PermissionError:blocked=True
    if not blocked:raise ValueError('Network blockade is not active')
    candidate=Candidate(root);rows=candidate.search('Điều kiện truyền thông RS-485 và tốc độ truyền',5)
    if not rows:raise ValueError('Offline search returned no result')
    write(output,{'network_blocked':True,'package_integrity':candidate.integrity,'search_results':len(rows),'ranking_sha256':digest([(r['chunk_id'],r['raw_score']) for r in rows]),'package_root':str(Path(root).resolve()),'knowledge_base_authorized':False})
