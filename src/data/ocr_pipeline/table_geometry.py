"""Measure ruled-grid boundaries and preserve native structural cell identities."""
import cv2
import numpy as np
from .geometry import union,intersect as intersection,area,center_inside
def inside(word,box):return center_inside(word["bbox"],box)

def detect_table_regions(image):
    """Independent ruled-table proposals; rectangles/text alone are insufficient."""
    from PIL import Image
    with Image.open(image) as source:gray=np.asarray(source.convert('L'))
    h,w=gray.shape;ink=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(20,w//30)),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((max(20,h//30),1),np.uint8))
    joined=cv2.dilate(cv2.bitwise_or(horizontal,vertical),np.ones((3,3),np.uint8))
    contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);regions=[]
    for contour in contours:
        x,y,cw,ch=cv2.boundingRect(contour)
        if cw<60 or ch<50:continue
        xs=centers((vertical[y:y+ch,x:x+cw]>0).sum(axis=0)>ch*.45)
        ys=centers((horizontal[y:y+ch,x:x+cw]>0).sum(axis=1)>cw*.45)
        if len(xs)<3 or len(ys)<3:continue
        crossings=sum(bool((ink[max(0,y+yy-2):min(h,y+yy+3),max(0,x+xx-2):min(w,x+xx+3)]>0).any()) for xx in xs for yy in ys)
        if crossings<.75*len(xs)*len(ys):continue
        regions.append({'label':'table','score':0.,'bbox':[max(0,x-2),max(0,y-2),min(w,x+cw+2),min(h,y+ch+2)],
          'roi_strategy':'independent_ruled_geometry','x_lines':len(xs),'y_lines':len(ys),'verification_status':'UNRESOLVED'})
    return sorted(regions,key=lambda r:(r['bbox'][1],r['bbox'][0]))

def centers(values):
    groups=[]
    for v in np.flatnonzero(values):
        if not groups or v>groups[-1][-1]+1: groups.append([int(v)])
        else: groups[-1].append(int(v))
    return [round(sum(g)/len(g)) for g in groups]

def detect_grid(gray,rows,columns):
    ink=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    height,width=gray.shape
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(30,width//3)),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((max(12,height//3),1),np.uint8))
    xs=centers((vertical>0).sum(axis=0)>height*.4)
    ys=centers((horizontal>0).sum(axis=1)>width*.4)
    matches=len(xs)==columns+1 and len(ys)==rows+1
    return {'x_lines':xs,'y_lines':ys,'matches_native_grid':matches},horizontal,vertical

def inner_edges(box,horizontal,vertical):
    """Use measured border thickness rather than a uniform inset through thick ink."""
    h,w=horizontal.shape
    x0,y0,x1,y1=[int(round(x)) for x in box]
    cx0,cx1=max(0,x0+12),min(w,x1-12)
    cy0,cy1=max(0,y0+10),min(h,y1-10)
    def h_range(y):
        lo,hi=max(0,y-9),min(h,y+10)
        indices=np.flatnonzero((horizontal[lo:hi,cx0:cx1]>0).mean(axis=1)>.25)+lo
        return indices.tolist()
    def v_range(x):
        lo,hi=max(0,x-9),min(w,x+10)
        indices=np.flatnonzero((vertical[cy0:cy1,lo:hi]>0).mean(axis=0)>.25)+lo
        return indices.tolist()
    left,right,top,bottom=v_range(x0),v_range(x1),h_range(y0),h_range(y1)
    result=[max(left)+2 if left else x0+6,max(top)+2 if top else y0+6,
        min(right)-1 if right else x1-6,min(bottom)-1 if bottom else y1-6]
    assert result[0]<result[2] and result[1]<result[3]
    return result,{'left':left,'right':right,'top':top,'bottom':bottom}

def blank_evidence(gray):
    binary=(gray<160).astype(np.uint8)
    count,labels,stats,centroids=cv2.connectedComponentsWithStats(binary,8)
    sizes=stats[1:,cv2.CC_STAT_AREA] if count>1 else np.array([])
    largest=int(max(sizes)) if len(sizes) else 0
    ink=int(binary.sum())
    return {'is_blank':largest<35 and ink<100,'largest_component_pixels':largest,'ink_pixels':ink,
        'criterion':'Border-free interior; largest dark component <35 and total dark pixels <100'}

def assign_words(words,boxes):
    assigned=[[] for _ in boxes]
    unassigned=[]
    for word in words:
        candidates=[(intersection(word['bbox'],box)/max(area(word['bbox']),1),i) for i,box in enumerate(boxes) if inside(word,box)]
        if candidates:
            _,index=max(candidates)
            assigned[index].append(word)
        else: unassigned.append(word)
    return assigned,unassigned
