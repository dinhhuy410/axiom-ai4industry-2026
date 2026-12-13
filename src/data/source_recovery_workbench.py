"""Local evidence preparation and explicit source review transactions."""
import argparse,json,sys,hashlib,random,re
from pathlib import Path
from collections import Counter,defaultdict
from PIL import Image,ImageDraw,ImageFont
from ocr_pipeline.storage import read_json,sha

ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'data/source_recovery/recovery_run'
PROD=ROOT/'data/production_extraction/document_run'

def save(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def pages():
    run=read_json(sorted((PROD/'run').glob('processing_manifest-*.json'))[-1])
    for item in run['results']:
        folder=Path(item['artifact_directory']);snapshot=folder/'automatic_before_gate.json'
        doc=read_json(snapshot)
        yield snapshot,doc,doc['pages'][0]

def prepare():
    inventory=read_json(WORK/'source_inventory.json');items=inventory['items']
    audit=read_json(ROOT/'data/structured_corpus/source_audit/page_audit.json')
    requested={(a['page'],q['block_id']) for a in audit for q in a['review_items'] if q['classification'] in {'technical_source_review_required','signal_only_not_proof_of_OCR_error'}}
    known={(i['page'],i['block_id']) for i in items}
    for snapshot,doc,p in pages():
        for b in p['blocks']:
            if (p['page_number'],b['block_id']) not in requested or (p['page_number'],b['block_id']) in known:continue
            box=b['bbox'];crop=[max(0,int(box[0])-12),max(0,int(box[1])-12),min(p['width'],int(box[2])+12),min(p['height'],int(box[3])+12)]
            key=f"p{p['page_number']:04d}_{b['block_id']}";evidence=WORK/'evidence'/(key+'.png')
            with Image.open(p['source_image']) as im:im.crop(crop).save(evidence)
            items.append(dict(key=key,page=p['page_number'],block_id=b['block_id'],type=b['content_type'],bbox=box,crop_bbox=crop,evidence_image=str(evidence),evidence_sha256=sha(evidence),source_image=p['source_image'],source_image_sha256=p['source_image_sha256'],snapshot=str(snapshot),snapshot_sha256=sha(snapshot),selected_content=b['selected_content'],parent_id=b.get('parent_id')))
    save(WORK/'review_inventory.json',inventory)

def sheets(kind,size=8):
    inventory=read_json(WORK/'review_inventory.json');items=[i for i in inventory['items'] if i['type']==kind]
    folder=WORK/'contact_sheets';folder.mkdir(exist_ok=True)
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',21)
    for start in range(0,len(items),size):
        selected=items[start:start+size];panels=[]
        for offset,item in enumerate(selected):
            with Image.open(item['evidence_image']) as source:
                source=source.convert('RGB');factor=min(1.0,1550/source.width);source=source.resize((int(source.width*factor),int(source.height*factor)))
            panel=Image.new('RGB',(1600,source.height+72),'#ececec');draw=ImageDraw.Draw(panel)
            draw.text((10,5),f"{start+offset:03d} | {item['key']}",fill='black',font=font)
            panel.paste(source,(12,50));panels.append(panel)
        canvas=Image.new('RGB',(1600,sum(p.height for p in panels)),'white');y=0
        for panel in panels:canvas.paste(panel,(0,y));y+=panel.height
        path=folder/f'{kind}_{start:03d}.png';canvas.save(path)
    save(folder/(kind+'_index.json'),items)
    print(kind,len(items))

def make_record(item,block,doc,after,status='VERIFIED',reason='Source image inspected; explicit complete source unit transcription'):
    return dict(document_id=doc['document_id'],source_hash=doc['source_hash'],config_hash=read_json(WORK/'source_inventory.json')['config_hash'],automatic_snapshot_hash=item['snapshot_sha256'],page=item['page'],content_id=block['block_id'],bbox=block['bbox'],source_word_ids=block['source_word_ids'],before=block['selected_content'],after=after,status=status,human_verified=False,verification_status='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT' if status=='VERIFIED' else status,reason=reason,evidence=dict(image=item['evidence_image'],image_sha256=item['evidence_sha256'],source_image_sha256=item['source_image_sha256'],crop_bbox=item['crop_bbox']))

def records(destination=None):
    inventory=read_json(WORK/'review_inventory.json');bykey={i['key']:i for i in inventory['items']};records=[];ledger=[]
    seen=set()
    for file in sorted(WORK.glob('*observations*.json')):
        observations=read_json(file)
        for unresolved in observations.get('reviewed_unresolved',[]):
            ledger.append({'key':unresolved['key'],'decision':'REVIEWED_UNRESOLVED','notes':unresolved['reason'],'reviewed':True})
        for t in observations.get('tables',[]):
            if t['key'] in seen:continue
            seen.add(t['key']);item=bykey[t['key']];doc=read_json(item['snapshot']);p=doc['pages'][0];blocks={b['block_id']:b for b in p['blocks']};parent=blocks[item['block_id']]
            ledger.append(dict(key=item['key'],decision=t['decision'],notes=t.get('notes'),reviewed=True))
            if 'rows' not in t:continue
            children=[b for b in p['blocks'] if b.get('parent_id')==parent['block_id'] and b['content_type']=='table_cell']
            rows=t['rows'];expected={(r,c) for r,row in enumerate(rows) for c in range(len(row))}
            positions={(b['structured_payload']['row'],b['structured_payload']['column']) for b in children}
            if positions!=expected or any(b['structured_payload'].get('rowspan',1)!=1 or b['structured_payload'].get('colspan',1)!=1 for b in children):
                ledger[-1]['application']='UNRESOLVED_NATIVE_STRUCTURE_MISMATCH';continue
            # Whole source image covers fallback cell boxes extending beyond a detector crop.
            evidence_item=dict(item)
            with Image.open(item['source_image']) as image:width,height=image.size
            evidence_item.update(evidence_image=item['source_image'],evidence_sha256=item['source_image_sha256'],crop_bbox=[0,0,width,height])
            for b in children:
                after=rows[b['structured_payload']['row']][b['structured_payload']['column']]
                records.append(make_record(evidence_item,b,doc,b['selected_content'] if after is None else after,'UNRESOLVED' if after is None else 'VERIFIED',t.get('notes','Source table cell verified with its row, headers and conditions')))
            geometry_file=WORK/'reviewed_geometry.json'
            geometries=read_json(geometry_file) if geometry_file.exists() else {}
            if parent['structured_payload'].get('geometry_status')=='SUCCESS' or item['key'] in geometries:
                record=make_record(evidence_item,parent,doc,parent['selected_content']);record['review_scope']='STRUCTURE_ONLY'
                if item['key'] in geometries:record['geometry_review']=geometries[item['key']]
                records.append(record)
            ledger[-1]['application']='SOURCE_RECORDS_PREPARED'
    for file in sorted(WORK.glob('*decisions*.json')):
        for decision in read_json(file)['decisions']:
            item=bykey[decision['key']];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id'])
            if decision.get('status')=='NOT_VERIFIED':ledger.append(decision);continue
            records.append(make_record(item,b,doc,decision.get('after',b['selected_content']),decision.get('status','VERIFIED'),decision.get('reason','Complete source crop visually inspected')))
    for file in sorted(WORK.glob('indexed_reviews*.json')):
        batch=read_json(file);index=read_json(WORK/'contact_sheets'/(batch['kind']+'_index.json'))
        for n in batch.get('unchanged',[]):
            item=index[n];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id'])
            records.append(make_record(item,b,doc,b['selected_content']))
        for n,after in batch.get('corrections',{}).items():
            item=index[int(n)];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id'])
            records.append(make_record(item,b,doc,after))
        for n in batch.get('unresolved',[]):
            item=index[n];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id'])
            if b['content_type']=='figure':ledger.append({'key':item['key'],'decision':'UNRESOLVED_GRAPH','reviewed':True});continue
            records.append(make_record(item,b,doc,b['selected_content'],'UNRESOLVED','Source inspected; incomplete or ambiguous evidence/representation remains withheld'))
    graph_file=WORK/'figure_graph_observations.json'
    if graph_file.exists():
        index=read_json(WORK/'contact_sheets/figure_index.json')
        for decision in read_json(graph_file)['graphs']:
            item=index[decision['index']];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id']);offset=item['crop_bbox'][:2]
            record=make_record(item,b,doc,decision['after'],reason=decision['notes']);nodes=[]
            for ident,label,box in decision['nodes']:
                nodes.append({'id':ident,'label':label,'bbox':[box[0]+offset[0],box[1]+offset[1],box[2]+offset[0],box[3]+offset[1]]})
            edges=decision['edges'];proofs=[]
            for s,r,t in edges:
                proof={'edge':[s,r,t],'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','basis':'source_explicit','evidence':record['evidence']}
                if r!='connected_to_undirected':proof['direction']=[s,t]
                proofs.append(proof)
            record['graph']={'coordinate_space':'source_300dpi_pixels_xyxy','nodes':nodes,'edges':edges,'relation_evidence':proofs};records.append(record)
    for label_file in [WORK/'figure_label_observations.json',WORK/'figure_labels_additional.json']:
      if label_file.exists():
        index=read_json(WORK/'contact_sheets/figure_index.json')
        for n,text in read_json(label_file)['labels'].items():
            item=index[int(n)];doc=read_json(item['snapshot']);b=next(b for b in doc['pages'][0]['blocks'] if b['block_id']==item['block_id'])
            record=make_record(item,b,doc,b['selected_content'],'UNRESOLVED','Visible text labels source-reviewed; figure relations remain unresolved')
            record['graph']={'coordinate_space':'source_300dpi_pixels_xyxy','nodes':[{'id':'labels','label':text,'bbox':b['bbox']}],'edges':[]}
            record['label_reviews']=[{'node_id':'labels','text':text,'status':'VERIFIED','complete_visible_text':True}];records.append(record)
    extra=WORK/'additional_source_reviews.json'
    if extra.exists():records.extend(read_json(extra)['records'])
    unique={}
    for record in records:
        key=(record['page'],record['content_id'])
        if key in unique:
            previous=unique[key]
            if previous['after']!=record['after'] or previous['status']!=record['status']:raise ValueError(f'Conflicting source observations: {key}')
            continue
        unique[key]=record
    records=list(unique.values())
    destination=Path(destination) if destination else WORK/'source_reviews.json'
    save(destination,{'records':records,'human_verified':False})
    save(destination.with_name(destination.stem+'_ledger.json'),ledger)
    print(Counter(r['status'] for r in records),len(records))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','sheets','records']);parser.add_argument('--kind',default='text');parser.add_argument('--size',type=int,default=8);parser.add_argument('--record-output',type=Path);a=parser.parse_args()
    if a.command=='prepare':prepare()
    elif a.command=='sheets':sheets(a.kind,a.size)
    else:records(a.record_output)
if __name__=='__main__':main()
