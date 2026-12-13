"""Evidence-bound projection regressions; synthetic source images only."""
import sys,tempfile,unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from test_integrity_gate import fixture,record
from ocr_pipeline.contracts import word_ids
from ocr_pipeline.fusion import fuse
from ocr_pipeline.review import apply_review
from ocr_pipeline.metrics import text_score
from ocr_pipeline.eligibility import validate_export
from review_validation import projection_limits

class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=fixture(self.tmp.name);page=base['pages'][0]
        self.raw=word_ids(page,[{'text':t,'bbox':[10+60*i,20,50+60*i,40],'confidence':99,'line':[1,1,1]} for i,t in enumerate(['Lead','Wrong','Tail'])])
        self.doc=fuse(page,self.raw,self.raw,deepcopy(page['components']),{},line_alerts=[])
        self.block=self.doc['pages'][0]['blocks'][0];self.rec=record(self.doc,self.block)
        self.rec['after']='Lead Corrected Tail'
    def apply(self,rec=None):return apply_review(self.doc,[rec or self.rec],'snapshot','config')
    def refs(self,text,box):
        return {1:{'width':400,'height':300,'annotations':[{'annotation_id':'synthetic','content_type':'technical','verification_status':'verified','cer_wer_eligible':True,'bbox':[box[0]*2.5,box[1]*1000/300,box[2]*2.5,box[3]*1000/300],'reference':{'text':text}}]}}
    def aligned(self,spans):
        r=deepcopy(self.rec);r['source_alignment']={'verification_status':'SOURCE_IMAGE_REVIEWED_BY_ASSISTANT','spans':[{'source_word_ids':[self.raw[i]['word_id'] for i in ids],'text':text} for ids,text in spans]};r['after']=' '.join(text for ids,text in spans);return r
    def test_subregion_zero_edits(self):
        changed,_,_=self.apply();score=text_score({1:changed['pages'][0]['recognition_words']},self.refs('Corrected',[60,18,120,42]))
        self.assertEqual(score['records'][0]['prediction'],'Corrected');self.assertEqual(score['records'][0]['character_edits'],0)
    def test_exact_two_word_blocker(self):
        self.doc['pages'][0]['raw_words']=self.raw[:2];self.doc['pages'][0]['recognition_words']=self.doc['pages'][0]['recognition_words'][:2]
        self.doc['raw_word_count']=2;self.block['source_word_ids']=self.block['source_word_ids'][:2];self.block['selected_content']='Lead Wrong';self.block['bbox']=[10,20,110,40]
        self.block['source_references'][0]['word_ids']=self.block['source_word_ids'];self.rec=record(self.doc,self.block);self.rec['after']='Lead Corrected'
        changed,_,_=self.apply();r=text_score({1:changed['pages'][0]['recognition_words']},self.refs('Corrected',[60,18,120,42]))['records'][0]
        self.assertEqual((r['prediction'],r['character_edits']),('Corrected',0))
    def test_unchanged_prefix_suffix_and_geometry(self):
        changed,_,_=self.apply();words=changed['pages'][0]['recognition_words']
        self.assertEqual([w['text'] for w in words],['Lead','Corrected','Tail'])
        self.assertEqual([w['bbox'] for w in words],[w['bbox'] for w in self.raw])
        self.assertEqual([w['word_id'] for w in words],[w['word_id'] for w in self.raw])
    def test_multiple_word_substitution(self):
        r=self.rec|{'after':'Head Corrected Tail'};changed,_,_=self.apply(r)
        self.assertEqual([w['text'] for w in changed['pages'][0]['recognition_words']],['Head','Corrected','Tail'])
    def test_full_block_scoring_and_complete_export(self):
        changed,g,_=self.apply();validate_export(g)
        score=text_score({1:changed['pages'][0]['recognition_words']},self.refs('Lead Corrected Tail',[0,0,200,60]))
        self.assertEqual(score['CER'],0);self.assertEqual(g['trusted_export']['units'][0]['selected_content'],'Lead Corrected Tail')
    def test_explicit_split_uses_source_span(self):
        r=self.aligned([([0],'Lead'),([1],'Corrected Again'),([2],'Tail')]);changed,_,_=self.apply(r)
        words=changed['pages'][0]['recognition_words'];self.assertEqual(len(words),3)
        self.assertEqual(words[1]['bbox'],self.raw[1]['bbox']);self.assertEqual(words[1]['projection_scope'],'explicit_source_span')
    def test_explicit_merge_uses_union_only(self):
        changed,g,_=self.apply(self.aligned([([0],'Lead'),([1,2],'CorrectedTail')]))
        words=changed['pages'][0]['recognition_words'];self.assertEqual(words[1]['bbox'],[70,20,170,40]);validate_export(g)
    def test_variable_tokens_without_alignment_fall_back(self):
        changed,_,_=self.apply(self.rec|{'after':'Lead Corrected Again Tail'})
        w=changed['pages'][0]['recognition_words'];self.assertEqual(len(w),1);self.assertEqual(w[0]['bbox'],self.block['bbox'])
        self.assertEqual(w[0]['subregion_scoring'],'LIMITED')
    def test_explicit_ambiguous_mode_no_invented_geometry(self):
        changed,_,_=self.apply(self.rec|{'alignment_mode':'complete_unit'})
        self.assertEqual(changed['pages'][0]['recognition_words'][0]['bbox'],self.block['bbox'])
        self.assertTrue(projection_limits([changed],self.refs('Corrected',[60,18,120,42])))
    def test_equal_counts_but_shifted_word_boundary_are_ambiguous(self):
        for collection in [self.doc['pages'][0]['raw_words'],self.doc['pages'][0]['recognition_words']]:
            collection[0]['text']='New';collection[1]['text']='YorkCity'
        self.block['selected_content']='New YorkCity Tail'
        r=record(self.doc,self.block);r['after']='NewYork City Tail'
        changed,_,_=self.apply(r)
        self.assertEqual(changed['pages'][0]['recognition_words'][0]['projection_scope'],'complete_source_unit')
    def test_alignment_coverage_gap_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.aligned([([0],'Lead'),([2],'Tail')]))
    def test_alignment_duplicate_source_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.aligned([([0],'Lead'),([1],'Corrected'),([1,2],'Tail')]))
    def test_alignment_order_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.aligned([([1],'Corrected'),([0],'Lead'),([2],'Tail')]))
    def test_alignment_text_mismatch_rejected(self):
        r=self.aligned([([0],'Lead'),([1],'Corrected'),([2],'Tail')]);r['after']='Other complete content'
        with self.assertRaises(ValueError):self.apply(r)
    def test_alignment_invented_bbox_rejected(self):
        r=self.aligned([([0],'Lead'),([1],'Corrected'),([2],'Tail')]);r['source_alignment']['spans'][1]['bbox']=[0,0,1,1]
        with self.assertRaises(ValueError):self.apply(r)
    def test_alignment_without_review_attestation_rejected(self):
        r=self.aligned([([0],'Lead'),([1],'Corrected'),([2],'Tail')]);r['source_alignment']['verification_status']='UNVERIFIED'
        with self.assertRaises(ValueError):self.apply(r)
    def test_raw_and_exclusive_source_ownership(self):
        changed,g,_=self.apply();self.assertEqual(changed['pages'][0]['raw_words'],self.raw)
        self.assertEqual(changed['pages'][0]['blocks'][0]['source_word_ids'],self.block['source_word_ids']);validate_export(g)
        self.assertEqual(self.doc['pages'][0]['recognition_words'][1]['text'],'Wrong')
    def test_stale_and_conflicting_review_rejected(self):
        with self.assertRaises(ValueError):apply_review(self.doc,[self.rec],'other','config')
        with self.assertRaises(ValueError):apply_review(self.doc,[self.rec,self.rec|{'after':'Other'}],'snapshot','config')
    def test_invalid_evidence_rejected(self):
        r=deepcopy(self.rec);r['evidence']['source_image_sha256']='invalid'
        with self.assertRaises(ValueError):self.apply(r)
    def test_forged_human_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.rec|{'human_verified':True})
    def test_caption_projection_uses_same_word_geometry(self):
        self.block.update(content_type='caption',risk_priority='P1');changed,g,_=self.apply()
        self.assertEqual(changed['pages'][0]['recognition_words'][1]['bbox'],self.raw[1]['bbox']);validate_export(g)

if __name__=='__main__':unittest.main()
