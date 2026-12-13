"""Synthetic orchestration contracts; no candidate freeze, OCR or historical review application."""
import json,sys,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from test_integrity_gate import fixture,record
from ocr_pipeline.storage import sha,canonical,read_json
from ocr_pipeline.contracts import word_ids
from ocr_pipeline.fusion import fuse
from ocr_pipeline.gate import gate
from production_metrics import score_views
from validation import save,fast_resources,verify_candidate,MODULE_ROOT
from validation_regression import expected_groups,count_actual,receipt_passes
from validation_regression import run as run_regression
import review_validation as reviewed

class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        quiet=patch('builtins.print');quiet.start();self.addCleanup(quiet.stop)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.folder=self.root/'run/pages/page-0001/attempt-0001';self.folder.mkdir(parents=True)
        base=fixture(self.folder);config={'access_policy':{}};page=base['pages'][0];page['config_hash']=canonical(config)
        source=self.root/'synthetic.pdf';source.write_bytes(b'synthetic source identity')
        page.update(source_pdf=str(source),source_hash=sha(source))
        raw=word_ids(page,[{'text':'Lead','bbox':[10,20,50,40],'confidence':99,'line':[1,1,1]}, {'text':'Wrong','bbox':[70,20,110,40],'confidence':99,'line':[1,1,1]}])
        self.doc=fuse(page,raw,raw,deepcopy(page['components']),{},line_alerts=[]);self.gate=gate(self.doc)
        self.snapshot=self.folder/'automatic_before_gate.json';save(self.snapshot,self.doc);save(self.folder/'automatic_after_gate.json',self.gate)
        save(self.root/'candidate/resolved_config.json',config)
        self.candidate={'source_pdf':str(source),'source_pdf_sha256':sha(source),'pages':[1],'files':{str(source):sha(source)},'config_sha256':sha(self.root/'candidate/resolved_config.json')}
        save(self.root/'candidate/manifest.json',self.candidate)
        files={str(p):sha(p) for p in self.folder.iterdir() if p.is_file()}
        save(self.root/'prediction_seal.json',{'candidate_sha256':sha(self.root/'candidate/manifest.json'),'files':files})
        self.mock=patch('review_validation.run_manifest',return_value={'results':[{'page_number':1,'artifact_directory':str(self.folder)}]});self.mock.start();self.addCleanup(self.mock.stop)
        self.out=self.root/'assistant_review';self.records=self.root/'new_records.json'
    def make_record(self):
        r=record(self.doc,self.doc['pages'][0]['blocks'][0]);r.update(after='Lead Corrected',page=1,config_hash=canonical({'access_policy':{}}),automatic_snapshot_hash=sha(self.snapshot))
        return r
    def apply(self,records=None):
        reviewed.make_lock(self.root);save(self.records,records or [self.make_record()]);reviewed.apply(self.root,self.out,self.records)
    def test_lock_matches_existing_review_runner_schema(self):
        reviewed.make_lock(self.root);lock=read_json(self.root/'review_lock.json')
        relative=str(self.snapshot.relative_to((self.root/'review_lock.json').parent))
        self.assertEqual(lock['files'][relative],sha(self.snapshot));self.assertEqual(lock['config_hash'],canonical({'access_policy':{}}))
    def test_lock_rejects_missing_snapshot(self):
        self.snapshot.unlink()
        with self.assertRaises((ValueError,FileNotFoundError)):reviewed.make_lock(self.root)
    def test_lock_rejects_changed_source_image(self):
        Path(self.doc['pages'][0]['source_image']).write_bytes(b'tampered')
        with self.assertRaises(ValueError):reviewed.make_lock(self.root)
    def test_lock_rejects_changed_configuration(self):
        (self.root/'candidate/resolved_config.json').write_text('{}')
        with self.assertRaises(ValueError):reviewed.make_lock(self.root)
    def test_lock_cannot_overwrite(self):
        reviewed.make_lock(self.root)
        with self.assertRaises(FileExistsError):reviewed.make_lock(self.root)
    def test_stale_review_lock_rejected(self):
        reviewed.make_lock(self.root);p=self.root/'review_lock.json';lock=read_json(p);lock['config_hash']='stale';p.write_text(json.dumps(lock))
        with self.assertRaises(ValueError):reviewed.checked_lock(self.root)
    def test_separate_review_keeps_automatic_snapshot(self):
        original=sha(self.snapshot);self.apply();reviewed.verify_review(self.root,self.out)
        self.assertEqual(sha(self.snapshot),original);self.assertTrue((self.out/'review_prediction_seal.json').exists())
    def test_historical_snapshot_binding_rejected(self):
        reviewed.make_lock(self.root);r=self.make_record();r['automatic_snapshot_hash']='historical';save(self.records,[r])
        with self.assertRaises(ValueError):reviewed.apply(self.root,self.out,self.records)
        self.assertFalse(self.out.exists())
    def test_reviewed_integrity_geometry_ownership_projection(self):
        self.apply();reviewed.integrity(self.root,self.out)
        self.assertEqual(read_json(self.out/'actual_integrity.json')['source_preservation'],1.0)
    def test_reviewed_output_tamper_rejected(self):
        self.apply();(self.out/'pages/page-0001/source_reviewed_before_gate.json').write_text('{}')
        with self.assertRaises(ValueError):reviewed.verify_review(self.root,self.out)
    def test_review_input_tamper_rejected(self):
        self.apply();self.records.write_text('[]')
        with self.assertRaises(ValueError):reviewed.verify_review(self.root,self.out)
    def test_fast_resource_hashes_and_verification(self):
        folder=self.root/'fast';folder.mkdir()
        for name in ['eng','vie']:(folder/(name+'.traineddata')).write_bytes(name.encode())
        hashes=fast_resources({'tessdata_fast':str(folder)});self.assertEqual(len(hashes),2)
        self.candidate['files'].update(hashes);(self.root/'candidate/manifest.json').write_text(json.dumps(self.candidate));verify_candidate(self.root)
        (folder/'vie.traineddata').write_bytes(b'changed')
        with self.assertRaises(ValueError):verify_candidate(self.root)
    def test_missing_fast_resource_rejected(self):
        with self.assertRaises(FileNotFoundError):fast_resources({'tessdata_fast':str(self.root/'absent')})
    def test_regression_groups_preserve_existing_populations(self):
        expected=expected_groups(MODULE_ROOT);self.assertEqual(list(expected.values())[:3],[80,13,21]);self.assertGreater(sum(expected.values()),114)
    def test_regression_receipt_needs_actual_complete_groups(self):
        expected=expected_groups(MODULE_ROOT)
        groups=[{'name':name,'actual_checks':n,'exit_code':0} for name,n in expected.items()]
        receipt={'schema':'measured_regression_v2','expected_groups':expected,'groups':groups,'actual_checks':sum(expected.values()),'exit_code':0}
        self.assertTrue(receipt_passes(receipt,expected));receipt['groups'][-1]['exit_code']=2;self.assertFalse(receipt_passes(receipt,expected))
        self.assertFalse(receipt_passes({'actual_checks':114,'exit_code':0,'user_confirmed':True},expected))
    def test_actual_unittest_count_parsing(self):self.assertEqual(count_actual('Ran 13 tests in 0.1s\nOK\nRan 21 tests in 0.2s\nOK'),34)
    def test_reviewed_metrics_keep_automatic_detector_population(self):
        self.apply();newdoc=read_json(self.out/'pages/page-0001/source_reviewed_before_gate.json');newgate=read_json(self.out/'pages/page-0001/source_reviewed_after_gate.json')
        refs={1:{'width':400,'height':300,'annotations':[{'annotation_id':'synthetic','content_type':'technical','verification_status':'verified','cer_wer_eligible':True,'bbox':[0,0,1000,1000],'reference':{'text':'Lead Corrected'}}]}}
        auto=score_views([self.doc],[self.gate],refs);after=score_views([newdoc],[newgate],refs);combined=reviewed.combine_metrics(auto,after,[])
        self.assertEqual(combined['detector'],auto['detector']);self.assertEqual(combined['critical_annotated_errors'],auto['critical_annotated_errors'])
        self.assertEqual(combined['critical_false_negatives'],auto['critical_false_negatives']);self.assertEqual(combined['reviewed_output']['known_critical_false_acceptance'],[])
        self.assertTrue(auto['known_critical_false_acceptance'])
    def test_ambiguous_projection_not_published_as_exact(self):
        refs={1:{'width':400,'height':300,'annotations':[{'annotation_id':'synthetic','content_type':'technical','verification_status':'verified','cer_wer_eligible':True,'bbox':[0,0,1000,1000],'reference':{'text':'Lead Wrong'}}]}}
        auto=score_views([self.doc],[self.gate],refs);combined=reviewed.combine_metrics(auto,auto,[{'annotation_id':'synthetic'}])
        view=combined['views']['assistant_source_reviewed_after_gate'];self.assertIsNone(view['text']['CER']);self.assertFalse(view['text']['records'][0]['exact'])
        self.assertEqual(view['text']['reference_characters'],auto['views']['automatic_before_gate']['text']['reference_characters'])
    def test_readiness_separate_from_automatic_no_authorization(self):
        self.apply();reviewed.integrity(self.root,self.out)
        save(self.root/'regression_receipt.json',{'actual_checks':80,'exit_code':0});save(self.root/'resume_verification.json',{'all_twenty_resumed':True});save(self.root/'readiness.json',{'status':'NO_GO'})
        save(self.out/'evaluation/metrics.json',{'reviewed_output':{'known_critical_false_acceptance':[],'exported_critical_accuracy_unknown':[],'projection_limits':[],'coverage':{},'review':{},'safe_content_false_rejection':[]},'reading_order_blocks':[],'reading_order_grouped_v1':{},'native_reading_order_historical_definition':None})
        save(self.out/'evaluation/receipt.json',{'files':{str(self.out/'evaluation/metrics.json'):sha(self.out/'evaluation/metrics.json'),str(self.out/'actual_integrity.json'):sha(self.out/'actual_integrity.json')},'review_seal_sha256':sha(self.out/'review_prediction_seal.json')})
        reviewed.report(self.root,self.out);report=read_json(self.out/'readiness.json')
        self.assertEqual(report['status'],'CONDITIONAL_GO');self.assertEqual(report['automatic_readiness']['status'],'NO_GO');self.assertFalse(report['automatic_full_extraction_authorized'])
    def test_candidate_mismatch_does_not_create_lock(self):
        self.candidate['source_pdf_sha256']='different';(self.root/'candidate/manifest.json').write_text(json.dumps(self.candidate))
        with self.assertRaises(ValueError):reviewed.make_lock(self.root)
        self.assertFalse((self.root/'review_lock.json').exists())
    def test_measured_regression_runner_records_all_subprocesses(self):
        expected=expected_groups(MODULE_ROOT)
        def completed(command,**kwargs):
            if 'tests' in command:
                for name,count in [('test_pipeline',20),('test_review_contract',6),('test_integration_edges',8),('test_geometry',2)]:
                    save(self.root/'regression/cli'/name/'report.json',{'status':'PASS','checks':{str(i):True for i in range(count)}})
                count=44
            else:count=expected[Path(command[-1]).name]
            return type('Result',(),{'stdout':'','stderr':f'Ran {count} tests in 0.01s\nOK','returncode':0})()
        with patch('validation_regression.subprocess.run',side_effect=completed):run_regression(self.root,MODULE_ROOT,save)
        receipt=read_json(self.root/'regression_receipt.json');self.assertTrue(receipt_passes(receipt,expected))
        self.assertEqual(len(list((self.root/'regression').glob('*.log'))),5)
    def test_regression_runner_never_converts_failure_to_pass(self):
        result=type('Result',(),{'stdout':'','stderr':'Ran 1 test in 0.01s\nFAILED','returncode':1})()
        with patch('validation_regression.subprocess.run',return_value=result):
            with self.assertRaises(ValueError):run_regression(self.root,MODULE_ROOT,save)
        self.assertNotEqual(read_json(self.root/'regression_receipt.json')['exit_code'],0)
    def test_reviewed_evaluation_after_own_seal_only(self):
        dataset=self.root/'synthetic_dataset';annotations=dataset/'annotations/one.json'
        refs={1:{'width':400,'height':300,'annotations':[{'annotation_id':'synthetic','content_type':'technical','verification_status':'verified','cer_wer_eligible':True,'bbox':[0,0,1000,1000],'reference':{'text':'Lead Corrected'}}]}}
        save(annotations,{'annotations':refs[1]['annotations']})
        save(dataset/'dataset_manifest.json',{'pages':[{'split':'development','pdf_page_1based':1,'annotation_file':'annotations/one.json','width':400,'height':300}]})
        self.candidate.update(dataset_root=str(dataset),reference_hashes_opaque={str(annotations):sha(annotations)})
        (self.root/'candidate/manifest.json').write_text(json.dumps(self.candidate))
        seal=read_json(self.root/'prediction_seal.json');seal['candidate_sha256']=sha(self.root/'candidate/manifest.json');(self.root/'prediction_seal.json').write_text(json.dumps(seal))
        auto=score_views([self.doc],[self.gate],refs);save(self.root/'evaluation/metrics.json',auto)
        self.apply();reviewed.integrity(self.root,self.out)
        with patch('review_validation.install_guard'):reviewed.evaluate(self.root,self.out)
        metrics=read_json(self.out/'evaluation/metrics.json')
        self.assertEqual(metrics['views']['assistant_source_reviewed_after_gate']['text']['CER'],0)
        self.assertEqual(metrics['detector'],auto['detector']);self.assertEqual(metrics['critical_annotated_errors'],1)
    def test_no_reference_decode_without_production_seal(self):
        (self.root/'prediction_seal.json').unlink()
        with self.assertRaises(FileNotFoundError):reviewed.evaluate(self.root,self.out)
        self.assertFalse((self.out/'evaluation').exists())

if __name__=='__main__':unittest.main()
