"""Synthetic source recovery transactions and mathematical structure boundaries."""
import sys,tempfile,unittest,json
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from PIL import Image,ImageDraw
from test_integrity_gate import fixture,record
from ocr_pipeline.storage import canonical,sha
from ocr_pipeline.eligibility import validate_export
from recovery_review import apply_recovery,validate_grid,REVIEWED
from recovery_math import parse

class MathTests(unittest.TestCase):
    def test_subtraction_is_not_multiplication(self):self.assertIn('subtraction',str(parse('x=1-p')))
    def test_negative_exponent(self):self.assertIn('negate',str(parse('p=10^{-3}')))
    def test_decimal_comma_preserved(self):self.assertIn('0,67',str(parse('k=0{,}67')))
    def test_fraction_and_epsilon(self):self.assertIn('sqrt',str(parse(r'k=\frac{1}{\sqrt{\varepsilon}}')))
    def test_relation_and_arctan(self):self.assertIn('arctan',str(parse(r'\alpha\geq\arctan(\frac{n_1}{n_2})')))
    def test_chain_preserves_relations(self):self.assertEqual(len(parse('D=P+R=1101')['tree']),4)
    def test_function_argument(self):self.assertIn('call',str(parse('p(i)=p(i-1)/2^{i-1}')))
    def test_named_subscripts(self):self.assertIn('MTBF',str(parse(r'T_{\mathrm{MTBF}}=n/(v*R)')))
    def test_multiplication_explicit(self):self.assertIn('multiplication',str(parse('E=m*(1-p)^n/n')))
    def test_incomplete_rejected(self):
        for value in ['x=','x+','=1',r'\frac{1}',r'\unknown{x}']:
            with self.assertRaises(ValueError):parse(value)
    def test_unbalanced_rejected(self):
        with self.assertRaises(ValueError):parse('x=(a+b')
    def test_unsupported_does_not_get_opaque_ast(self):
        with self.assertRaises(ValueError):parse(r'\begin{array}1-1=0\end{array}')

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.doc=fixture(self.tmp.name);p=self.doc['pages'][0]
        image=Image.new('RGB',(400,300),'white');draw=ImageDraw.Draw(image)
        for x in [5,200]:draw.line((x,5,x,140),fill='black',width=3)
        for y in [5,60,140]:draw.line((5,y,200,y),fill='black',width=3)
        image.save(p['source_image']);p['source_image_sha256']=sha(p['source_image'])
        old=deepcopy(p['blocks']);parent=deepcopy(old[0]);parent.update(block_id='table',content_type='table',selected_content='table',source_word_ids=[],bbox=[5,5,200,140],parent_id=None,verification_status='UNRESOLVED',structured_payload={'rows':2,'columns':1,'header_rows':[0],'geometry_status':'UNRESOLVED','cells':[]})
        for n,b in enumerate(old):
            b.update(content_type='table_cell',parent_id='table',verification_status='UNRESOLVED',structured_payload={'cell_id':str(n),'row':n,'column':0,'rowspan':1,'colspan':1,'text':b['selected_content']})
            parent['structured_payload']['cells'].append(b['structured_payload']|{'unified_block_id':b['block_id']})
        p['blocks']=[parent,*old];self.parent=parent
        self.r=record(self.doc,parent);self.r.update(page=1,status='VERIFIED',after='table',human_verified=False)
        self.r['geometry_review']={'before_structure_sha256':canonical(parent['structured_payload']),'verification_status':REVIEWED,'basis':'source_explicit_ruled_grid','bbox':[5,5,200,140],'rows':2,'columns':1,'header_rows':[0],'x_lines':[5,200],'y_lines':[5,60,140],'cells':[{'row':0,'column':0,'rowspan':1,'colspan':1,'bbox':[5,5,200,60],'text':'Header','status':'VERIFIED'},{'row':1,'column':0,'rowspan':1,'colspan':1,'bbox':[5,60,200,140],'text':'42 Ω','status':'VERIFIED'}]}
    def apply(self):return apply_recovery(self.doc,[self.r],'snapshot','config')
    def test_grid_repair_preserves_raw_and_unique_ownership(self):
        before=canonical(self.doc);d,g,_=self.apply();self.assertEqual(before,canonical(self.doc));self.assertEqual(d['pages'][0]['raw_words'],self.doc['pages'][0]['raw_words']);ids=[i for b in d['pages'][0]['blocks'] for i in b['source_word_ids']];self.assertEqual(len(ids),len(set(ids)));self.assertTrue(validate_export(g))
    def test_repaired_rows_eligible(self):
        _,g,_=self.apply();self.assertEqual(len(g['trusted_export']['units']),2)
    def test_unresolved_cell_holds_its_row(self):
        self.r['geometry_review']['cells'][1]['status']='UNRESOLVED';_,g,_=self.apply();self.assertEqual(len(g['trusted_export']['units']),1)
    def test_unresolved_header_holds_dependent_rows(self):
        self.r['geometry_review']['cells'][0]['status']='UNRESOLVED';_,g,_=self.apply();self.assertEqual(g['trusted_export']['units'],[])
    def test_stale_structure_rejected(self):
        self.r['geometry_review']['before_structure_sha256']='stale'
        with self.assertRaises(ValueError):self.apply()
    def test_stale_snapshot_rejected(self):
        self.r['automatic_snapshot_hash']='stale'
        with self.assertRaises(ValueError):self.apply()
    def test_duplicate_cell_rejected(self):
        self.r['geometry_review']['cells'].append(deepcopy(self.r['geometry_review']['cells'][0]))
        with self.assertRaises(ValueError):self.apply()
    def test_missing_cell_rejected(self):
        self.r['geometry_review']['cells'].pop()
        with self.assertRaises(ValueError):self.apply()
    def test_invented_border_rejected(self):
        self.r['geometry_review']['x_lines'][1]=350;self.r['geometry_review']['bbox'][2]=350
        for c in self.r['geometry_review']['cells']:c['bbox'][2]=350
        with self.assertRaises(ValueError):self.apply()
    def test_forged_human_rejected(self):
        self.r['human_verified']=True
        with self.assertRaises(ValueError):self.apply()
    def test_duplicate_transaction_rejected(self):
        with self.assertRaises(ValueError):apply_recovery(self.doc,[self.r,self.r],'snapshot','config')
    def test_reproducible(self):self.assertEqual(canonical(self.apply()),canonical(self.apply()))
    def test_no_annotation_or_external_lookup(self):
        d,_,_=self.apply();self.assertEqual(d['source_hash'],self.doc['source_hash'])
    def test_unknown_math_remains_unresolved(self):
        d=fixture(self.tmp.name);b=d['pages'][0]['blocks'][0];b.update(content_type='formula',structured_payload={'selected_tree':None},verification_status='UNRESOLVED');r=record(d,b);r['after']=r'\unknown{x}'
        changed,g,_=apply_recovery(d,[r],'snapshot','config');self.assertIsNone(changed['pages'][0]['blocks'][0]['structured_payload']['selected_tree']);self.assertFalse(any(u['content_type']=='formula' for u in g['trusted_export']['units']))

class LabelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.doc=fixture(self.tmp.name);self.b=self.doc['pages'][0]['blocks'][0]
        self.b.update(content_type='figure',verification_status='UNRESOLVED',structured_payload={});self.r=record(self.doc,self.b);self.r.update(page=1,status='UNRESOLVED',after=self.b['selected_content'])
        self.r['graph']={'coordinate_space':'source_300dpi_pixels_xyxy','nodes':[{'id':'label','label':'Visible label','bbox':self.b['bbox']}],'edges':[]}
        self.r['label_reviews']=[{'node_id':'label','text':'Visible label','status':'VERIFIED','complete_visible_text':True}]
    def apply(self):return apply_recovery(self.doc,[self.r],'snapshot','config')
    def test_labels_export_without_claiming_figure(self):
        d,g,_=self.apply();self.assertTrue(any(u['content_type']=='figure_label' for u in g['trusted_export']['units']));self.assertFalse(any(u['content_type']=='figure' for u in g['trusted_export']['units']));self.assertEqual(d['pages'][0]['blocks'][0]['verification_status'],'UNRESOLVED')
    def test_native_ownership_is_transferred_once(self):
        d,_,_=self.apply();ids=[i for b in d['pages'][0]['blocks'] for i in b['source_word_ids']];self.assertEqual(len(ids),len(set(ids)));self.assertEqual(len(ids),2)
    def test_no_raw_mutation(self):self.assertEqual(self.apply()[0]['pages'][0]['raw_words'],self.doc['pages'][0]['raw_words'])
    def test_label_projection_matches_reviewed_text(self):
        d,_,_=self.apply();p=d['pages'][0];child=next(b for b in p['blocks'] if b['content_type']=='figure_label');words=[w for w in p['recognition_words'] if set(w['source_word_ids'])&set(child['source_word_ids'])];self.assertEqual([w['text'] for w in words],['Visible label']);self.assertTrue(all(p['word_risks'][i]['resolved_by_source_review'] for i in child['source_word_ids']))
    def test_unresolved_review_cannot_leave_safe_text_exported(self):
        d=fixture(self.tmp.name);b=d['pages'][0]['blocks'][0];r=record(d,b);r.update(page=1,status='UNRESOLVED',after=b['selected_content']);_,g,_=apply_recovery(d,[r],'snapshot','config');self.assertFalse(any(set(u['source_word_ids'])&set(b['source_word_ids']) for u in g['trusted_export']['units']))
    def test_incomplete_visible_text_rejected(self):
        self.r['label_reviews'][0]['complete_visible_text']=False
        with self.assertRaises(ValueError):self.apply()
    def test_node_text_mismatch_rejected(self):
        self.r['label_reviews'][0]['text']='Invented'
        with self.assertRaises(ValueError):self.apply()
    def test_whole_figure_approval_not_allowed_for_labels(self):
        self.r['status']='VERIFIED'
        with self.assertRaises(ValueError):self.apply()
    def test_overlapping_labels_rejected(self):
        self.r['label_reviews'].append(deepcopy(self.r['label_reviews'][0]))
        with self.assertRaises(ValueError):self.apply()
    def test_reproducible_label_ids(self):self.assertEqual(canonical(self.apply()),canonical(self.apply()))

class HierarchyTests(unittest.TestCase):
    def setUp(self):
        from recovery_corpus import validate_structure
        self.check=validate_structure;self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.doc=fixture(self.tmp.name);p=self.doc['pages'][0];snapshot=Path(self.tmp.name)/'snapshot.json';snapshot.write_text(json.dumps(self.doc),encoding='utf-8')
        self.node={'heading_id':'heading','page':1,'parent_id':'document','source_word_ids':p['blocks'][0]['source_word_ids'],'source_image':p['source_image'],'source_image_sha256':sha(p['source_image']),'snapshot':str(snapshot),'snapshot_sha256':sha(snapshot)};self.structure={'source_hash':self.doc['source_hash'],'human_verified':False,'nodes':[self.node]}
    def test_bound_hierarchy_valid(self):self.assertTrue(self.check(self.structure,self.doc['source_hash']))
    def test_wrong_document_rejected(self):
        with self.assertRaises(ValueError):self.check(self.structure,'wrong')
    def test_stale_source_rejected(self):
        self.node['source_image_sha256']='stale'
        with self.assertRaises(ValueError):self.check(self.structure,self.doc['source_hash'])
    def test_unknown_source_span_rejected(self):
        self.node['source_word_ids']=['invented']
        with self.assertRaises(ValueError):self.check(self.structure,self.doc['source_hash'])
    def test_cycle_rejected(self):
        self.node['parent_id']='heading'
        with self.assertRaises(ValueError):self.check(self.structure,self.doc['source_hash'])
    def test_duplicate_ids_rejected(self):
        self.structure['nodes'].append(deepcopy(self.node))
        with self.assertRaises(ValueError):self.check(self.structure,self.doc['source_hash'])

class CoverageAccountingTests(unittest.TestCase):
    def test_preserve_gate_image_only_accounting_and_row_members(self):
        from recovery_assessment import load_corpus
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'pages/page-0001';folder.mkdir(parents=True)
            def write(path,value):path.write_text(json.dumps(value),encoding='utf-8')
            write(root/'document.json',{'pages':[{'pdf_page':1,'blocks':'pages/page-0001/blocks.jsonl','units':'pages/page-0001/units.jsonl'}]})
            bs=[{'content_id':'cell','source_word_ids':['table-word']}];us=[{'unit_id':'graph','corpus_eligible':True,'content_type':'figure','source_word_ids':['image-word'],'block_ids':[]},{'unit_id':'label','corpus_eligible':True,'content_type':'figure_label','source_word_ids':['label-word'],'block_ids':[]},{'unit_id':'row','corpus_eligible':True,'content_type':'table_row','source_word_ids':[],'block_ids':['cell']},{'unit_id':'pending','corpus_eligible':False,'content_type':'formula','source_word_ids':['withheld-word'],'block_ids':[]}]
            (folder/'blocks.jsonl').write_text('\n'.join(json.dumps(b) for b in bs),encoding='utf-8');(folder/'units.jsonl').write_text('\n'.join(json.dumps(u) for u in us),encoding='utf-8');write(folder/'review.json',{'items':[],'bundles':[]})
            self.assertEqual(load_corpus(root)['accepted'],{'table-word','label-word'})

if __name__=='__main__':unittest.main()
