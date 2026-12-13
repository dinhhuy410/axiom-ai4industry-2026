"""Prepare source-only evidence for headings omitted by automatic layout."""
import re
from PIL import Image,ImageDraw,ImageFont
from ocr_pipeline.risk import native_lines
from ocr_pipeline.geometry import union
from source_recovery_workbench import WORK,pages,save
from ocr_pipeline.storage import read_json

def main():
    requested=read_json(WORK/'hierarchy_observations.json')['missing_body_headings'];items=[];font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',22)
    for snapshot,doc,p in pages():
        for page,number,title in requested:
            if page!=p['page_number']:continue
            lines=native_lines(p['recognition_words']);candidates=[l for l in lines if (number and re.match(r'^'+re.escape(number)+r'(?:\s|$)',l['text'])) or (not number and 'Danh' in l['text'] and 'thu' in l['text'])]
            candidates.sort(key=lambda l: (' '.join(title.split()[:2]).casefold() not in l['text'].casefold(),l['bbox'][1]<p['height']*.1))
            line=candidates[0] if candidates else None
            bbox=line['bbox'] if line else [0,0,p['width'],p['height']*.55]
            item={'page':page,'number':number,'expected_title':title,'source_image':p['source_image'],'source_image_sha256':p['source_image_sha256'],'snapshot':str(snapshot),'bbox':bbox,'line':line};items.append(item)
    for start in range(0,len(items),4):
        panels=[]
        for n,item in enumerate(items[start:start+4],start):
            with Image.open(item['source_image']) as im:crop=im.crop([0,max(0,int(item['bbox'][1])-20),im.width,min(im.height,int(item['bbox'][3])+20)]).convert('RGB')
            if crop.width>1600:crop=crop.resize((1600,round(crop.height*1600/crop.width)))
            panel=Image.new('RGB',(1650,crop.height+50),'#ececec');ImageDraw.Draw(panel).text((0,0),f"{n} | p{item['page']} | {item['number']}",font=font,fill='black');panel.paste(crop,(0,45));panels.append(panel)
        canvas=Image.new('RGB',(1650,sum(p.height for p in panels)),'white');y=0
        for panel in panels:canvas.paste(panel,(0,y));y+=panel.height
        canvas.save(WORK/'context'/f'missing-headings-{start:03d}.png')
    save(WORK/'missing_heading_inventory.json',items)
if __name__=='__main__':main()
