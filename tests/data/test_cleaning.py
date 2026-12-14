"""Synthetic normalization, provenance, grouping and canonical corpus invariants."""
import sys,tempfile,unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from test_integrity_gate import fixture,record
from ocr_pipeline.gate import gate
from ocr_pipeline.storage import canonical
from corpus_cleaning import normalize,bundle,clean_page,analyze,heading_candidates
from cleaning import hierarchy,summarize

class CleaningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.doc=fixture(self.tmp.name);self.g=gate(self.doc)
    def clean(self,doc=None,g=None,records=()):return clean_page(doc or self.doc,g or self.g,'config','snapshot',records,['Ethernet'])
    def test_unicode_and_whitespace(self):self.assertEqual(normalize('  a\u0301\n\t b  ')[0],'á b')
    def test_idempotent(self):
        x=normalize('  a\n b')[0];self.assertEqual(normalize(x)[0],x)
    def test_technical_symbols_preserved(self):
        x='RS-485  12.5 µA ≤ 10 Ω x_i^2';self.assertEqual(normalize(x)[0],'RS-485 12.5 µA ≤ 10 Ω x_i^2')
    def test_opaque_controls_not_guessed(self):
        x,flags=normalize('RS\u200b485');self.assertIn('\u200b',x);self.assertTrue(flags)
    def test_hyphenation_not_guessed(self):self.assertEqual(normalize('inter-\nnet')[0],'inter- net')
    def test_raw_immutable_and_unique_spans(self):
        before=canonical(self.doc);r=self.clean();self.assertEqual(canonical(self.doc),before);ids=[i for b in r['blocks'] for i in b['source_word_ids']];self.assertEqual(len(ids),len(set(ids)));self.assertTrue(r['raw_preserved'])
    def test_deterministic(self):self.assertEqual(canonical(self.clean()),canonical(self.clean()))
    def test_unresolved_not_eligible(self):
        d=deepcopy(self.doc);d['pages'][0]['word_risks'][d['pages'][0]['raw_words'][0]['word_id']].update(severity='P0',reasons=['critical_numeric_symbol_risk'])
        g=gate(d);r=self.clean(d,g);self.assertFalse(r['units'][0]['corpus_eligible'])
    def test_rejected_content_not_eligible(self):
        d=deepcopy(self.doc);d['pages'][0]['blocks'][0]['review_decision']='REJECTED';r=self.clean(d,gate(d));self.assertFalse(r['units'][0]['corpus_eligible'])
    def test_dictionary_never_rewrites_protocol(self):
        r=self.clean();self.assertEqual([b['text'] for b in r['blocks']],['Safe.','Unsafe.'])
    def test_source_review_valid_and_provenance(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);clean=self.clean(records=[r]);self.assertEqual(clean['corrections'],1);self.assertTrue(clean['raw_preserved']);self.assertEqual(clean['transformations'][-1]['kind'],'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT')
    def test_stale_review_rejected(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r['config_hash']='old'
        with self.assertRaises(ValueError):self.clean(records=[r])
    def test_unresolved_disposition_not_counted_as_correction(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r.update(status='UNRESOLVED',after=r['before'])
        cleaned=self.clean(records=[r]);self.assertEqual(cleaned['corrections'],0);self.assertEqual(cleaned['transformations'][-1]['kind'],'REVIEW_DISPOSITION')
    def test_forged_human_rejected(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r['human_verified']=True
        with self.assertRaises(ValueError):self.clean(records=[r])
    def test_semantic_bundle_does_not_release(self):
        blocks={'a':{'block_id':'a','content_type':'text'},'b':{'block_id':'b','content_type':'text'}}
        items=[{'item_id':i,'block_id':i,'semantic_unit_ids':['shared'],'severity':'P0'} for i in ['a','b']];result=bundle(items,blocks)
        self.assertEqual(len(result),1);self.assertFalse(result[0]['eligibility_changed']);self.assertEqual(len(result[0]['item_ids']),2)
    def test_table_children_bundle_preserves_members(self):
        blocks={i:{'block_id':i,'content_type':'table_cell','parent_id':'table'} for i in ['a','b']}
        result=bundle([{'item_id':i,'block_id':i,'severity':'P0'} for i in blocks],blocks);self.assertEqual(result[0]['block_ids'],['a','b'])
    def test_heading_hierarchy_no_reference_input(self):
        a={'headings':[{'heading_id':'a','role':'chapter','level':1,'number':'1','text':'Chapter','bbox':[0,0,100,10]},{'heading_id':'b','role':'section','level':2,'text':'Section','bbox':[0,20,100,30]}],'native_words':2,'accepted_export_words':2,'review_items':[]}
        tree=hierarchy([a]);self.assertEqual(tree['nodes'][1]['parent_id'],'a');self.assertTrue(tree['verification'].startswith('INFERRED'))
    def test_missing_heading_parent_flagged(self):
        a={'headings':[{'heading_id':'x','role':'section','level':3,'text':'x','bbox':[0,0,100,10]}],'native_words':0,'accepted_export_words':0,'review_items':[]};self.assertTrue(hierarchy([a])['warnings'])
    def test_noise_classification_does_not_delete(self):
        r=clean_page(self.doc,self.g,'config','snapshot',noise=['Safe.']);self.assertEqual(r['blocks'][0]['classification'],'repeated_margin_candidate');self.assertTrue(r['units'][0]['corpus_eligible'])
    def test_unknown_math_not_reconstructed(self):
        self.doc['pages'][0]['blocks'][0].update(content_type='formula',structured_payload={'selected_tree':None,'selected_latex':'x ?'},risk_priority='P0',verification_status='UNRESOLVED')
        g=gate(self.doc);r=self.clean(self.doc,g);self.assertFalse(next(u for u in r['units'] if u['content_type']=='formula')['corpus_eligible'])
    def test_native_large_chapter_without_layout(self):
        page=deepcopy(self.doc['pages'][0]);page['recognition_words']=[{'text':'Chương 4: Title','bbox':[10,20,350,80],'line':[1,1,1],'native_index':0,'source_word_ids':['title']}]+[{'text':'body','bbox':[10,100+i*10,60,106+i*10],'line':[2,1,i],'native_index':i+1,'source_word_ids':['b'+str(i)]} for i in range(10)]
        self.assertEqual(heading_candidates(page)[0]['number'],'4')
    def test_repeated_small_chapter_header_not_promoted(self):
        page=deepcopy(self.doc['pages'][0]);page['recognition_words'][0]['text']='Chương 4: header'
        self.assertFalse(heading_candidates(page))
    def test_chapter_listing_in_front_matter_not_active_chapter(self):
        a={'headings':[{'heading_id':'toc','role':'chapter','level':1,'number':'5','text':'Chapter 5','bbox':[0,0,100,10]}],'native_words':10,'accepted_export_words':8,'review_items':[]}
        result=hierarchy([a]);self.assertEqual(a['chapter_candidate'],'unassigned');self.assertEqual(result['nodes'][0]['role'],'chapter_listing_candidate')

if __name__=='__main__':unittest.main()
