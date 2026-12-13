"""Compile explicit assistant observations into source-bound transactions."""
import re
from collections import defaultdict
from copy import deepcopy
from PIL import Image
from ocr_pipeline.risk import native_lines
from ocr_pipeline.geometry import stable_id
from ocr_pipeline.storage import read_json,sha,canonical
from source_recovery_workbench import WORK,pages,save,make_record

def evidence(page,snapshot):
    return {'page':page['page_number'],'source_image':page['source_image'],'source_image_sha256':page['source_image_sha256'],'evidence_image':page['source_image'],'evidence_sha256':page['source_image_sha256'],'crop_bbox':[0,0,page['width'],page['height']],'snapshot_sha256':sha(snapshot)}

def compile_observations():
    documents={p['page_number']:(s,d,p) for s,d,p in pages()};records=[];audit=[]
    accepted=read_json(WORK/'accepted_audit_inventory.json');observations=read_json(WORK/'accepted_observations.json')
    for n,item in enumerate(accepted['items']):
        s,d,p=documents[item['page']];byid={b['block_id']:b for b in p['blocks']};pairs=observations['replacements'].get(str(n),[]);found=set();changes=[]
        for bid in item['block_ids']:
            b=byid[bid];after=b['selected_content']
            for j,(before,value) in enumerate(pairs):
                if before in after:after=after.replace(before,value);found.add(j)
            if after!=b['selected_content']:
                records.append(make_record(evidence(p,s),b,d,after,reason='Accepted-content source audit: visually confirmed correction; complete block prefix and suffix preserved'))
                changes.append({'block_id':bid,'before':b['selected_content'],'after':after})
        if found!=set(range(len(pairs))):raise ValueError(f'Observation does not match sampled source blocks: {n}')
        audit.append({'sample_index':n,'unit_id':item['key'],'page':item['page'],'sample_group':item['sample_group'],'reviewed':True,'source_image_sha256':p['source_image_sha256'],'changes':changes,'critical_numeric_value_or_sign_error':n in observations['critical_error_indices'],'human_verified':False})
    hs=read_json(WORK/'hierarchy_inventory.json');ho=read_json(WORK/'hierarchy_observations.json');nodes=[];projection_notes=[]
    for n,h in enumerate(hs):
        s,d,p=documents[h['page']];lines=native_lines(p['recognition_words']);line=max(lines,key=lambda l:len(set(wid for w in l['words'] for wid in w['source_word_ids'])&set(h['source_word_ids'])))
        text=ho['corrected_text'].get(str(n),h['text']);node=deepcopy(h)
        if str(n) in ho['corrected_text']:
            node['text']=text
            if m:=re.match(r'^(\d+(?:\.\d+)+)\s',text):node['number']=m[1]
        ids=list(dict.fromkeys(wid for w in line['words'] for wid in w['source_word_ids']))
        node.update(bbox=line['bbox'],source_word_ids=ids,source_image=p['source_image'],source_image_sha256=p['source_image_sha256'],snapshot=str(s),snapshot_sha256=sha(s),verification='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT',human_verified=False,printed_page=h['page']-ho['toc_pdf_page_offset'] if h['role']!='chapter_listing_candidate' and h['page']>=16 else None)
        node.pop('crop_bbox',None)
        if n==0:node['role']='chapter_listing_candidate'
        nodes.append(node)
        if str(n) in ho['corrected_text']:
            bound=[b for b in p['blocks'] if set(b['source_word_ids'])==set(ids) and b['content_type']=='text']
            if len(bound)==1 and bound[0]['selected_content']!=text:
                records.append(make_record(evidence(p,s),bound[0],d,text,reason='Source heading line inspected in full-width context; complete line preserved'))
            elif not bound:projection_notes.append({'heading_id':h['heading_id'],'status':'STRUCTURE_ONLY; existing split text blocks preserved'})
    for item in read_json(WORK/'missing_heading_inventory.json'):
        s,d,p=documents[item['page']];line=item['line']
        if not line:raise ValueError('Missing native heading source alignment')
        ids=list(dict.fromkeys(wid for w in line['words'] for wid in w['source_word_ids']));number=item['number'];title=(number+' ' if number else '')+item['expected_title']
        node={'heading_id':stable_id(d['source_hash'],item['page'],'source_reviewed_heading',ids),'page':item['page'],'bbox':line['bbox'],'text':title,'number':number,'level':len(number.split('.')) if number else 1,'role':'section' if number else 'glossary','source_word_ids':ids,'verification':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','human_verified':False,'source_image':p['source_image'],'source_image_sha256':p['source_image_sha256'],'snapshot':str(s),'snapshot_sha256':sha(s),'printed_page':item['page']-ho['toc_pdf_page_offset']}
        nodes.append(node)
        bound=[b for b in p['blocks'] if set(b['source_word_ids'])==set(ids) and b['content_type']=='text']
        if len(bound)==1 and bound[0]['selected_content']!=title:records.append(make_record(evidence(p,s),bound[0],d,title,reason='Missing layout heading verified directly from production source image'))
    nodes.sort(key=lambda h:(h['page'],h['bbox'][1],h['bbox'][0]));numbered={h['number']:h for h in nodes if h['number'] and h['role']!='chapter_listing_candidate'}
    for h in nodes:
        parent=h['number'].rsplit('.',1)[0] if h['number'] and '.' in h['number'] else None
        h['parent_id']=numbered[parent]['heading_id'] if parent in numbered else 'document'
        if parent and parent not in numbered:raise ValueError('Reviewed hierarchy still lacks parent')
    structure={'source_hash':next(iter(documents.values()))[1]['source_hash'],'nodes':nodes,'warnings':[],'verification':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT; headings, numeric parents and chapter boundaries only','human_verified':False,'source_toc_evidence':{p:evidence(documents[p][2],documents[p][0]) for p in ho['source_toc_pages']},'supplemented_headings':len(ho['missing_body_headings']),'text_projection_limits':projection_notes,'reading_order':'Native sequence retained; column-order overlay has separate source review','cross_page_continuations':'NOT_VERIFIED globally; preserve page/block boundaries and require context when joining','folio_mapping':{'main_matter_pdf_offset':ho['toc_pdf_page_offset'],'basis':ho['page_mapping_status']},'knowledge_base_authorized':False}
    for t in read_json(WORK/'table_structure_observations.json')['structure_reviews']:
        item=next(i for i in read_json(WORK/'review_inventory.json')['items'] if i['key']==t['key']);s,d,p=documents[item['page']];parent=next(b for b in p['blocks'] if b['block_id']==item['block_id']);grid=next(g['grid'] for g in read_json(WORK/'grid_measurements.json') if g['key']==t['key']);ox,oy=item['crop_bbox'][:2];xs=[x+ox for x in grid['x_lines']];ys=[y+oy for y in grid['y_lines']];cells=[]
        merged={(c['row'],c['column']):c for c in t['merged_cells']}
        for r,row in enumerate(t['rows']):
            for c,text in enumerate(row):
                if text is None:continue
                rs=merged.get((r,c),{}).get('rowspan',1);cs=merged.get((r,c),{}).get('colspan',1)
                cells.append({'row':r,'column':c,'rowspan':rs,'colspan':cs,'bbox':[xs[c],ys[r],xs[c+cs],ys[r+rs]],'text':text,'status':'VERIFIED'})
        proposal={'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','before_structure_sha256':canonical(parent['structured_payload']),'basis':'source_explicit_ruled_grid','bbox':[xs[0],ys[0],xs[-1],ys[-1]],'rows':len(t['rows']),'columns':len(t['rows'][0]),'header_rows':t['header_rows'],'x_lines':xs,'y_lines':ys,'cells':cells}
        record=make_record(evidence(p,s),parent,d,parent['selected_content'],reason=t['notes']);record.update(review_scope='STRUCTURE_ONLY',geometry_review=proposal);records.append(record)
    save(WORK/'additional_source_reviews.json',{'records':records,'human_verified':False})
    save(WORK/'accepted_audit_results.json',{'seed':accepted['seed'],'sampling':accepted['sampling'],'population':accepted['population'],'items':audit,'sample_accuracy_not_estimated':True})
    save(WORK/'reviewed_document_structure.json',structure)
    print('Additional records',len(records),'hierarchy nodes',len(nodes))
if __name__=='__main__':compile_observations()
