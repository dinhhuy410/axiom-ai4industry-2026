"""Frozen-protocol scoring primitives; reference loading is evaluator-only."""
from collections import Counter,defaultdict
from copy import deepcopy
import itertools,re,unicodedata
from .geometry import center_inside,union,iou,intersect,area
from .latex_syntax import parse

def norm(value):return ' '.join(unicodedata.normalize('NFC',value or '').split())

def edit(a,b):
    previous=list(range(len(b)+1))
    for index,x in enumerate(a,1):
        row=[index]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
        previous=row
    return previous[-1]

def px(box,page):return [box[0]*page['width']/1000,box[1]*page['height']/1000,box[2]*page['width']/1000,box[3]*page['height']/1000]

def summarize_text(records):
    chars=sum(r['reference_characters'] for r in records);tokens=sum(r['reference_tokens'] for r in records)
    technical=[r for r in records if r['type']=='technical']
    return {'CER':sum(r['character_edits'] for r in records)/chars if chars else None,
        'WER':sum(r['token_edits'] for r in records)/tokens if tokens else None,'reference_characters':chars,
        'reference_tokens':tokens,'regions':len(records),'TechnicalAccuracy':sum(r['exact'] for r in technical)/len(technical) if technical else None,
        'technical_correct':sum(r['exact'] for r in technical),'technical_denominator':len(technical),
        'records':records,'scope':'All eligible annotated regions, including missing/withheld required output; NFC and whitespace only'}

def text_score(predictions,refs):
    records=[]
    for number,p in refs.items():
        words=predictions.get(number,[])
        for a in p['annotations']:
            if a['verification_status']!='verified' or not a['cer_wer_eligible']:continue
            box=px(a['bbox'],p);assigned=[w for w in words if center_inside(w['bbox'],box)]
            text=norm(' '.join(w['text'] for w in assigned));reference=norm(a['reference']['text'])
            records.append({'page':number,'annotation_id':a['annotation_id'],'type':a['content_type'],'bbox':box,
                'reference':reference,'prediction':text,'character_edits':edit(reference,text),'reference_characters':len(reference),
                'token_edits':edit(reference.split(),text.split()),'reference_tokens':len(reference.split()),'exact':reference==text})
    return summarize_text(records)

def adjacency(cells):
    result=set();key=lambda c:(c['row'],c['column'],c['rowspan'],c['colspan'])
    for a,b in itertools.combinations(cells,2):
        ar,br=(a['row'],a['row']+a['rowspan']),(b['row'],b['row']+b['rowspan'])
        ac,bc=(a['column'],a['column']+a['colspan']),(b['column'],b['column']+b['colspan'])
        if (ac[1]==bc[0] or bc[1]==ac[0]) and min(ar[1],br[1])>max(ar[0],br[0]):result.add(('horizontal',*sorted([key(a),key(b)])))
        if (ar[1]==br[0] or br[1]==ar[0]) and min(ac[1],bc[1])>max(ac[0],bc[0]):result.add(('vertical',*sorted([key(a),key(b)])))
    return result

def table_score(table,annotation,page,gate=None):
    ref=annotation['reference'];actual=deepcopy(table['cells']) if table else []
    if gate:
        for c in actual:
            if gate.get(c.get('unified_block_id'))!='ACCEPTED':c['text']=None
    key=lambda c:(c['row'],c['column'],c['rowspan'],c['colspan'])
    byid={key(c):c for c in actual};records=[]
    parent=bool(table) and iou(table['bbox'],px(annotation['bbox'],page))>=.5
    for c in ref['cells']:
        pred=byid.get(key(c));text=pred.get('text') if pred else None
        records.append({'row':c['row'],'column':c['column'],'reference':c['text'],'prediction':text,
            'exact':parent and pred is not None and text is not None and norm(text)==norm(c['text']),
            'bbox':pred.get('bbox') if pred else px(annotation['bbox'],page),
            'symbol_scope':bool(re.search(r'[Ωµμ≤≥_]|-\d',c['text']))})
    ea,pa=adjacency(ref['cells']),adjacency(actual)
    f1=2*len(ea&pa)/(len(ea)+len(pa)) if parent and ea|pa else 0
    shape=int(parent and ref['rows']==table['rows'] and ref['columns']==table['columns'] and
        set(map(key,ref['cells']))==set(map(key,actual)) and ref['header_rows']==table['header_rows']) if table else 0
    accuracy=sum(r['exact'] for r in records)/len(records)
    return {'CellValueAccuracy':accuracy,'TableIntegrity':(accuracy+f1+shape)/3,'correct_cells':sum(r['exact'] for r in records),
        'cell_denominator':len(records),'AdjacencyF1':f1,'ShapeExact':shape,'records':records,
        'withheld_cells_remain_in_denominator':True}

def formula_score(blocks,refs,gate=None):
    records=[]
    for number,p in refs.items():
        for a in p['annotations']:
            if a['content_type']!='formula' or a['verification_status']!='verified':continue
            box=px(a['bbox'],p);candidates=[b for b in blocks if b['page_number']==number and b['content_type']=='formula']
            match=max(candidates,key=lambda b:iou(b['bbox'],box)) if candidates else None
            raw=match['selected_content'] if match and iou(match['bbox'],box)>=.5 and (not gate or gate.get(match['block_id'])=='ACCEPTED') else None
            tree=None
            if raw:
                try:tree=parse(raw)
                except ValueError:pass
            records.append({'page':number,'annotation_id':a['annotation_id'],'bbox':box,'prediction':raw,'tree':tree,
                'reference_tree':a['reference']['structure'],'exact':tree==a['reference']['structure']})
    return {'FormulaIntegrity':sum(r['exact'] for r in records)/len(records),'correct':sum(r['exact'] for r in records),'denominator':len(records),'records':records,'uncertain_formula_excluded':1}

def greedy(predictions,reference):
    candidates=sorted([(-iou(p['bbox'],r['bbox']),str(r['id']),str(p['id'])) for p in predictions for r in reference if iou(p['bbox'],r['bbox'])>=.5])
    usedp=set();usedr=set();mapping={}
    for _,rid,pid in candidates:
        if rid not in usedr and pid not in usedp:mapping[rid]=pid;usedr.add(rid);usedp.add(pid)
    return mapping

def figure_score(blocks,refs,gate=None):
    records=[]
    for number,page in refs.items():
        for a in page['annotations']:
            if a['content_type']!='figure' or a['verification_status']!='verified':continue
            ref=a['reference'];box=px(a['bbox'],page)
            candidates=[b for b in blocks if b['content_type']=='figure' and b['page_number']==number]
            def scope(b):return b['structured_payload'].get('graph',{}).get('reviewed_parent_bbox',b['bbox'])
            block=max(candidates,key=lambda b:iou(scope(b),box)) if candidates else None
            parent=bool(block and iou(scope(block),box)>=.5)
            graph=block['structured_payload'].get('graph',{}) if block else {}
            if gate and block and gate.get(block['block_id'])!='ACCEPTED':graph={}
            nodes=graph.get('nodes',[]);nodes=[n|{'id':n.get('id',n.get('node_id'))} for n in nodes]
            expected=[n|{'id':n['node_id'],'bbox':px(n['bbox'],page)} for n in ref['nodes']]
            mapping=greedy(nodes,expected) if parent else {};pred={n['id']:n for n in nodes}
            good=sum(norm(pred[mapping[n['id']]]['label'])==norm(n['label']) for n in expected if n['id'] in mapping)
            nodef=2*good/(len(nodes)+len(expected)) if nodes or expected else 0
            reverse={pid:rid for rid,pid in mapping.items()}
            edges={(reverse[s],r,reverse[t]) for s,r,t in graph.get('edges',[]) if s in reverse and t in reverse}
            target={tuple(e) for e in ref['edges']};edgef=2*len(edges&target)/(len(graph.get('edges',[]))+len(target)) if target or graph.get('edges') else 0
            records.append({'page':number,'annotation_id':a['annotation_id'],'bbox':box,'parent_detected':parent,
                'NodeLabelF1':nodef,'EdgeF1':edgef,'FigureIntegrity':.5*nodef+.5*edgef,'node_correct':good,
                'node_denominator':len(expected),'edge_correct':len(edges&target),'edge_denominator':len(target)})
    return {'FigureIntegrity':sum(r['FigureIntegrity'] for r in records)/len(records),'FigureDetection':sum(r['parent_detected'] for r in records)/len(records),
        'node_correct':sum(r['node_correct'] for r in records),'node_denominator':sum(r['node_denominator'] for r in records),
        'edge_correct':sum(r['edge_correct'] for r in records),'edge_denominator':sum(r['edge_denominator'] for r in records),'records':records,
        'scope':'Assistant-authored source graphs are counted only in the reviewed variant, never automatic recognition'}

def reading_order(doc,refs):
    records=[]
    for page in doc['pages']:
        number=page['page_number'];ref=refs[number]
        for a in ref['annotations']:
            if a['content_type']!='layout' or a['verification_status']!='verified':continue
            groups=defaultdict(list)
            for w in page['recognition_words']:groups[w['line'][0]].append(w)
            predictions=[{'id':str(k),'bbox':union([w['bbox'] for w in ws]),'order':min(w['native_index'] for w in ws)} for k,ws in groups.items()]
            expected=[{'id':r['region_id'],'bbox':px(r['bbox'],ref)} for r in a['reference']['regions']]
            mapping=greedy(predictions,expected);byid={p['id']:p for p in predictions};order=a['reference']['reading_order']
            pairs=list(itertools.combinations(order,2));correct=sum(x in mapping and y in mapping and byid[mapping[x]]['order']<byid[mapping[y]]['order'] for x,y in pairs)
            records.append({'page':number,'correct_pairs':correct,'pairs':len(pairs),'matching':'Native block boxes, fixed IoU>=0.5; no sorting by reference'})
    return {'ReadingOrderAccuracy':sum(r['correct_pairs'] for r in records)/sum(r['pairs'] for r in records),'records':records}

def detections(text,table,formulas,figures,queue):
    def flagged(page,box,p0=False):return any(r['page']==page and (not p0 or r['severity']=='P0') and intersect(r['bbox'],box)/max(1,min(area(r['bbox']),area(box)))>.3 for r in queue['items'])
    tp=fp=fn=tn=0
    for r in text['records']:
        truth=not r['exact'];prediction=flagged(r['page'],r['bbox'])
        tp+=int(truth and prediction);fp+=int(not truth and prediction);fn+=int(truth and not prediction);tn+=int(not truth and not prediction)
    critical=[]
    for r in text['records']:
        if r['type']=='technical' and not r['exact']:critical.append({'page':r['page'],'bbox':r['bbox'],'kind':'technical_item'})
    for r in table['records']:
        if r['symbol_scope'] and not r['exact']:critical.append({'page':102,'bbox':r['bbox'],'kind':'symbol_table_cell'})
    critical += [{'page':r['page'],'bbox':r['bbox'],'kind':'formula'} for r in formulas['records'] if not r['exact']]
    critical += [{'page':r['page'],'bbox':r['bbox'],'kind':'figure_relations'} for r in figures['records'] if r['FigureIntegrity']<1]
    missed=[r for r in critical if not flagged(r['page'],r['bbox'],True)]
    return {'overall_precision':'NOT_EVALUABLE','overall_recall':'NOT_EVALUABLE','reason':'Sparse representative annotations do not label all emitted alerts or unflagged page content',
        'annotated_text_regions':{'TP':tp,'FP':fp,'FN':fn,'TN':tn,'Precision':tp/(tp+fp) if tp+fp else None,'Recall':tp/(tp+fn) if tp+fn else None,'denominator_regions':len(text['records'])},
        'annotated_critical_error_recall':(len(critical)-len(missed))/len(critical) if critical else None,
        'annotated_critical_errors':len(critical),'critical_false_negatives':missed,
        'critical_scope':'Non-exact technical items, symbol/subscript/signed table cells, formula structures and figure graphs; no whole-book guarantee'}
