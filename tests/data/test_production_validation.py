"""Targeted evaluator/orchestration tests; synthetic references only, no model inference."""
import sys,unittest,tempfile,json
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from production_metrics import table_sample,score_views
from validation import evaluate,verify_candidate,save,PAGES
from ocr_pipeline.storage import sha

def annotation(kind='technical',text='x',identifier='a'):
    return {'annotation_id':identifier,'content_type':kind,'verification_status':'verified','cer_wer_eligible':True,'bbox':[0,0,1000,1000],'reference':{'text':text}}
def document():
    w={'text':'x','bbox':[0,0,100,100],'word_id':'w','source_word_ids':['w'],'line':[1,1,1],'native_index':0}
    b={'block_id':'b','page_number':1,'content_type':'text','bbox':[0,0,100,100],'reading_order':0,'source_word_ids':['w'],'selected_content':'x','structured_payload':None}
    return {'pages':[{'page_number':1,'raw_words':[w],'recognition_words':[w],'blocks':[b]}]}
def reference(annotations):return {1:{'width':100,'height':100,'annotations':annotations}}
def gated(doc,export=False):
    return {'document':{'pages':[{'page_number':1,'gate_word_status':{'w':'ACCEPTED' if export else 'QUARANTINED'}}]},
      'trusted_export':{'units':[{'source_word_ids':['w'],'block_ids':['b'],'content_type':'clause_or_native_paragraph'}] if export else []},'review_queue':{'items':[]}}

class ValidationTests(unittest.TestCase):
    def test_fixed_denominator_after_withholding(self):
        d=document();r=score_views([d],[gated(d)],reference([annotation()]))
        self.assertEqual(r['views']['automatic_after_gate']['text']['reference_characters'],1)
        self.assertEqual(r['views']['automatic_after_gate']['text']['CER'],1)
        self.assertEqual(r['views']['automatic_after_gate']['accepted_complete_text_subset']['regions'],0)
    def test_wrong_technical_text_export_counted(self):
        d=document();r=score_views([d],[gated(d,True)],reference([annotation(text='y')]))
        self.assertEqual(len(r['known_critical_false_acceptance']),1)
    def test_no_duplicate_primary_pool(self):
        d=document();r=score_views([d],[gated(d)],reference([annotation(identifier='a'),annotation(identifier='b')]))
        self.assertIsNone(r['views']['best_baseline']['text']['CER'])
    def test_unverified_excluded_from_primitive(self):
        a=annotation();a['verification_status']='needs_review';d=document();r=score_views([d],[gated(d)],reference([a]))
        self.assertEqual(r['views']['best_baseline']['text']['reference_characters'],0)
    def test_sparse_table_does_not_penalize_unsampled_rows(self):
        cells=[{'row':r,'column':0,'rowspan':1,'colspan':1,'text':str(r),'bbox':[0,r*10,100,r*10+10]} for r in range(3)]
        a=annotation('table');a['reference']={'cells':cells[:2],'rows':2,'columns':1,'header_rows':[0]}
        table={'bbox':[0,0,100,100],'cells':cells,'rows':3,'columns':1,'header_rows':[0]}
        self.assertEqual(table_sample(table,a,{'width':100,'height':100})['TableIntegrity'],1)
    def test_parent_matching_is_one_to_one(self):
        d=document();b=d['pages'][0]['blocks'][0];b.update(content_type='formula',selected_content='x=1',structured_payload={'selected_tree':'unused'})
        a=annotation('formula');a.update(cer_wer_eligible=False,reference={'structure':['eq','x','1']})
        c=deepcopy(a);c['annotation_id']='second'
        r=score_views([d],[gated(d)],reference([a,c]))
        self.assertEqual(sum(x['detected'] for x in r['views']['automatic_before_gate']['detection']),1)
    def test_wrong_exported_graph_with_zero_correct_nodes_is_not_hidden(self):
        d=document();b=d['pages'][0]['blocks'][0];b.update(content_type='figure',structured_payload={'graph':{'nodes':[{'id':'p','label':'wrong','bbox':[0,0,50,100]}],'edges':[]}})
        g=gated(d,True);g['trusted_export']['units'][0]['content_type']='figure'
        a=annotation('figure');a.update(cer_wer_eligible=False,reference={'nodes':[{'node_id':'r','label':'right','bbox':[0,0,500,1000]}],'edges':[['r','linked','r']]})
        r=score_views([d],[g],reference([a]));self.assertTrue(any(x['kind']=='figure' for x in r['known_critical_false_acceptance']))
    def test_empty_reference_edges_not_perfect(self):
        d=document();a=annotation('figure');a.update(cer_wer_eligible=False,reference={'nodes':[],'edges':[]})
        r=score_views([d],[gated(d)],reference([a]));self.assertIsNone(r['views']['automatic_before_gate']['structured']['figure'][0]['FigureIntegrity'])
    def test_undirected_relation_normalized_after_node_mapping(self):
        d=document();b=d['pages'][0]['blocks'][0]
        b.update(content_type='figure',structured_payload={'graph':{'nodes':[{'id':'pA','label':'R','bbox':[50,0,100,100]},{'id':'pB','label':'L','bbox':[0,0,50,100]}],'edges':[['pA','connected_to_undirected','pB']]}})
        a=annotation('figure');a.update(cer_wer_eligible=False,reference={'nodes':[{'node_id':'rA','label':'L','bbox':[0,0,500,1000]},{'node_id':'rB','label':'R','bbox':[500,0,1000,1000]}],'edges':[['rA','connected_to_undirected','rB']]})
        r=score_views([d],[gated(d)],reference([a]));self.assertEqual(r['views']['automatic_before_gate']['FigureIntegrity'],1)
    def test_production_reading_order_uses_blocks(self):
        d=document();base=d['pages'][0]['blocks'][0]
        boxes=[[0,0,40,40],[0,50,40,90],[60,0,100,40],[60,50,100,90]]
        d['pages'][0]['blocks']=[base|{'block_id':str(i),'reading_order':i,'bbox':box} for i,box in enumerate(boxes)]
        a=annotation('layout');a.update(cer_wer_eligible=False,reference={'regions':[{'region_id':str(i),'bbox':[x*10 for x in box]} for i,box in enumerate(boxes)],'reading_order':['0','1','2','3']})
        r=score_views([d],[gated(d)],reference([a]));self.assertEqual(r['reading_order_blocks'][0]['correct'],6)
    def test_no_reference_decode_without_prediction_seal(self):
        with tempfile.TemporaryDirectory() as tmp,patch('validation.verify_candidate',return_value={}),patch('validation.verify_predictions',side_effect=ValueError('unsealed')):
            with self.assertRaises(ValueError):evaluate(Path(tmp))
            self.assertFalse((Path(tmp)/'evaluation').exists())
    def test_frozen_source_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'code.py';p.write_text('safe');config=root/'candidate/resolved_config.json';save(config,{})
            save(root/'candidate/manifest.json',{'files':{str(p):sha(p)},'config_sha256':sha(config)})
            verify_candidate(root);p.write_text('changed')
            with self.assertRaises(ValueError):verify_candidate(root)
    def test_authorized_selection_has_twenty_unique_pages(self):self.assertEqual(len(PAGES),20);self.assertEqual(len(set(PAGES)),20)

if __name__=='__main__':unittest.main()
