"""Additional source context without invoking OCR or altering production files."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from source_recovery_workbench import WORK,pages,save
from ocr_pipeline.storage import read_json,sha

def main():
    out=WORK/'context';out.mkdir(exist_ok=False);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',22)
    selected={7,8,9,10,11,16,25,47,75,106,117,122,146,148,149,151,165,175,179,185,216,246,252,253,255,261,264,269,270,271}
    for snapshot,doc,p in pages():
        if p['page_number'] in selected:
            with Image.open(p['source_image']) as im:
                im.thumbnail((1700,2500));im.save(out/f"page-{p['page_number']:04d}.png")
    hs=read_json(WORK/'hierarchy_inventory.json');chosen=[h|{'index':n} for n,h in enumerate(hs) if n in {13,23,63,64,68,73,75,79,82,83,104,110,127,133,134,141}]
    for start in range(0,len(chosen),4):
        panels=[]
        for h in chosen[start:start+4]:
            with Image.open(h['source_image']) as im:crop=im.crop([0,max(0,h['bbox'][1]-20),im.width,min(im.height,h['bbox'][3]+20)]).convert('RGB')
            if crop.width>1600:crop=crop.resize((1600,round(crop.height*1600/crop.width)))
            panel=Image.new('RGB',(1650,crop.height+45),'#ececec');ImageDraw.Draw(panel).text((0,0),f"{h['index']} | p{h['page']}",font=font,fill='black');panel.paste(crop,(0,40));panels.append(panel)
        canvas=Image.new('RGB',(1650,sum(p.height for p in panels)),'white');y=0
        for p in panels:canvas.paste(p,(0,y));y+=p.height
        canvas.save(out/f'heading-context-{start:03d}.png')
    save(out/'manifest.json',{'purpose':'Visual source context; scaled previews only, authoritative evidence remains original source images','files':{str(p.resolve()):sha(p) for p in out.glob('*.png')}})
if __name__=='__main__':main()
