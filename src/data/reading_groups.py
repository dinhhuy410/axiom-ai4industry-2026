"""Versioned diagnostic grouping of native blocks, independent of reference geometry."""
from collections import defaultdict
from itertools import combinations
from ocr_pipeline.geometry import union
from ocr_pipeline.metrics import greedy,px

VERSION='native_group_block_order_v1'

def prediction_groups(page):
    """Group by native OCR block identity; measure the pipeline's emitted block order."""
    grouped=defaultdict(list)
    for word in page['recognition_words']:
        grouped[str(word['line'][0])].append(word)
    result=[]
    for native,words in grouped.items():
        ids={i for w in words for i in w['source_word_ids']}
        owners=[b for b in page['blocks'] if ids.intersection(b['source_word_ids'])]
        orders=[b['reading_order'] for b in owners if b['reading_order'] is not None]
        result.append({'id':'native_block_'+native,'native_block_id':native,'bbox':union([w['bbox'] for w in words]),
            'source_word_ids':sorted(ids),'block_ids':[b['block_id'] for b in owners],
            'first_order':min(orders) if orders else None,'last_order':max(orders) if orders else None})
    return sorted(result,key=lambda g:(g['first_order'] is None,g['first_order'] or 0,g['id']))

def score_grouped_order(pages,refs):
    """Match only after prediction groups exist; retain the existing greedy IoU threshold."""
    records=[]
    for page in pages:
        groups=prediction_groups(page)
        for annotation in refs[page['page_number']]['annotations']:
            if annotation['verification_status']!='verified' or annotation['content_type']!='layout':continue
            ref=annotation['reference'];reference_page=refs[page['page_number']]
            mapping=greedy(groups,[{'id':r['region_id'],'bbox':px(r['bbox'],reference_page)} for r in ref['regions']])
            byid={g['id']:g for g in groups};correct=[];unmatched=[];inverted=[];interleaved=[]
            for left,right in combinations(ref['reading_order'],2):
                pair=[left,right]
                if left not in mapping or right not in mapping:unmatched.append(pair);continue
                a,b=byid[mapping[left]],byid[mapping[right]]
                if a['last_order'] is None or b['first_order'] is None:unmatched.append(pair)
                elif a['last_order']<b['first_order']:correct.append(pair)
                elif b['last_order']<a['first_order']:inverted.append(pair)
                else:interleaved.append(pair)
            total=len(list(combinations(ref['reading_order'],2)))
            records.append({'page':page['page_number'],'annotation_id':annotation['annotation_id'],'groups':groups,
                'matching':mapping,'matched_regions':len(mapping),'unmatched_regions':[r['region_id'] for r in ref['regions'] if r['region_id'] not in mapping],
                'unmatched_prediction_groups':[g['id'] for g in groups if g['id'] not in mapping.values()],
                'correct_pairs':correct,'inverted_pairs':inverted,'unmatched_pairs':unmatched,'interleaved_pairs':interleaved,
                'matched_pairs':len(correct)+len(inverted)+len(interleaved),'correct':len(correct),'total':total})
    return {'version':VERSION,'grouping_input':'native OCR block IDs and emitted source ownership/order; no reference input',
        'correct':sum(r['correct'] for r in records),'total':sum(r['total'] for r in records),'records':records}
