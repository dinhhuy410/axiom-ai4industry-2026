"""Targeted source-signal, caption severity and independent reading-group regressions."""
import sys,unittest,tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from test_integrity_gate import fixture,record
from ocr_pipeline.risk import risk_for_word
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from ocr_pipeline.review import apply_review
from ocr_pipeline.eligibility import validate_export
from ocr_pipeline.detector import detect
from ocr_pipeline.runner import selective
from ocr_pipeline.storage import Store
from reading_groups import prediction_groups,score_grouped_order

def word(text='truyén',index=0):
    return {'word_id':'w'+str(index),'native_index':index,'text':text,'confidence':99,'bbox':[10,20+index*50,180,40+index*50],'line':[index+1,1,1]}

class SignalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.original=fixture(self.tmp.name);self.page=self.original['pages'][0]
    def build(self,raw,fast=None,components=None,terms=(),alerts=None):
        return fuse(self.page,raw,deepcopy(raw) if fast is None else fast,
            deepcopy(self.page['components']) if components is None else components,{},terms,alerts)
    def test_consensus_dictionary_diacritic(self):
        w=word();r=risk_for_word(w,[w],w['text'],['truyền'])
        self.assertEqual(r['severity'],'P1');self.assertIn('independent_dictionary_diacritic_risk',r['reasons'])
    def test_consensus_line_detector_routes_to_unit(self):
        raw=[word()];d=self.build(raw);g=gate(d)
        self.assertTrue(d['pages'][0]['line_alerts']);self.assertFalse(g['trusted_export']['units'])
        self.assertTrue(g['review_queue']['items'][0]['signal_provenance'])
    def test_alert_after_crop_budget_not_lost(self):
        raw=[word('truyén',i) for i in range(8)];flags=detect(raw,raw,400,800)
        page=deepcopy(self.page);page['height']=800
        d=fuse(page,raw,raw,deepcopy(page['components']),{'selective_limit':1},(),flags)
        g=gate(d);self.assertEqual(len(d['pages'][0]['line_alerts']),8)
        self.assertTrue(any('w7' in a['source_word_ids'] for a in g['review_queue']['items']))
    def test_selective_crop_budget_preserves_complete_detector_output(self):
        raw=[word('truyén',i) for i in range(8)];page=deepcopy(self.page);page['height']=800
        with patch('ocr_pipeline.runner.crop',return_value={'image':'synthetic','bbox':[0,0,10,10]}),patch('ocr_pipeline.runner.run_ocr',return_value={'raw_text':'candidate','words':[],'status':'SUCCESS'}) as mocked:
            selected=selective(page,raw,raw,[],Store(Path(self.tmp.name)/'selective'),{'selective_limit':1})
        self.assertEqual(mocked.call_count,1);self.assertEqual(len(selected['candidates']),1)
        self.assertEqual(len(selected['flags']),8)
        d=fuse(page,raw,raw,deepcopy(page['components']),{},(),selected['flags'])
        self.assertTrue(any('w7' in q['source_word_ids'] for q in gate(d)['review_queue']['items']))
    def test_heading_disagreement(self):
        w=word('la');r=risk_for_word(w,[w|{'text':'là'}],'heading',(),role='heading')
        self.assertEqual(r['severity'],'P1')
    def test_heading_layout_context_reaches_gate(self):
        raw=[word('la')];components=deepcopy(self.page['components'])
        components['layout']['items']=[{'label':'paragraph_title','bbox':[0,10,200,45],'region_id':'title'}]
        d=self.build(raw,[word('là')],components);self.assertFalse(gate(d)['trusted_export']['units'])
    def test_valid_heading_casing_and_acronyms(self):
        for token in ['Cơ','sở','CƠ','SỞ','CANopen','PROFIBUS','PLC','RS-485','Mạng']:
            w=word(token);self.assertIsNone(risk_for_word(w,[w],token,['mạng','truyền'],role='heading')['severity'])
    def test_correct_term_no_unfounded_quarantine(self):
        for token in ['truyền','CANopen','Ethernet']:
            d=self.build([word(token)],terms=['truyền','CANopen','Ethernet'])
            self.assertEqual(len(gate(d)['trusted_export']['units']),1)
    def test_unrelated_unknown_word_stays_safe(self):
        self.assertIsNone(risk_for_word(word('xylophone'),[], 'xylophone',['truyền'])['severity'])
    def test_edit_distance_only_is_not_sufficient_evidence(self):
        for token in ['thường','tuần','PROFIBUS-DP','Ethernet/IP']:
            d=self.build([word(token)]);g=gate(d)
            self.assertEqual(len(g['trusted_export']['units']),1,token)
            self.assertTrue(g['review_queue']['line_signals'],token)
    def test_weak_p2_not_blanket_quarantined(self):
        d=self.build([word('Safe')],[word('Sane')],alerts=[])
        self.assertEqual(len(gate(d)['trusted_export']['units']),1)
    def caption(self,raw,fast):
        components=deepcopy(self.page['components'])
        components['figures']['items']=[{'candidate_id':'fig','bbox':[200,150,390,250],
            'caption':{'bbox':[0,10,190,45],'text':raw[0]['text']}}]
        return self.build(raw,fast,components,alerts=[])
    def test_caption_numeric_p0_provenance(self):
        d=self.caption([word('2.9.')],[word('29:')]);g=gate(d)
        b=next(b for b in d['pages'][0]['blocks'] if b['content_type']=='caption')
        self.assertEqual(b['risk_priority'],'P0')
        q=next(q for q in g['review_queue']['items'] if q['block_id']==b['block_id'])
        self.assertEqual(q['severity'],'P0');self.assertEqual(q['atomic_risks'][0]['word_id'],'w0')
    def test_caption_association_only_remains_p1(self):
        d=self.caption([word('Caption')],[word('Caption')]);g=gate(d)
        b=next(b for b in d['pages'][0]['blocks'] if b['content_type']=='caption')
        q=next(q for q in g['review_queue']['items'] if q['block_id']==b['block_id'])
        self.assertEqual(q['severity'],'P1');self.assertEqual(q['atomic_risks'],[])
        self.assertNotIn(b['block_id'],[i for u in g['trusted_export']['units'] for i in u['block_ids']])
    def test_unmapped_alert_retained(self):
        a={'id':'absent','bbox':[200,10,300,40],'word_indices':[],'reasons':['possible_omitted_heading']}
        g=gate(self.build([word('Safe')],alerts=[a]))
        self.assertEqual(g['review_queue']['unmapped_line_alerts'][0]['id'],'absent')
    def test_raw_ownership_canonical_preserved(self):
        raw=[word()];d=self.build(raw);g=gate(d);validate_export(g)
        self.assertEqual(d['pages'][0]['raw_words'],raw)
        self.assertEqual([i for b in d['pages'][0]['blocks'] for i in b['source_word_ids']],['w0'])
    def test_review_binding_conflict_stale_and_raw(self):
        b=self.original['pages'][0]['blocks'][0];r=record(self.original,b)
        reviewed,g,_=apply_review(self.original,[r],'snapshot','config')
        validate_export(g);self.assertEqual(reviewed['pages'][0]['raw_words'],self.original['pages'][0]['raw_words'])
        with self.assertRaises(ValueError):apply_review(self.original,[r],'different_snapshot','config')
        with self.assertRaises(ValueError):apply_review(self.original,[r,r|{'after':'conflicting'}],'snapshot','config')
        with self.assertRaises(ValueError):apply_review(self.original,[r|{'human_verified':True}],'snapshot','config')

def order_fixture():
    boxes=[[0,0,100,10],[0,20,40,40],[0,40,40,60],[60,20,100,40],[60,40,100,60],[90,90,100,100]]
    natives=[1,2,2,3,3,4]
    words=[{'word_id':str(i),'source_word_ids':[str(i)],'bbox':box,'line':[n,1,i+1]} for i,(box,n) in enumerate(zip(boxes,natives))]
    blocks=[{'block_id':'b'+str(i),'bbox':box,'reading_order':i,'source_word_ids':[str(i)]} for i,box in enumerate(boxes)]
    page={'page_number':1,'recognition_words':words,'blocks':blocks}
    regions=[{'region_id':name,'bbox':[v*10 for v in box]} for name,box in [('title',boxes[0]),('left',[0,20,40,60]),('right',[60,20,100,60]),('folio',boxes[-1])]]
    refs={1:{'width':100,'height':100,'annotations':[{'annotation_id':'layout','verification_status':'verified','content_type':'layout','reference':{'regions':regions,'reading_order':['title','left','right']}}]}}
    return page,refs

class ReadingTests(unittest.TestCase):
    def test_fragmented_lines_column_groups_spanning_title_and_folio(self):
        p,r=order_fixture();g=prediction_groups(p);self.assertEqual(len(g),4)
        result=score_grouped_order([p],r);self.assertEqual((result['correct'],result['total']),(3,3))
        self.assertEqual(result['records'][0]['matched_regions'],4)
    def test_true_reversed_columns_detected(self):
        p,r=order_fixture()
        for b,order in zip(p['blocks'],[0,3,4,1,2,5]):b['reading_order']=order
        result=score_grouped_order([p],r)['records'][0]
        self.assertEqual(result['inverted_pairs'],[['left','right']]);self.assertEqual(result['correct'],2)
    def test_reference_cannot_change_prediction_groups(self):
        p,r=order_fixture();before=deepcopy(prediction_groups(p));r[1]['annotations'][0]['reference']['regions']=[]
        self.assertEqual(score_grouped_order([p],r)['records'][0]['groups'],before)
    def test_unmatched_reported_without_lowering_threshold(self):
        p,r=order_fixture();r[1]['annotations'][0]['reference']['regions'][2]['bbox']=[450,700,550,800]
        result=score_grouped_order([p],r)['records'][0]
        self.assertEqual(len(result['unmatched_pairs']),2);self.assertEqual(result['inverted_pairs'],[])
    def test_interleaving_is_not_correct_order(self):
        p,r=order_fixture()
        for b,order in zip(p['blocks'],[0,1,3,2,4,5]):b['reading_order']=order
        result=score_grouped_order([p],r)['records'][0]
        self.assertEqual(result['interleaved_pairs'],[['left','right']])

if __name__=='__main__':unittest.main()
