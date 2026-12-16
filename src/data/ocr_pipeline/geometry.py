from .storage import stable_id
"""Pure geometry and stable source identities; no filesystem side effects."""
import hashlib

def area(b):return max(0,b[2]-b[0])*max(0,b[3]-b[1])
def intersect(a,b):return area([max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])])
def iou(a,b):
    v=intersect(a,b);return v/(area(a)+area(b)-v) if area(a)+area(b)>v else 0
def center_inside(b,scope):return scope[0]<=(b[0]+b[2])/2<=scope[2] and scope[1]<=(b[1]+b[3])/2<=scope[3]
def union(boxes):return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
def normalized_box(b,width,height):return [b[0]*1000/width,b[1]*1000/height,b[2]*1000/width,b[3]*1000/height]

def column_order(blocks,width):
    """Conservative two-column ordering with full-width separators; never edits native text."""
    children=[b for b in blocks if b.get('parent_id')]
    roots=[b for b in blocks if not b.get('parent_id')]
    middle=width/2
    left=[b for b in roots if b['bbox'][2]<middle-width*.025]
    right=[b for b in roots if b['bbox'][0]>middle+width*.025]
    if len(left)<2 or len(right)<2:return blocks
    spanning=[b for b in roots if b not in left and b not in right]
    result=[];pending=left+right
    for separator in sorted(spanning,key=lambda b:(b['bbox'][1],b['bbox'][0])):
        band=[b for b in pending if b['bbox'][1]<separator['bbox'][1]]
        result+=sorted(band,key=lambda b:(0 if b in left else 1,b['bbox'][1],b['bbox'][0]))
        pending=[b for b in pending if b not in band];result.append(separator)
    ordered=result+sorted(pending,key=lambda b:(0 if b in left else 1,b['bbox'][1],b['bbox'][0]))
    combined=[]
    for b in ordered:
        combined.append(b);combined.extend(c for c in children if c['parent_id']==b['block_id'])
    return combined+[b for b in children if b not in combined]
