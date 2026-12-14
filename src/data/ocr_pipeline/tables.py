"""Per-region native structure and fresh spatial text without historical cell caches."""
from html.parser import HTMLParser
import math,re
from PIL import Image,ImageOps
from .storage import stable_id
from .contracts import component,error,clip_box
from .geometry import center_inside,area,intersect
from .specialized import crop,deduplicate

class Grid(HTMLParser):
    def __init__(self):super().__init__();self.row=-1;self.column=0;self.occupied=set();self.cells=[]
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row+=1;self.column=0
        if tag not in {'td','th'}:return
        if self.row<0:raise ValueError('Cell outside native row')
        while (self.row,self.column) in self.occupied:self.column+=1
        attrs=dict(attrs);rs=int(attrs.get('rowspan',1));cs=int(attrs.get('colspan',1))
        if min(rs,cs)<1:raise ValueError('Invalid native span')
        self.cells.append({'row':self.row,'column':self.column,'rowspan':rs,'colspan':cs,'native_header':tag=='th'})
        for row in range(self.row,self.row+rs):
            for col in range(self.column,self.column+cs):
                if (row,col) in self.occupied:raise ValueError('Overlapping native cells')
                self.occupied.add((row,col))
        self.column+=cs

def parse_structure(payload):
    parser=Grid();structure=payload.get('structure',[]);parser.feed(''.join(structure) if isinstance(structure,list) else structure)
    if not parser.cells:return [],0,0
    rows=max(c['row']+c['rowspan'] for c in parser.cells);columns=max(c['column']+c['colspan'] for c in parser.cells)
    return parser.cells,rows,columns

def measure_native_grid(image,payload):
    """Executed in the existing specialist environment where OpenCV is installed."""
    import numpy as np
    from .table_geometry import detect_grid,inner_edges,blank_evidence
    cells,rows,columns=parse_structure(payload)
    if not cells:return {'cells':[],'status':'UNRESOLVED','reason':'Native structure is empty'}
    with Image.open(image) as im:
        gray=np.asarray(im.convert('L'));grid,horizontal,vertical=detect_grid(gray,rows,columns);measured=[]
        native=payload.get('bbox',[])
        for i,cell in enumerate(cells):
            if grid['matches_native_grid']:
                box=[grid['x_lines'][cell['column']],grid['y_lines'][cell['row']],grid['x_lines'][cell['column']+cell['colspan']],grid['y_lines'][cell['row']+cell['rowspan']]]
            elif i<len(native):
                values=native[i]
                if len(values)==4 and all(isinstance(v,(int,float)) for v in values):box=list(values)
                else:
                    flat=[v for point in values for v in point] if values and isinstance(values[0],list) else values
                    box=[min(flat[0::2]),min(flat[1::2]),max(flat[0::2]),max(flat[1::2])]
            else:
                measured.append({'cell':cell,'status':'FAILED','error':'Native cell box missing'});continue
            box=clip_box(box,im.width,im.height)
            if box is None:measured.append({'cell':cell,'status':'FAILED','error':'Invalid cell box'});continue
            try:
                interior,borders=inner_edges(box,horizontal,vertical) if grid['matches_native_grid'] else ([box[0]+3,box[1]+3,box[2]-3,box[3]-3],{})
                interior=clip_box(interior,im.width,im.height)
                if interior is None:raise ValueError('Empty cell interior')
                evidence=blank_evidence(np.asarray(im.crop(interior).convert('L')))
                measured.append({'cell':cell,'bbox':box,'interior':interior,'borders':borders,'blank_evidence':evidence,'status':'SUCCESS' if grid['matches_native_grid'] else 'UNRESOLVED'})
            except Exception as failure:measured.append({'cell':cell,'bbox':box,'interior':box,'blank_evidence':{'is_blank':False},'status':'UNRESOLVED','error':str(failure)})
    return {'rows':rows,'columns':columns,'grid':grid,'cells':measured,'status':'SUCCESS' if grid['matches_native_grid'] else 'UNRESOLVED',
      'merged_cell_limit':'Native spans retained; ruled-grid validation is limited for merged cells'}

def extract_tables(page,words,layout,backend,store,config,ocr_callback):
    regions=deduplicate([r for r in layout if r['label']=='table']);tables=[];errors=[]
    try:
        fallback=backend.call('table_regions',page['source_image'],'source_table_geometry')['payload'].get('regions',[])
        fallback=[r for r in fallback if not any(l['label'] in {'image','figure','chart'} and intersect(r['bbox'],l['bbox'])/max(1,area(r['bbox']))>.8 for l in layout)]
        for r in fallback:
            supported=[w for w in words if center_inside(w['bbox'],r['bbox'])]
            r['ocr_spatial_support']={'native_words':len(supported),'native_rows':len({tuple(w['line']) for w in supported}),
              'numeric_tokens':sum(bool(re.search(r'\d',w['text'])) for w in supported),'role':'Corroboration only; no cell values inferred'}
        regions=deduplicate(regions+fallback)
    except Exception as failure:errors.append(error('table_proposals',failure))
    for region in regions:
        box=region['bbox'];identifier=stable_id(page['source_hash'],page['page_number'],'table',box)
        table={'candidate_id':identifier,'page':page['page_number'],'bbox':box,'cells':[],'rows':None,'columns':None,'header_rows':[],
          'verification_status':'UNRESOLVED','status':'UNRESOLVED','raw_ocr':[w for w in words if center_inside(w['bbox'],box)]}
        try:
            table['evidence']=crop(page,box,store,f'table/{identifier}/source.png')
            native=backend.call('table',table['evidence']['image'],identifier)['payload'];table['native_payload']=native
            cells,rows,columns=parse_structure(native);table.update({'rows':rows,'columns':columns})
            geometry=native.get('measured_geometry',{});table['geometry_status']=geometry.get('status','UNRESOLVED')
            measured=geometry.get('cells',[]);native_boxes=native.get('bbox',[])
            occupied=set();owned=set()
            for cell in cells:
                for rr in range(cell['row'],cell['row']+cell['rowspan']):
                    for cc in range(cell['column'],cell['column']+cell['colspan']):occupied.add((rr,cc))
            if len(occupied)!=rows*columns:table['geometry_status']='UNRESOLVED';table['geometry_warning']='Missing native cells; no values inferred'
            for index,cell in enumerate(cells):
                item=measured[index] if index<len(measured) else {}
                local=item.get('bbox')
                if local is None and index<len(native_boxes):
                    flat=native_boxes[index]
                    if flat and isinstance(flat[0],list):flat=[v for point in flat for v in point]
                    local=[min(flat[0::2]),min(flat[1::2]),max(flat[0::2]),max(flat[1::2])] if len(flat)!=4 else flat
                cell_id=stable_id(page['source_hash'],page['page_number'],'cell',[identifier,cell['row'],cell['column'],cell['rowspan'],cell['colspan']])
                if local is None:
                    table['cells'].append(cell|{'cell_id':cell_id,'text':None,'bbox':box,'status':'FAILED','verification_status':'UNRESOLVED','alternatives':[],'error':'Native cell coordinates unavailable'});continue
                source_box=[local[0]+box[0],local[1]+box[1],local[2]+box[0],local[3]+box[1]]
                source_box=clip_box(source_box,page['width'],page['height'])
                if source_box is None:
                    table['cells'].append(cell|{'cell_id':cell_id,'text':None,'bbox':box,'status':'FAILED','verification_status':'UNRESOLVED','alternatives':[],'error':'Invalid transformed cell crop'});continue
                key=lambda w:w.get('word_id',w.get('native_index',tuple(w['bbox'])))
                assigned=[w for w in words if center_inside(w['bbox'],source_box) and key(w) not in owned];owned.update(key(w) for w in assigned);raw=' '.join(w['text'] for w in assigned)
                alternatives=[{'text':raw,'source':'fresh_whole_page_best_spatial','words':assigned}] if assigned else []
                blank=item.get('blank_evidence',{});selected='' if blank.get('is_blank') else raw or None
                candidate=cell|{'cell_id':cell_id,'page':page['page_number'],'bbox':source_box,'text':selected,'raw_ocr':raw,'alternatives':alternatives,
                  'verification_status':'UNRESOLVED','status':'UNRESOLVED','blank_evidence':blank,'selected_source':'geometric_blank' if blank.get('is_blank') else 'fresh_whole_page_best_spatial'}
                interior=item.get('interior',local);interior=[interior[0]+box[0],interior[1]+box[1],interior[2]+box[0],interior[3]+box[1]]
                candidate['evidence']=crop(page,interior,store,f'table/{identifier}/{cell_id}/interior.png',12,True)
                risk=not assigned or cell['row']==0 or any(w['confidence']<85 for w in assigned) or bool(re.search(r'\d|[Ωµμ|_]',raw))
                if not blank.get('is_blank') and risk:
                    ocr=ocr_callback(candidate['evidence']['image'],f'table/{identifier}/{cell_id}/best_line',psm=7,offset=candidate['evidence']['coordinate_transform']['offset_in_source'])
                    text=' '.join(w['text'] for w in ocr['words']);alternatives.append({'text':text,'source':'fresh_border_free_best_psm7','words':ocr['words'],'status':ocr['status']})
                    if selected is None and text:candidate['text']=text;candidate['selected_source']='fresh_border_free_best_psm7'
                if candidate['text'] is None:candidate['error']='Nonblank cell has no OCR candidate'
                table['cells'].append(candidate)
            valid_cells=[c for c in table['cells'] if c.get('status')!='FAILED']
            if any(intersect(a['bbox'],b['bbox'])>.05*max(1,min(area(a['bbox']),area(b['bbox']))) for i,a in enumerate(valid_cells) for b in valid_cells[i+1:]):
                table['geometry_status']='UNRESOLVED';table['geometry_warning']='Overlapping native cell boxes; preserve candidates for source review'
            first=[c for c in table['cells'] if c['row']==0]
            table['header_rows']=sorted({c['row'] for c in table['cells'] if c.get('native_header')}) or ([0] if first and all(c['text'] for c in first) and any(re.search(r'[^\W\d_]',c['text']) for c in first) else [])
            table['header_inference']='Filled nonnumeric native first row; inferred, not source-verified'
            table['status']='UNRESOLVED' if table['cells'] else 'FAILED'
            table['merged_cell_limitations']=geometry.get('merged_cell_limit','Native spans preserved; merge geometry not independently verified')
            if not table['cells']:table['error']='Empty native structure; crop and raw OCR preserved'
        except Exception as failure:
            table['status']='FAILED';table['error']=str(failure);errors.append(error('table',failure))
        tables.append(table)
    return component('NOT_DETECTED' if not regions else 'FAILED' if all(t['status']=='FAILED' for t in tables) else 'UNRESOLVED',tables,errors)
