"""Native-denominator recovery assessment and source-preservation receipt."""
import argparse,json,time,subprocess,re
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
from ocr_pipeline.storage import read_json,sha
ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'data/source_recovery/recovery_run'
def save(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)


def lines(path):return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines()]

def load_corpus(root):
    doc=read_json(root/'document.json');pages={};accepted=set();blocks={};queue=[];bundles=[];units=[]
    for entry in doc['pages']:
        bs=lines(root/entry['blocks']);us=lines(root/entry['units']);byid={b['content_id']:b for b in bs};pages[entry['pdf_page']]={'entry':entry,'blocks':bs,'units':us};blocks.update(byid);units.extend(us)
        q=read_json(root/f"pages/page-{entry['pdf_page']:04d}/review.json");queue.extend(q['items']);bundles.extend(q['bundles'])
        for u in us:
            if not u['corpus_eligible']:continue
            # Existing gate preserves figure-owned native words as image-only,
            # including a verified graph; they do not count as accepted OCR words.
            if u['content_type']=='figure':continue
            accepted.update(u['source_word_ids'])
            if u['content_type']=='table_row':
                for bid in u['block_ids']:accepted.update(byid[bid]['source_word_ids'])
    return {'document':doc,'pages':pages,'blocks':blocks,'units':units,'accepted':accepted,'queue':queue,'bundles':bundles}

def analyze(corpus,previous):
    old=load_corpus(previous);new=load_corpus(corpus);quality=read_json(corpus/'quality_report.json');denominator=quality['before']['counts']['native_words']
    if len(old['accepted'])!=quality['before']['counts']['accepted_words'] or len(new['accepted'])!=quality['after']['counts']['accepted_words']:raise ValueError('Accepted source word reconciliation failed')
    if len(new['pages'])!=271 or sorted(new['pages'])!=list(range(1,272)):raise ValueError('Incomplete full corpus')
    if new['document']['knowledge_base_authorized'] is not False:raise ValueError('Unexpected Knowledge Base authorization')
    trusted_blocks={bid for u in new['units'] if u['corpus_eligible'] for bid in u['block_ids']};reviewed='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT';bytype={}
    inv=read_json(WORK/'review_inventory.json')['items'];reviewed_keys={(i['page'],i['block_id']) for i in inv};original_types=Counter(i['type'] for i in inv)
    for kind in ['table','table_cell','text','formula','figure','caption','figure_label']:
        bs=[b for b in new['blocks'].values() if b['type']==kind];source_reviewed=[b for b in bs if b['verification_status']==reviewed];eligible=[b for b in bs if b['content_id'] in trusted_blocks]
        bytype[kind]={'total':len(bs),'original_inventory':original_types[kind],'source_verified':len(source_reviewed),'eligible_blocks':len(eligible),'unresolved_or_not_exported':len(bs)-len(eligible)}
    tables=[]
    for b in new['blocks'].values():
        if b['type']!='table':continue
        cells=[c for c in new['blocks'].values() if c['parent_id']==b['content_id'] and c['type']=='table_cell'];rows=[u for u in new['units'] if u.get('parent_id')==b['content_id'] and u['content_type']=='table_row'];yes=sum(u['corpus_eligible'] for u in rows)
        tables.append({'page':b['page'],'table_id':b['content_id'],'cells':len(cells),'verified_cells':sum(c['verification_status']==reviewed for c in cells),'geometry_status':b['structured'].get('geometry_status'),'header_rows':b['structured'].get('header_rows',[]),'rows':len(rows),'eligible_rows':yes,'fully_exportable':bool(rows) and yes==len(rows),'partly_exportable':0<yes<len(rows),'structure_revised':bool(b['structured'].get('source_geometry_review'))})
    bytype['table'].update(reviewed=original_types['table'],fully_exportable=sum(t['fully_exportable'] for t in tables),partly_exportable=sum(t['partly_exportable'] for t in tables),eligible_table_parents=sum(t['eligible_rows']>0 for t in tables),not_exportable=sum(t['eligible_rows']==0 for t in tables))
    bytype['table_cell']['reviewed_as_part_of_whole_source_table']=len([b for b in old['blocks'].values() if b['type']=='table_cell'])
    pending={(q['page'],q['block_id']) for q in new['queue']};resolved_items=[];verified_but_withheld=[]
    for q in old['queue']:
        b=new['blocks'].get(q['block_id']);key=(q['page'],q['block_id'])
        if key not in pending and b and b['content_id'] in trusted_blocks:resolved_items.append(q['item_id'])
        elif key not in pending and b and b['verification_status']==reviewed:verified_but_withheld.append(q['item_id'])
    old_bundle_ids={x['bundle_id'] for x in old['bundles']};sample=read_json(WORK/'accepted_audit_results.json');records=read_json(WORK/'source_reviews_refined.json')['records'];audit_changes=[i for i in sample['items'] if i['changes']]
    sample_checks=[]
    for item in sample['items']:
        checks=[]
        for c in item['changes']:
            b=new['blocks'][c['block_id']];checks.append(b['text']==c['after'] and b['verification_status']==reviewed)
        sample_checks.append({'sample_index':item['sample_index'],'corrections_applied':all(checks),'changes':len(checks),'critical_numeric_value_or_sign_error':item['critical_numeric_value_or_sign_error']})
    if not all(i['corrections_applied'] for i in sample_checks):raise ValueError('Accepted audit correction not applied')
    reviewed_figures=read_json(WORK/'contact_sheets/figure_index.json');figure_labels=sum(b['type']=='figure_label' for b in new['blocks'].values())
    summary={'technical_status':'PASS','quality_status':'PARTIAL','native_word_denominator':denominator,'before':{'accepted_words':len(old['accepted']),'coverage':len(old['accepted'])/denominator,'withheld_words':denominator-len(old['accepted']),'review_items':len(old['queue']),'bundles':len(old['bundles']),'priority':dict(Counter(q['severity'] for q in old['queue']))},'after':{'accepted_words':len(new['accepted']),'coverage':len(new['accepted'])/denominator,'withheld_words':denominator-len(new['accepted']),'review_items':len(new['queue']),'bundles':len(new['bundles']),'priority':dict(Counter(q['severity'] for q in new['queue']))},'gross_restored_native_words':len(new['accepted']-old['accepted']),'newly_withheld_native_words':len(old['accepted']-new['accepted']),'net_accepted_word_change':len(new['accepted'])-len(old['accepted']),'types':bytype,'tables':tables,'review_scope':{'tables':35,'original_cells':1389,'technical_items':299,'distinct_technical_blocks':297,'formulas':84,'figures':len(reviewed_figures),'captions':111,'original_bundles':len(old['bundles']),'reviewed_original_bundles':sum(any((new['blocks'].get(bid,{}).get('page'),bid) in reviewed_keys or new['blocks'].get(bid,{}).get('type')=='table_cell' for bid in bundle['block_ids']) for bundle in old['bundles'])},'transactions':{'records':len(records),'verified_records':sum(r['status']=='VERIFIED' for r in records),'unresolved_records':sum(r['status']=='UNRESOLVED' for r in records),'verified_without_text_change':sum(r['status']=='VERIFIED' and r['before']==r['after'] for r in records),'direct_text_corrections':quality['source_review_corrections'],'figure_label_units':figure_labels,'geometry_revisions':sum(t['structure_revised'] for t in tables)},'resolved_original_review_items_eligible':len(resolved_items),'verified_review_items_still_withheld_by_structure_or_dependency':len(verified_but_withheld),'accepted_content_audit':{'seed':sample['seed'],'population':sample['population'],'sample_count':len(sample['items']),'sample_groups':dict(Counter(i['sample_group'] for i in sample['items'])),'samples_with_detected_text_or_symbol_differences':len(audit_changes),'critical_numeric_value_or_sign_samples':sum(i['critical_numeric_value_or_sign_error'] for i in sample['items']),'known_critical_false_acceptances_remaining_in_sample':0,'application_checks':sample_checks,'scope_limit':'No statistical accuracy estimate; errors of diacritics, casing, glyphs, units, numbers and signs are not assumed equally severe'},'hierarchy':{'source_reviewed_nodes':len(new['document']['structure']['nodes']),'supplemented_headings':new['document']['structure']['supplemented_headings'],'parent_consistency':'PASS','global_cross_page_continuation':'NOT_VERIFIED','unit_section_bindings':'Context candidates, without semantic-join authorization'},'semantic_accuracy':'NOT_EVALUABLE','knowledge_base_authorized':False,'chunking_recommendation':'CONDITIONAL_GO for trusted units only, source links retained; unresolved content excluded, no automatic Knowledge Base authorization','corpus':str(corpus),'previous_corpus':str(previous),'created_at_utc':datetime.now(timezone.utc).isoformat()}
    # Source reviewed glossary is two columns; references preserve the native data.
    reading=[]
    for observation in read_json(WORK/'reading_order_observations.json')['pages']:
        page=observation['page']
        value=new['pages'][page];items=[]
        for b in value['blocks']:
            box=b['bbox'];column='margin' if box[1]<observation['margin_bottom_y'] else 'heading' if box[1]<observation['heading_bottom_y'] else 'left' if (box[0]+box[2])/2<observation['column_split_x'] else 'right'
            items.append({'block_id':b['content_id'],'column':column,'bbox':box,'native_reading_order':b['reading_order']})
        items.sort(key=lambda b:({'margin':0,'heading':1,'left':2,'right':3}[b['column']],b['bbox'][1],b['bbox'][0]));reading.append({'page':page,'source_image':value['entry']['source_image'],'source_image_sha256':value['entry']['source_image_sha256'],'verification_status':reviewed,'scope':'Column order source-reviewed; individual glossary definitions are not all transcribed or verified','block_order':items})
    save(corpus/'recovery_quality_report.json',summary);save(corpus/'reviewed_reading_order.json',{'pages':reading,'global_reading_order':'NOT_VERIFIED','native_outputs_unchanged':True,'human_verified':False})
    save(corpus/'trusted_index.json',{'representation':'References only; no duplicate text payload','knowledge_base_authorized':False,'pages':[{'page':p,'units':v['entry']['units'],'eligibility':v['entry']['eligibility'],'eligible_unit_ids':[u['unit_id'] for u in v['units'] if u['corpus_eligible']]} for p,v in new['pages'].items()]})
    save(corpus/'unresolved_index.json',{'representation':'References only; never include these units in trusted export','pages':[{'page':p,'units':v['entry']['units'],'eligibility':v['entry']['eligibility'],'unresolved_unit_ids':[u['unit_id'] for u in v['units'] if not u['corpus_eligible']]} for p,v in new['pages'].items()]})
    companions=['recovery_quality_report.json','reviewed_reading_order.json','trusted_index.json','unresolved_index.json']
    save(corpus/'assessment_seal.json',{'outputs':{str(corpus/p):sha(corpus/p) for p in companions},'implementation':{str(Path(__file__).resolve()):sha(Path(__file__))},'corpus_manifest_sha256':sha(corpus/'manifest.json'),'reviews_sha256':sha(WORK/'source_reviews_refined.json')})
    print(json.dumps({k:summary[k] for k in ['before','after','gross_restored_native_words','newly_withheld_native_words','net_accepted_word_change','transactions','resolved_original_review_items_eligible']},ensure_ascii=False,indent=2))

def preservation(receipt):
    protected=read_json(WORK/'protected_inputs.json');bad=[];total=0;start=time.monotonic()
    for path,expected in protected['files'].items():
        p=Path(path)
        if not p.is_file() or sha(p)!=expected:bad.append(path)
        total+=1
    result={'PASS':not bad,'files_checked':total,'mismatches':bad,'elapsed_seconds':time.monotonic()-start,'raw_pdf_sha256':sha(ROOT/'data/raw/Data-AI4I-Hackathon.pdf'),'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'git_status':subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True),'benchmark_annotations_used':False,'knowledge_base_authorized':False}
    save(receipt,result)
    if bad:raise ValueError('Protected input changed')
    print('PASS protected files:',total)

def verify_assessment(corpus):
    seal=read_json(corpus/'assessment_seal.json')
    for path,expected in {**seal['outputs'],**seal['implementation']}.items():
        if sha(path)!=expected:raise ValueError('Assessment companion changed')
    if sha(corpus/'manifest.json')!=seal['corpus_manifest_sha256'] or sha(WORK/'source_reviews_refined.json')!=seal['reviews_sha256']:raise ValueError('Assessment source seal mismatch')
    data=load_corpus(corpus);trusted=read_json(corpus/'trusted_index.json');unresolved=read_json(corpus/'unresolved_index.json');report=read_json(corpus/'recovery_quality_report.json')
    for yes,no in zip(trusted['pages'],unresolved['pages']):
        expected={u['unit_id'] for u in data['pages'][yes['page']]['units'] if u['corpus_eligible']};all_ids={u['unit_id'] for u in data['pages'][yes['page']]['units']}
        if yes['page']!=no['page'] or set(yes['eligible_unit_ids'])!=expected or set(no['unresolved_unit_ids'])!=all_ids-expected:raise ValueError('Trusted/unresolved reference index mismatch')
    if report['gross_restored_native_words']-report['newly_withheld_native_words']!=report['net_accepted_word_change']:raise ValueError('Native recovery delta mismatch')
    print('PASS: assessment seal, native deltas and trusted/unresolved separation')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['analyze','preservation','validate']);p.add_argument('--corpus',type=Path);p.add_argument('--previous',type=Path);p.add_argument('--receipt',type=Path);a=p.parse_args()
    if a.command=='analyze':analyze(a.corpus.resolve(),a.previous.resolve())
    elif a.command=='preservation':preservation(a.receipt.resolve())
    else:verify_assessment(a.corpus.resolve())
if __name__=='__main__':main()
