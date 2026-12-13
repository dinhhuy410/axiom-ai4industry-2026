"""Standard-library-only access to prebuilt data and portable provenance."""
from pathlib import Path
from kb_candidate.common import read,lines,file_sha,verify_files,digest,canonical
from kb_candidate.package import Candidate

class Resources:
    def __init__(self,root,manifest):
        self.root=Path(root).resolve();self.manifest=read(manifest)
    def resolve(self,resource_id,external_root=None):
        entry=self.manifest['resources'].get(resource_id)
        if entry is None:raise ValueError('Unknown resource ID')
        base=Path(external_root).resolve() if external_root else self.root
        relative=entry.get('external_relative_path') if external_root else entry.get('relative_path')
        if not relative:raise FileNotFoundError('Source image is optional and not bundled; supply an authorized source resource root')
        target=(base/relative).resolve()
        if not target.is_relative_to(base):raise ValueError('Resource path escapes configured root')
        if file_sha(target)!=entry['sha256']:raise ValueError('Resource checksum mismatch')
        return target

def validate_corpus(root,corpus,candidate,resource_manifest):
    root=Path(root);corpus=Path(corpus);manifest=read(corpus/'manifest.json');verify_files(corpus,manifest['outputs']);doc=read(corpus/'document.json');trusted=read(corpus/'trusted_index.json');unresolved=read(corpus/'unresolved_index.json');byid={u['unit_id']:u for u in candidate.units};wanted=set();raw_owned=set();all_raw=set();resolver=Resources(root,resource_manifest);tp={p['page']:set(p['eligible_unit_ids']) for p in trusted['pages']};np={p['page']:set(p['unresolved_unit_ids']) for p in unresolved['pages']};resources=resolver.manifest['resources'];actual_pages=set()
    if doc['knowledge_base_authorized'] is not False or doc['source_hash']!=candidate.units[0]['source_hash']:raise ValueError('Corpus source/authorization mismatch')
    if file_sha(corpus/'manifest.json')!=candidate.manifest['source_corpus_manifest_sha256']:raise ValueError('Candidate corpus lineage mismatch')
    for entry in doc['pages']:
        page=entry['pdf_page'];actual_pages.add(page);native_units=lines(corpus/entry['units']);blocks={b['content_id']:b for b in lines(corpus/entry['blocks'])};e=read(corpus/entry['eligibility']);yes=set(e['eligible_unit_ids']);no=set(e['unresolved_unit_ids'])
        if yes&no or yes!=tp[page] or no!=np[page] or yes|no!={u['unit_id'] for u in native_units}:raise ValueError('Corpus eligibility/index conflict')
        snapshot_id='snapshot:'+entry['source_snapshot_sha256'];snapshot=read(resolver.resolve(snapshot_id));source=snapshot['pages'][0];raw={w['word_id']:w for w in source['raw_words']}
        if all_raw&set(raw):raise ValueError('Duplicate source words across pages')
        all_raw.update(raw)
        if snapshot['source_hash']!=doc['source_hash'] or source['source_image_sha256']!=entry['source_image_sha256']:raise ValueError('Snapshot/image source mismatch')
        for unit in native_units:
            uid=unit['unit_id'];is_eligible=unit.get('index_eligibility') is True and unit.get('gate_status')=='ACCEPTED' and unit.get('eligibility_version')=='source_bound_eligibility_v1'
            if (uid in yes)!=is_eligible or unit.get('corpus_eligible') is not is_eligible:raise ValueError('Canonical eligibility conflict')
            if uid not in yes:continue
            wanted.add(uid)
            if uid not in byid:raise ValueError('Eligible canonical unit missing from package')
            packaged=byid[uid]
            if packaged['canonical_selected_content']!=unit['selected_content'] or packaged['content_type']!=unit['content_type'] or packaged['block_ids']!=unit['block_ids']:raise ValueError('Canonical content changed')
            if packaged['source_hash']!=doc['source_hash'] or packaged['pdf_page']!=page:raise ValueError('Source lineage changed')
            expected_primary=set(unit['source_word_ids'])
            if unit['content_type']=='table_row':
                expected_primary={word for bid in unit['block_ids'] for word in blocks[bid]['source_word_ids']}
                for part in packaged['canonical_parts']:
                    b=blocks[part['block_id']]
                    if part['text']!=b['text'] or part['row']!=b['structured']['row'] or part['column']!=b['structured']['column'] or part['source_word_ids']!=b['source_word_ids']:raise ValueError('Table cell/header changed')
            if set(packaged['primary_source_word_ids'])!=expected_primary or raw_owned&expected_primary:raise ValueError('Canonical ownership mismatch')
            raw_owned.update(expected_primary)
            for span in packaged['source_spans']:
                original=raw.get(span['word_id'])
                if original is None or span['bbox']!=original['bbox'] or span['native_index']!=original['native_index']:raise ValueError('Source span geometry changed')
    if wanted!=set(byid) or actual_pages!=set(range(1,272)):raise ValueError('Missing/extra corpus units or pages')
    return {'PASS':True,'pages':len(actual_pages),'native_words':len(all_raw),'eligible_units':len(wanted),'eligible_source_words_including_image_graph_words':len(raw_owned),'unresolved_units':sum(len(v) for v in np.values()),'source_snapshot_checksums':'PASS','canonical_content_preservation':1.0,'source_span_preservation':1.0,'source_images':'EXTERNAL_OPTIONAL; hashes and bbox bindings verified, pixels not opened','historical_seals':'Preserved unchanged; external archival closure is optional, not required for runtime'}

def verify_delivery(root,manifest):
    value=read(manifest)
    if value['knowledge_base_authorized'] is not False:raise ValueError('Invalid release authorization')
    verify_files(Path(root),value['files']);return {'PASS':True,'files':len(value['files']),'bytes':value['bytes'],'knowledge_base_authorized':False}
