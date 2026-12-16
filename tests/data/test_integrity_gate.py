"""Source-bound synthetic regressions; no OCR, model, textbook or evaluation references."""
import sys,tempfile,unittest,json
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from PIL import Image
from ocr_pipeline.contracts import word_ids,component
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.review import apply_review
from ocr_pipeline.storage import sha,canonical
from ocr_pipeline.eligibility import relation_supported,validate_export,VERSION
from ocr_pipeline.runner import required_valid

def fixture(root):
    image=Path(root)/'source.png';Image.new('RGB',(400,300),'white').save(image)
    page={'document_id':'synthetic','source_pdf':'unused.pdf','source_hash':'synthetic_source','page_number':1,'source_image':str(image),
      'source_image_sha256':sha(image),'width':400,'height':300,'dpi':300,'config_hash':'config'}
    words=word_ids(page,[{'text':v,'bbox':[10,20+50*i,180,40+50*i],'confidence':100,'line':[i+1,1,1]} for i,v in enumerate(['Safe.','Unsafe.'])])
    doc=fuse(page,words,deepcopy(words),{k:component('NOT_DETECTED') for k in ['layout','tables','formulas','figures']},{})
    for r in doc['pages'][0]['word_risks'].values():r.update(severity=None,reasons=[])
    return doc

def record(doc,block):
    page=doc['pages'][0]
    return {'document_id':doc['document_id'],'source_hash':doc['source_hash'],'config_hash':'config','automatic_snapshot_hash':'snapshot',
      'content_id':block['block_id'],'before':block['selected_content'],'after':'Corrected safe text.','reason':'Synthetic source correction',
      'evidence':{'image':page['source_image'],'image_sha256':page['source_image_sha256'],'source_image_sha256':page['source_image_sha256'],'crop_bbox':[0,0,400,300]}}

class IntegrityTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.doc=fixture(self.temp.name)
    def test_unresolved_high_confidence_text_and_safe_retention(self):
        d=self.doc;d['pages'][0]['blocks'][1]['verification_status']='UNRESOLVED'
        g=gate(d);self.assertEqual([u['selected_content'] for u in g['trusted_export']['units']],['Safe.'])
        self.assertEqual(g['coverage']['native_word_denominator'],2);self.assertEqual(d['pages'][0]['raw_words'],g['document']['pages'][0]['raw_words'])
    def test_conflicting_transaction_rejected(self):
        b=self.doc['pages'][0]['blocks'][0];r=record(self.doc,b);r['after']='Safe.';other=deepcopy(r);other['after']='Wrong.'
        with self.assertRaises(ValueError):apply_review(self.doc,[r,other],'snapshot','config')
    def test_caption_and_variable_token_projection(self):
        b=self.doc['pages'][0]['blocks'][0];b['content_type']='caption'
        changed,g,_=apply_review(self.doc,[record(self.doc,b)],'snapshot','config')
        self.assertEqual(changed['pages'][0]['recognition_words'][0]['text'],'Corrected safe text.')
        self.assertEqual(changed['pages'][0]['raw_words'][0]['text'],'Safe.')
        self.assertTrue(any(u['selected_content']=='Corrected safe text.' for u in g['trusted_export']['units']))
    def test_unresolved_decision_revokes_review(self):
        b=self.doc['pages'][0]['blocks'][0];r=record(self.doc,b);r.update(status='UNRESOLVED',after=b['selected_content'])
        changed,g,_=apply_review(self.doc,[r],'snapshot','config')
        self.assertFalse(any(b['block_id'] in u['block_ids'] for u in g['trusted_export']['units']))
    def test_declared_missing_condition_blocks_value_only(self):
        self.doc['pages'][0]['blocks'][1]['required_dependencies']=['missing_condition']
        self.assertEqual(len(gate(self.doc)['trusted_export']['units']),1)
    def test_stale_correction_rejected(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r['before']='stale'
        with self.assertRaises(ValueError):apply_review(self.doc,[r],'snapshot','config')
    def test_unresolved_formula(self):
        b=self.doc['pages'][0]['blocks'][1];b.update(content_type='formula',verification_status='UNRESOLVED',structured_payload={'selected_tree':['x'],'selected_latex':'x=1'})
        self.assertEqual(len(gate(self.doc)['trusted_export']['units']),1)
    def test_unresolved_table_container(self):
        b=self.doc['pages'][0]['blocks'][1];b.update(content_type='table',verification_status='UNRESOLVED',structured_payload={'cells':[]})
        self.assertEqual(len(gate(self.doc)['trusted_export']['units']),1)
    def graph(self):
        p=self.doc['pages'][0];proof=record(self.doc,p['blocks'][0])['evidence']
        return {'coordinate_space':'source_300dpi_pixels_xyxy','nodes':[{'id':'a','label':'A','bbox':[10,20,30,40]},{'id':'b','label':'B','bbox':[60,20,80,40]}],
          'edges':[['a','directed_connection','b']], 'relation_evidence':[{'edge':['a','directed_connection','b'],'basis':'source_explicit',
            'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','direction':['a','b'],'evidence':proof}]}
    def test_supported_relation_retained(self):self.assertTrue(relation_supported(self.graph(),self.doc['pages'][0]))
    def test_supported_graph_can_export_without_blanket_block(self):
        b=self.doc['pages'][0]['blocks'][0];b.update(content_type='figure',verification_status='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT',structured_payload={'graph':self.graph()})
        self.assertTrue(any(u['content_type']=='figure' for u in gate(self.doc)['trusted_export']['units']))
    def test_wrong_relation_direction(self):
        g=self.graph();g['relation_evidence'][0]['direction']=['b','a'];self.assertFalse(relation_supported(g,self.doc['pages'][0]))
    def test_missing_relation_evidence(self):
        g=self.graph();g.pop('relation_evidence');self.assertFalse(relation_supported(g,self.doc['pages'][0]))
    def test_geometry_is_not_connection_evidence(self):
        g=self.graph();g['relation_evidence'][0]['basis']='spatial_proximity';self.assertFalse(relation_supported(g,self.doc['pages'][0]))
    def test_unsupported_relation_cannot_export(self):
        b=self.doc['pages'][0]['blocks'][1];g=self.graph();g['edges'][0][1]='causes'
        b.update(content_type='figure',verification_status='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT',structured_payload={'graph':g})
        self.assertFalse(any(u['content_type']=='figure' for u in gate(self.doc)['trusted_export']['units']))
    def test_export_tampering_rejected(self):
        result=gate(self.doc);result['trusted_export']['units'].append({'index_eligibility':True})
        with self.assertRaises(ValueError):validate_export(result)
    def test_source_span_mismatch(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r['source_word_ids']=['different_span']
        with self.assertRaises(ValueError):apply_review(self.doc,[r],'snapshot','config')
    def test_unrelated_crop_is_not_source_evidence(self):
        b=self.doc['pages'][0]['blocks'][0];b['content_type']='caption';r=record(self.doc,b)
        path=Path(self.temp.name)/'wrong.png';Image.new('RGB',(400,300),'black').save(path)
        r['evidence'].update(image=str(path),image_sha256=sha(path))
        with self.assertRaises(ValueError):apply_review(self.doc,[r],'snapshot','config')
    def test_no_human_status_escalation(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r['human_verified']=True
        with self.assertRaises(ValueError):apply_review(self.doc,[r],'snapshot','config')
    def test_legacy_checkpoint_is_not_trusted(self):
        folder=Path(self.temp.name);(folder/'completion.json').write_text(json.dumps({'identity':'old','status':'COMPLETE','files':{}}))
        self.assertFalse(required_valid(folder,'old'))
    def test_regating_preserves_review_projection(self):
        b=self.doc['pages'][0]['blocks'][0];b['content_type']='caption'
        changed,first,_=apply_review(self.doc,[record(self.doc,b)],'snapshot','config');second=gate(changed)
        self.assertEqual(first['trusted_export']['units'],second['trusted_export']['units'])
    def table(self,condition=False):
        p=self.doc['pages'][0];original=deepcopy(p['blocks'][1]);parent=p['blocks'][1]
        parent.update(content_type='table',source_word_ids=[],verification_status='UNVERIFIED',structured_payload={'cells':[],'header_rows':[0],'geometry_status':'SUCCESS'})
        cells=[]
        for row,col,text in [(0,0,'Condition'),(0,1,'Value'),(1,1,'42')]+([(1,0,'Verified condition')] if condition else []):
            c=deepcopy(original);c.update(block_id='cell_'+str(row)+str(col),parent_id=parent['block_id'],content_type='table_cell',selected_content=text,
              source_word_ids=original['source_word_ids'] if row==1 and col==1 else [],verification_status='SOURCE_IMAGE_REVIEWED_BY_ASSISTANT',
              structured_payload={'row':row,'column':col,'cell_id':'c'+str(row)+str(col),'text':text})
            cells.append(c)
        p['blocks']+=cells;parent['structured_payload']['cells']=[c['structured_payload']|{'unified_block_id':c['block_id']} for c in cells]
        return parent,cells
    def test_missing_table_condition_cannot_export_row(self):
        self.table();g=gate(self.doc)
        self.assertFalse(any(u['content_type']=='table_row' and any(c['row']==1 for c in u['structured_payload']['cells']) for u in g['trusted_export']['units']))
        self.assertTrue(any(u['selected_content']=='Safe.' for u in g['trusted_export']['units']))
    def test_complete_conditioned_row_can_export(self):
        self.table(True);g=gate(self.doc)
        self.assertTrue(any(u['content_type']=='table_row' and any(c['row']==1 for c in u['structured_payload']['cells']) for u in g['trusted_export']['units']))
    def test_unresolved_header_blocks_dependent_row(self):
        _,cells=self.table(True);cells[0]['review_decision']='UNRESOLVED'
        self.assertFalse(any(u['content_type']=='table_row' for u in gate(self.doc)['trusted_export']['units']))
    def test_regating_reviewed_critical_text_is_stable(self):
        b=self.doc['pages'][0]['blocks'][0]
        for w in b['source_word_ids']:self.doc['pages'][0]['word_risks'][w].update(severity='P0',reasons=['numeric_unit_or_confusable_symbol'])
        changed,first,_=apply_review(self.doc,[record(self.doc,b)],'snapshot','config')
        self.assertEqual(first['trusted_export']['units'],gate(changed)['trusted_export']['units'])

if __name__=='__main__':unittest.main()
