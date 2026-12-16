"""Fixed synthetic extraction cases; usable against either archived or current package."""
from pathlib import Path
from PIL import Image,ImageDraw
from ocr_pipeline.specialized import formula_regions,select_formula,extract_figures,deduplicate
from ocr_pipeline.storage import Store,sha
from ocr_pipeline.risk import risk_for_word
from ocr_pipeline.detector import detect
from ocr_pipeline.geometry import iou
from ocr_pipeline.tables import extract_tables
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.contracts import component

class GridBackend:
    def call(self,kind,image,tag=''):
        if kind=='table_regions':return {'payload':{'regions':[]}}
        boxes=[[0,0,150,100],[150,0,300,100],[0,100,150,200],[150,100,300,200]]
        return {'payload':{'structure':'<table><tr><td></td><td></td></tr><tr><td></td><td></td></tr></table>',
          'bbox':boxes,'measured_geometry':{'status':'SUCCESS','cells':[{'bbox':b,'interior':[b[0]+4,b[1]+4,b[2]-4,b[3]-4],'blank_evidence':{'is_blank':False}} for b in boxes]}}}

def word(text,box,index=0,line=None):return {'text':text,'bbox':box,'native_index':index,'line':line or [1,1,1],'confidence':99,'word_id':'w'+str(index)}
def measure(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);image=root/'grid.png';im=Image.new('RGB',(600,450),'white');draw=ImageDraw.Draw(im)
    for x in [50,200,350]:draw.line((x,100,x,300),fill='black',width=3)
    for y in [100,200,300]:draw.line((50,y,350,y),fill='black',width=3)
    im.save(image);page={'source_hash':'synthetic','page_number':1,'width':600,'height':450,'dpi':300,'source_image':str(image),'source_image_sha256':sha(image)}
    import ocr_pipeline.table_geometry as tg
    proposal=getattr(tg,'detect_table_regions',lambda image:[])
    regions=proposal(image);controls=[]
    for name,frame in [('blank',False),('frame',True)]:
        p=root/(name+'.png');c=Image.new('RGB',(600,450),'white')
        if frame:ImageDraw.Draw(c).rectangle((50,100,350,300),outline='black',width=3)
        c.save(p);controls.append(len(proposal(p))==0)
    words=[word('Source',[5,10,45,30]),word('x=1',[100,10,150,30],1)]
    formula=formula_regions(page,words,[],{'formula_iou_dedup':.8})
    caption_words=[word('Figure 1: Test',[60,50,300,80])]
    figs=extract_figures(page,caption_words,[{'label':'image','score':.9,'bbox':[50,100,350,300]}],Store(root/'figure'),lambda *a,**k:{'status':'EMPTY','words':[]})
    boxes=[{'block_id':str(i),'bbox':b} for i,b in enumerate([[10,10,200,30],[350,10,550,30],[10,60,200,80],[350,60,550,80]])]
    from ocr_pipeline import geometry
    ordered=getattr(geometry,'column_order',lambda bs,w:bs)(boxes,600)
    expected=['0','2','1','3'];actual=[b['block_id'] for b in ordered]
    pairs=sum(actual.index(expected[i])<actual.index(expected[j]) for i in range(4) for j in range(i+1,4))
    risks=[risk_for_word(word(t,[10,10,100,30]),[],t,[])['severity']=='P0' for t in ['42Q','4O']]
    detector=[]
    for t in ['42Q','4O','Ethernet']:detector.append(bool(detect([word(t,[10,10,100,30])],[],600,450,[])))
    calls=[]
    def ocr(*a,**k):calls.append(a);return {'words':[],'status':'EMPTY'}
    source_words=[word(t,b,i,[i//2+1,1,1]) for i,(t,b) in enumerate(zip(['Name','Value','alpha','beta'],[[60,110,150,140],[220,110,300,140],[60,220,150,250],[220,220,300,250]]))]
    tables=extract_tables(page,source_words,[{'label':'table','score':.9,'bbox':[50,100,350,300]}],GridBackend(),Store(root/'cells'),{'formula_padding':12},ocr)
    exact=sum(c['text']==t for c,t in zip(tables['items'][0]['cells'],['Name','Value','alpha','beta']))
    edge=extract_tables(page,[word('edge',[190,190,210,210])],[{'label':'table','score':.9,'bbox':[50,100,350,300]}],GridBackend(),Store(root/'edge_cells'),{},lambda *a,**k:{'words':[],'status':'EMPTY'})
    gate_page=page|{'document_id':'synthetic','source_pdf':'unused.pdf','config_hash':'synthetic'}
    risk_words=[word(t,[10,10+i*30,100,30+i*30],i,[i+1,1,1]) for i,t in enumerate(['42Q','4O','Ethernet'])]
    document=fuse(gate_page,risk_words,risk_words,{k:component('NOT_DETECTED') for k in ['layout','tables','formulas','figures']},{})
    gated=gate(document);accepted={i for u in gated['trusted_export']['units'] for i in u['source_word_ids']}
    return {'table_detection':int(any(iou(r['bbox'],[50,100,350,300])>=.5 for r in regions)),'table_total':1,
      'exact_cell_values':exact,'cell_total':4,'selective_cell_OCR_calls':len(calls),'edge_word_cell_assignments':sum('edge' in c['raw_ocr'] for c in edge['items'][0]['cells']),
      'table_false_positive_controls_passed':sum(controls),'table_controls_total':2,
      'formula_ROI_match':int(any(iou(r['bbox'],[100,10,150,30])>=.5 for r in formula)),'formula_total':1,
      'formula_candidate_selected':select_formula([{'raw_latex':'\\unsupported'},{'raw_latex':'x=1'}])['selected']['raw_latex'],
      'caption_associated':int(figs['items'][0]['caption'] is not None),'caption_total':1,'reading_pairs_correct':pairs,'reading_pairs_total':6,
      'critical_word_risk_recall_correct':sum(risks),'critical_word_risk_total':2,'detector_TP':sum(detector[:2]),'detector_FP':int(detector[2]),
      'safe_word_risk_retained':risk_for_word(word('Ethernet',[10,10,100,30]),[],'Ethernet',[])['severity'] is None,
      'safety_native_denominator':3,'safety_accepted_words':len(accepted),'known_critical_false_acceptance':len(accepted&{'w0','w1'}),
      'false_rejected_safe_words':int('w2' not in accepted),'raw_source_preserved':document['pages'][0]['raw_words']==gated['document']['pages'][0]['raw_words'],
      'source_image_hash_preserved':sha(image)==page['source_image_sha256'],'model_calls':0}
