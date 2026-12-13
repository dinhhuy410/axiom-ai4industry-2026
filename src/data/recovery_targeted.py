"""Compile an expanded source-context table review without changing prior records."""
from source_recovery_workbench import WORK,save,make_record
from recovery_observation_compile import evidence
from ocr_pipeline.storage import read_json,canonical
from recovery_review import apply_recovery
from pathlib import Path

def main():
    observation=read_json(WORK/'expanded_table_context.json');item=next(i for i in read_json(WORK/'review_inventory.json')['items'] if i['key']==observation['table_key']);doc=read_json(item['snapshot']);p=doc['pages'][0];parent=next(b for b in p['blocks'] if b['block_id']==item['block_id']);table=next(t for f in WORK.glob('table_observations*.json') for t in read_json(f).get('tables',[]) if t['key']==item['key'])
    ox,oy=observation['source_roi'][:2];xs=[x+ox for x in observation['measured_x_lines_relative']];ys=[y+oy for y in observation['measured_y_lines_relative']];box=[xs[0],ys[0],xs[-1],ys[-1]]
    scope=set(parent['source_word_ids'])|{i for b in p['blocks'] if b['parent_id']==parent['block_id'] for i in b['source_word_ids']}
    if any(w['word_id'] not in scope and box[0]<=w['bbox'][0]<w['bbox'][2]<=box[2] and box[1]<=w['bbox'][1]<w['bbox'][3]<=box[3] for w in p['raw_words']):raise ValueError('Expanded grid overlaps foreign source ownership')
    cells=[{'row':r,'column':c,'rowspan':1,'colspan':1,'bbox':[xs[c],ys[r],xs[c+1],ys[r+1]],'text':text,'status':'VERIFIED'} for r,row in enumerate(table['rows']) for c,text in enumerate(row)]
    proposal={'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','before_structure_sha256':canonical(parent['structured_payload']),'basis':'source_explicit_ruled_grid','bbox':box,'rows':observation['rows'],'columns':observation['columns'],'header_rows':observation['header_rows'],'x_lines':xs,'y_lines':ys,'cells':cells}
    record=make_record(evidence(p,Path(item['snapshot'])),parent,doc,parent['selected_content'],reason=observation['observation']);record.update(review_scope='STRUCTURE_ONLY',geometry_review=proposal)
    data=read_json(WORK/'source_reviews_refined.json');records=[r for r in data['records'] if r['page']==item['page']]+[record]
    _,gated,_=apply_recovery(doc,records,item['snapshot_sha256'],read_json(WORK/'source_inventory.json')['config_hash'])
    rows=[u for u in gated['trusted_export']['units'] if u.get('parent_id')==parent['block_id']]
    if len(rows)!=observation['rows']:raise ValueError('Expanded source grid did not recover every reviewed row')
    save(WORK/'source_reviews_final.json',data|{'records':data['records']+[record]})
    save(WORK/'targeted_recovery_receipt.json',{'PASS':True,'source_table':item['key'],'eligible_rows':len(rows),'previous_accepted_words':read_json(WORK/'review_validation_refined.json')['pages'][next(n for n,x in enumerate(read_json(WORK/'review_validation_refined.json')['pages']) if x['page']==item['page'])]['accepted_words'],'new_accepted_words':gated['coverage']['accepted_export_word_count'],'records':len(data['records'])+1,'human_verified':False})
if __name__=='__main__':main()
