"""Development-only scoring adapters around the existing frozen metric primitives."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import re
from ocr_pipeline.metrics import text_score,table_score,formula_score,figure_score,reading_order,greedy,px,norm
from ocr_pipeline.geometry import center_inside,intersect,area,iou,union
from reading_groups import score_grouped_order

def table_sample(table,annotation,page):
    if not annotation['reference'].get('cells'):return {'CellValueAccuracy':None,'TableIntegrity':None,'correct_cells':0,'cell_denominator':0,'AdjacencyF1':None,'ShapeExact':None,'records':[],'status':'NOT_EVALUABLE: empty reference cell set'}
    if table:
        table=deepcopy(table);ref=annotation['reference'];cells=ref['cells']
        rows={r for c in cells for r in range(c['row'],c['row']+c['rowspan'])}
        cols={r for c in cells for r in range(c['column'],c['column']+c['colspan'])}
        table['cells']=[c for c in table['cells'] if set(range(c['row'],c['row']+c['rowspan']))<=rows and set(range(c['column'],c['column']+c['colspan']))<=cols]
        table['header_rows']=[r for r in table['header_rows'] if r in rows]
    score=table_score(table,annotation,page)
    if table:
        key=lambda c:(c['row'],c['column'],c['rowspan'],c['colspan'])
        score['ShapeExact']=int(set(map(key,table['cells']))==set(map(key,annotation['reference']['cells'])) and table['header_rows']==annotation['reference']['header_rows'])
        score['TableIntegrity']=(score['CellValueAccuracy']+score['AdjacencyF1']+score['ShapeExact'])/3
    return score

def score_views(documents,gates,refs):
    pages=[p for d in documents for p in d['pages'] if p['page_number'] in refs]
    blocks=[b for p in pages for b in p['blocks']];exported=set();allowed=set()
    queue=[i for g in gates for i in g['review_queue']['items'] if i['page'] in refs]
    for g in gates:
        for u in g['trusted_export']['units']:
            exported.update(u['source_word_ids']);allowed.update(u['block_ids'])
            if u['content_type']=='table_row':
                for c in u['structured_payload']['cells']:exported.update(c['source_word_ids']);allowed.add(c['block_id'])
    states={i:s for g in gates for p in g['document']['pages'] if p['page_number'] in refs for i,s in p['gate_word_status'].items()}
    native={p['page_number']:p['raw_words'] for p in pages};fusion={p['page_number']:p['recognition_words'] for p in pages}
    trusted={n:[w for w in words if all(i in exported and states.get(i)=='ACCEPTED' for i in w['source_word_ids'])] for n,words in fusion.items()}
    results={}
    for name,words in [('best_baseline',native),('automatic_before_gate',fusion),('automatic_after_gate',trusted)]:
        text=text_score(words,refs)
        for r in text['records']:
            boxes=[w['bbox'] for w in words.get(r['page'],[]) if center_inside(w['bbox'],r['bbox'])]
            r['text_region_complete']=bool(boxes) and iou(union(boxes),r['bbox'])>=.5
        # Do not count overlapping primary text regions twice.
        overlaps=[]
        for n,page in refs.items():
            eligible=[a for a in page['annotations'] if a['verification_status']=='verified' and a.get('cer_wer_eligible')]
            if any(sum(center_inside(w['bbox'],px(a['bbox'],page)) for a in eligible)>1 for w in words.get(n,[])):overlaps.append(n)
        if overlaps:text.update(CER=None,WER=None,primary_pool_warning='NOT_EVALUABLE: overlapping reference pool on pages '+str(overlaps))
        structural={'table':[],'formula':[],'figure':[]};detection=[];extras=[]
        for n,page in refs.items():
            for kind in structural:
                annotations=[a for a in page['annotations'] if a['verification_status']=='verified' and a['content_type']==kind]
                candidates=[b for b in blocks if b['page_number']==n and b['content_type']==kind] if name!='best_baseline' else []
                mapping=greedy([{'id':b['block_id'],'bbox':b['bbox']} for b in candidates],[{'id':a['annotation_id'],'bbox':px(a['bbox'],page)} for a in annotations])
                byid={b['block_id']:b for b in candidates}
                for b in candidates:
                    if b['block_id'] not in mapping.values() and any(center_inside(b['bbox'],px(a['bbox'],page)) for a in annotations):
                        emitted=b['block_id'] in allowed or kind=='table' and any(c.get('parent_id')==b['block_id'] and c['block_id'] in allowed for c in blocks)
                        extras.append({'kind':kind,'page':n,'id':b['block_id'],'exported':emitted})
                for a in annotations:
                    block=byid.get(mapping.get(a['annotation_id']));use=block if name!='automatic_after_gate' or block and block['block_id'] in allowed else None
                    detection.append({'page':n,'kind':kind,'annotation_id':a['annotation_id'],'detected':bool(block)})
                    one={n:page|{'annotations':[a]}}
                    if kind=='table':
                        table=deepcopy(block['structured_payload']) if block else None
                        if table and name=='automatic_after_gate':
                            table['cells']=[c for c in table['cells'] if c.get('unified_block_id') in allowed]
                            if not table['cells']:table=None
                        record=table_sample(table,a,page)
                    elif kind=='formula':
                        record=formula_score([use] if use else [],one)['records'][0]
                        record['exact']=record['tree'] is not None and a['reference'].get('structure') is not None and record['tree']==a['reference']['structure']
                    else:
                        if a['reference'].get('nodes') is None:record={'FigureIntegrity':None,'NodeLabelF1':None,'EdgeF1':None,'node_correct':0,'node_denominator':0,'edge_correct':0,'edge_denominator':0}
                        else:
                            a=deepcopy(a);a['reference']['edges']=a['reference'].get('edges') or []
                            one={n:page|{'annotations':[a]}}
                            record=figure_score([use] if use else [],one)['records'][0]
                            graph=use['structured_payload'].get('graph',{}) if use else {};nodes=graph.get('nodes',[])
                            match=greedy([n|{'id':n.get('id',n.get('node_id'))} for n in nodes],[n|{'id':n['node_id'],'bbox':px(n['bbox'],page)} for n in a['reference']['nodes']])
                            reverse={p:r for r,p in match.items()}
                            def edge(s,r,t):return (tuple(sorted([s,t])),r) if r=='connected_to_undirected' else (s,r,t)
                            edges={edge(reverse[s],r,reverse[t]) for s,r,t in graph.get('edges',[]) if s in reverse and t in reverse};target={edge(*e) for e in a['reference']['edges']}
                            good=len(edges&target);record['edge_correct']=good;record['EdgeF1']=2*good/(len(graph.get('edges',[]))+len(target)) if target else None
                            record['FigureIntegrity']=.5*record['NodeLabelF1']+.5*record['EdgeF1'] if record['EdgeF1'] is not None else None
                            if not a['reference']['edges']:record.update(EdgeF1=None,FigureIntegrity=None)
                    structural[kind].append(record|{'page':n,'annotation_id':a['annotation_id'],'bbox':px(a['bbox'],page),'exported':bool(use) if kind!='table' else bool(table)})
        exact=sum(r['exact'] for r in text['records']);captions=[r for r in text['records'] if r['type']=='caption']
        complete=[]
        if name=='automatic_after_gate':
            before={r['annotation_id']:r for r in results['automatic_before_gate']['text']['records']}
            complete=[r for r in text['records'] if r['prediction'] and r['prediction']==before[r['annotation_id']]['prediction']]
        results[name]={'text':text,'exact_correct':exact,'exact_total':len(text['records']),'ExactMatch':exact/len(text['records']) if text['records'] else None,
          'structured':structural,'detection':detection,'extra_predictions_inside_annotated_scope':extras,'caption_correct':sum(r['exact'] for r in captions),'caption_total':len(captions),
          'text_regions_complete':sum(r['text_region_complete'] for r in text['records']),
          'accepted_complete_text_subset':{'regions':len(complete),'exact_correct':sum(r['exact'] for r in complete),'character_edits':sum(r['character_edits'] for r in complete),
            'reference_characters':sum(r['reference_characters'] for r in complete),'token_edits':sum(r['token_edits'] for r in complete),'reference_tokens':sum(r['reference_tokens'] for r in complete)} if name=='automatic_after_gate' else None}
        out=results[name];tables=structural['table'];formulas=structural['formula'];figures=structural['figure']
        ratio=lambda a,b:a/b if b else None
        mean=lambda xs:sum(xs)/len(xs) if xs else None
        out['CellValueAccuracy']=ratio(sum(t['correct_cells'] for t in tables),sum(t['cell_denominator'] for t in tables))
        out['TableIntegrity']=mean([t['TableIntegrity'] for t in tables if t['TableIntegrity'] is not None]);out['FormulaIntegrity']=ratio(sum(t['exact'] for t in formulas),len(formulas))
        out['FigureIntegrity']=mean([t['FigureIntegrity'] for t in figures if t['FigureIntegrity'] is not None])
        out['LabelAccuracy']=ratio(sum(t['node_correct'] for t in figures),sum(t['node_denominator'] for t in figures))
        out['RelationAccuracy']=ratio(sum(t['edge_correct'] for t in figures),sum(t['edge_denominator'] for t in figures))
        out['CaptionAccuracy']=ratio(out['caption_correct'],out['caption_total'])
        out['ROI_detection_counts']={k:{'detected':sum(r['detected'] for r in detection if r['kind']==k),'total':sum(r['kind']==k for r in detection),'global_precision':'NOT_EVALUABLE: sparse scope'} for k in structural}
        if complete:
            subset=out['accepted_complete_text_subset'];subset['CER']=ratio(subset['character_edits'],subset['reference_characters']);subset['WER']=ratio(subset['token_edits'],subset['reference_tokens'])
    before=results['automatic_before_gate'];after=results['automatic_after_gate'];confusion=Counter();critical_fa=[];critical=[]
    critical_fa.extend(r|{'kind':'extra_'+r['kind']} for r in after['extra_predictions_inside_annotated_scope'] if r['exported'])
    def flagged(n,box,p0=False):return any(q['page']==n and (not p0 or q['severity']=='P0') and intersect(q['bbox'],box)/max(1,min(area(q['bbox']),area(box)))>.3 for q in queue)
    for r in before['text']['records']:
        wrong=not r['exact'];alert=flagged(r['page'],r['bbox']);confusion['TP' if wrong and alert else 'FN' if wrong else 'FP' if alert else 'TN']+=1
        if wrong and (r['type']=='technical' or re.search(r'\d|[Ωµμ≤≥]',r['reference'])):critical.append(r|{'kind':'technical_text'})
    for r in after['text']['records']:
        if (r['type']=='technical' or re.search(r'\d|[Ωµμ≤≥]',r['reference'])) and r['prediction'] and not r['exact']:critical_fa.append({'kind':'technical','page':r['page'],'id':r['annotation_id']})
    for view in [before,after]:
        for kind,items in view['structured'].items():
            for r in items:
                if kind=='table':
                    bad=[c for c in r['records'] if not c['exact']];wrong=bool(bad);emitted=any(c['prediction'] is not None for c in bad)
                elif kind=='formula':wrong=not r['exact'];emitted=bool(r['prediction'])
                else:wrong=r['FigureIntegrity'] is not None and r['FigureIntegrity']<1;emitted=r['exported']
                if wrong and view is before:critical.append(r|{'kind':kind})
                if wrong and emitted and view is after:critical_fa.append({'kind':kind,'page':r['page'],'id':r['annotation_id']})
    missed=[{'kind':r['kind'],'page':r['page'],'id':r['annotation_id']} for r in critical if not flagged(r['page'],r['bbox'],True)]
    false_rejection=[r['annotation_id'] for r,a in zip(before['text']['records'],after['text']['records']) if r['exact'] and not a['exact']]
    order=[]
    for n,page in refs.items():
        for a in page['annotations']:
            if a['verification_status']!='verified' or a['content_type']!='layout':continue
            candidates=[b for b in blocks if b['page_number']==n];mapping=greedy([{'id':b['block_id'],'bbox':b['bbox']} for b in candidates],[{'id':r['region_id'],'bbox':px(r['bbox'],page)} for r in a['reference']['regions']])
            lookup={b['block_id']:b for b in candidates};pairs=list(combinations(a['reference']['reading_order'],2));correct=sum(x in mapping and y in mapping and lookup[mapping[x]]['reading_order']<lookup[mapping[y]]['reading_order'] for x,y in pairs)
            order.append({'page':n,'correct':correct,'total':len(pairs)})
    confusion['precision']=confusion['TP']/(confusion['TP']+confusion['FP']) if confusion['TP']+confusion['FP'] else None
    confusion['recall']=confusion['TP']/(confusion['TP']+confusion['FN']) if confusion['TP']+confusion['FN'] else None
    unknown=[{'kind':kind,'page':r['page'],'id':r['annotation_id']} for kind,items in after['structured'].items() for r in items if r['exported'] and (kind=='figure' and r['FigureIntegrity'] is None or kind=='formula' and r['reference_tree'] is None or kind=='table' and not r['cell_denominator'])]
    return {'views':results,'detector':dict(confusion),'critical_annotated_errors':len(critical),'critical_false_negatives':missed,'critical_recall':(len(critical)-len(missed))/len(critical) if critical else None,'exported_critical_accuracy_unknown':unknown,
      'known_critical_false_acceptance':critical_fa,'critical_scope':'All wrong annotated technical items, table cells, formula structures and evaluable figure graphs; full-page semantic truth NOT_EVALUABLE',
      'all_annotated_text_false_acceptance':[{'page':r['page'],'id':r['annotation_id']} for r in after['text']['records'] if r['prediction'] and not r['exact']],
      'safe_content_false_rejection':false_rejection,'reading_order_blocks':order,
      'reading_order_grouped_v1':score_grouped_order(pages,refs),
      'native_reading_order_historical_definition':reading_order({'pages':pages},refs) if sum(r['total'] for r in order) else None,
      'coverage':{'native_denominator':sum(len(p['raw_words']) for p in pages),'accepted_status_words':sum(s=='ACCEPTED' for s in states.values()),'accepted_export_words':sum(i in exported and s=='ACCEPTED' for i,s in states.items())},
      'review':{'regions':len(queue),'severity':dict(Counter(q['severity'] for q in queue)),'direct_native_words':len({i for q in queue for i in q['source_word_ids']})},
      'global_accuracy_and_global_detector_precision_recall':'NOT_EVALUABLE: sparse annotations','human_verified':0}
