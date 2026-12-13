"""Reproducible source image samples and hierarchy inspection material."""
import json,random,re
from pathlib import Path
from collections import defaultdict
from PIL import Image,ImageDraw,ImageFont
from ocr_pipeline.storage import read_json,sha
from source_recovery_workbench import WORK,ROOT,pages,save

def write_sheets(items,name,batch=8):
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',21)
    for start in range(0,len(items),batch):
        panels=[]
        for n,item in enumerate(items[start:start+batch],start):
            with Image.open(item['source_image']) as im:crop=im.crop(item['crop_bbox']).convert('RGB')
            if crop.width>1550:crop=crop.resize((1550,round(crop.height*1550/crop.width)))
            panel=Image.new('RGB',(1600,crop.height+65),'#ececec');ImageDraw.Draw(panel).text((12,5),f"{n:03d} | {item.get('key',item.get('heading_id',''))} | p{item['page']}",font=font,fill='black');panel.paste(crop,(12,50));panels.append(panel)
        canvas=Image.new('RGB',(1600,sum(im.height for im in panels)),'white');y=0
        for panel in panels:canvas.paste(panel,(0,y));y+=panel.height
        canvas.save(WORK/'contact_sheets'/f'{name}_{start:03d}.png')

def prepare():
    audit=read_json(ROOT/'data/structured_corpus/source_audit/page_audit.json');by_page={a['page']:a for a in audit};previous=ROOT/'data/structured_corpus/corpus_a42f677e7c384147b4780038566b411b'
    all_items=[];headings=[];scope=[]
    for snapshot,doc,p in pages():
        page=p['page_number'];blocks={b['block_id']:b for b in p['blocks']};units=[json.loads(line) for line in (previous/f'pages/page-{page:04d}/units.jsonl').read_text(encoding='utf-8').splitlines()]
        for unit in units:
            if not unit['corpus_eligible']:continue
            box=unit.get('bbox') or next(blocks[i]['bbox'] for i in unit['block_ids']);text=unit.get('selected_content') or ''
            if not text or box[1]<p['height']*.12 or box[3]>p['height']*.92:continue
            item={'key':unit['unit_id'],'page':page,'type':unit['content_type'],'block_ids':unit['block_ids'],'text':text,'chapter':by_page[page]['chapter_candidate'],'source_image':p['source_image'],'source_image_sha256':p['source_image_sha256'],'snapshot':str(snapshot),'snapshot_sha256':sha(snapshot),'bbox':box,'crop_bbox':[max(0,int(box[0])-12),max(0,int(box[1])-12),min(p['width'],int(box[2])+12),min(p['height'],int(box[3])+12)]}
            numeric=bool(re.search(r'\d\s*(?:[kMGmμµ]?bit|[kMGmμµ]?V|mA|Ω|m\b|byte)',text,re.I));protocol=bool(re.search(r'(?:RS-|IEC|ISO|PROFIBUS|CAN|Ethernet)',text));distortion=bool(re.search(r'[A-Za-z]\d[A-Za-z]|[QO]\b|[−±<>^]',text));near=any(b['content_type'] in {'table','figure','formula'} and abs((b['bbox'][1]+b['bbox'][3])/2-(box[1]+box[3])/2)<200 for b in blocks.values())
            item['risk_score']=numeric*8+protocol*3+distortion*3+near*2;all_items.append(item)
        for h in by_page[page]['headings']:
            b=h['bbox'];headings.append(h|{'source_image':p['source_image'],'source_image_sha256':p['source_image_sha256'],'crop_bbox':[max(0,int(b[0])-10),max(0,int(b[1])-10),min(p['width'],int(b[2])+10),min(p['height'],int(b[3])+10)]})
    groups=defaultdict(list)
    for i in all_items:groups[(i['chapter'],i['type'])].append(i)
    rng=random.Random(20261213);det=[]
    for key,items in sorted(groups.items()):det+=rng.sample(sorted(items,key=lambda i:(i['page'],i['key'])),min(4,len(items)))
    selected={i['key'] for i in det};risk=sorted((i for i in all_items if i['key'] not in selected),key=lambda i:(-i['risk_score'],sha_text(i['key'])))[:30]
    # Source chapter heading is a risk stratum, independent of benchmark labels.
    chapter_units=[i for i in all_items if re.match(r'^Chương\s*\d+',i['text'],re.I)]
    for i in chapter_units:
        if i['key'] not in {x['key'] for x in risk+det}:risk.append(i)
    sample=[i|{'sample_group':'deterministic'} for i in det]+[i|{'sample_group':'risk_based'} for i in risk]
    save(WORK/'accepted_audit_inventory.json',{'seed':20261213,'sampling':'four units per observed chapter/type stratum; risk ranking numeric/protocol/symbol/near structured region; all accepted chapter-title units added','population':len(all_items),'items':sample})
    save(WORK/'hierarchy_inventory.json',headings);write_sheets(sample,'accepted',6);write_sheets(headings,'hierarchy',12)
    print('Accepted sample',len(sample),'hierarchy',len(headings))

def sha_text(value):
    import hashlib
    return hashlib.sha256(value.encode('utf-8')).hexdigest()
if __name__=='__main__':prepare()
