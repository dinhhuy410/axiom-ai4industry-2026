import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
"""Actual OpenCV grid fixtures with varied topology in the existing specialist environment."""
import argparse
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from ocr_pipeline.tables import measure_native_grid
from ocr_pipeline.storage import Store

def fixture(store,rows,columns):
    size=(columns*140+12,rows*100+12);image=Image.new('RGB',size,'white');draw=ImageDraw.Draw(image)
    xs=[6+140*i for i in range(columns+1)];ys=[6+100*i for i in range(rows+1)]
    for x in xs:draw.line((x,6,x,ys[-1]),fill='black',width=3)
    for y in ys:draw.line((6,y,xs[-1],y),fill='black',width=3)
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',30);draw.text((22,30),'42',font=font,fill='black')
    path=store.path(f'grid-{rows}-{columns}.png');image.save(path)
    structure='<table>'+''.join('<tr>'+'<td></td>'*columns+'</tr>' for _ in range(rows))+'</table>'
    payload={'structure':[structure],'bbox':[[xs[c],ys[r],xs[c+1],ys[r+1]] for r in range(rows) for c in range(columns)]}
    result=measure_native_grid(path,payload)
    if result['rows']!=rows or result['columns']!=columns or len(result['cells'])!=rows*columns or result['status']!='SUCCESS':raise AssertionError('Native/image topology agreement failed')
    if result['cells'][0]['blank_evidence']['is_blank']:raise AssertionError('Visible source numerals became a blank cell')
    if not result['cells'][-1]['blank_evidence']['is_blank']:raise AssertionError('Empty source cell was not preserved')
    store.json(f'grid-{rows}-{columns}.json',result);return {'rows':rows,'columns':columns,'status':'PASS','blank_and_nonblank_checked':True}

def main(root):
    store=Store(root);store.root.mkdir(parents=True,exist_ok=True);records=[]
    for rows,columns in [(2,3),(3,2)]:records.append(fixture(store,rows,columns))
    store.json('report.json',{'status':'PASS','records':records,'real_source_document_used':False,'new_packages_installed':False})
    print('OpenCV geometry fixtures',len(records),'PASS')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-root',required=True);main(p.parse_args().output_root)
