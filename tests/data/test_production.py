"""Synthetic production selection, isolation, lifecycle and integrity contracts."""
import sys,json,tempfile,unittest,subprocess,time
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
import production as p
from ocr_pipeline.storage import canonical,sha,Store
from test_integrity_gate import fixture
from ocr_pipeline.gate import gate

class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.manifest={'source_hash':'synthetic_source','config_hash':'config','pages':p.PAGES}
        self.run_id=canonical(p.expected_identity(self.manifest));self.store=Store(self.root)
        self.store.json('run/run_identity.json',{'identity':p.expected_identity(self.manifest),'run_id':self.run_id})
    def run_record(self,n=1,status='COMPLETE'):
        return {'page_number':n,'identity':canonical([self.run_id,n]),'status':status,'seconds':1,'artifact_directory':str(self.root/f'run/pages/page-{n:04d}/attempt-0001')}
    def manifest_file(self,records,complete=False):
        self.store.json('run/processing_manifest-000.json',{'identity':p.expected_identity(self.manifest),'run_id':self.run_id,'results':records,'all_required_outputs_present':complete})
    def test_all_pages_including_authorized_isolated_pages(self):
        self.assertEqual(p.PAGES,list(range(1,272)));self.assertTrue({57,90,128,139,204,214,247,253}<=set(p.PAGES))
    def test_production_policy_only_changes_authorized_source(self):
        config={'access_policy':{'denied_pages_by_source':{'pdf':[57],'other':[2]},'annotation_roots':['annotations'],'denied_images':['protected']},'psm':3}
        before=deepcopy(config);new,released=p.production_config(config,Path('dataset'),Path('benchmark'),'pdf')
        self.assertEqual(config,before);self.assertEqual(released,[57]);self.assertEqual(new['access_policy']['denied_pages_by_source'],{'other':[2]})
        self.assertEqual(new['access_policy']['denied_images'],['protected']);self.assertIn('annotations',new['access_policy']['annotation_roots']);self.assertEqual(new['psm'],3)
    def test_invalid_release_rejected(self):
        with self.assertRaises(ValueError):p.production_config({'access_policy':{'denied_pages_by_source':{'pdf':[272]}}},Path('dataset'),Path('benchmark'),'pdf')
    def test_reference_guard_in_subprocess(self):
        denied=self.root/'references';denied.mkdir();(denied/'secret.json').write_text('do not read')
        code="from ocr_pipeline.storage import install_guard; from pathlib import Path; install_guard(Path("+repr(str(self.root))+"),{'annotation_roots':["+repr(str(denied))+"]}); open("+repr(str(denied/'secret.json'))+")"
        import os
        result=subprocess.run([sys.executable,'-B','-c',code],env=dict(os.environ,PYTHONPATH=str(p.MODULE_ROOT)),capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0);self.assertIn('PermissionError',result.stderr)
    def test_resume_identity_matches(self):self.assertEqual(p.check_identity(self.root,self.manifest),self.run_id)
    def test_stale_identity_rejected(self):
        with self.assertRaises(ValueError):p.check_identity(self.root,self.manifest|{'config_hash':'new'})
    def test_missing_run_identity_rejected(self):
        with self.assertRaises(FileNotFoundError):p.check_identity(self.root/'absent',self.manifest)
    def test_missing_pages_rejected(self):
        self.manifest_file([self.run_record()])
        with patch('production.verify',return_value=(self.manifest,{})):
            with self.assertRaises(ValueError):p.collect(self.root)
    def test_duplicate_pages_rejected(self):
        self.manifest_file([self.run_record(),self.run_record()],True)
        with patch('production.verify',return_value=(self.manifest,{})):
            with self.assertRaises(ValueError):p.collect(self.root)
    def test_full_page_selection_accepted(self):
        self.manifest_file([self.run_record(n) for n in p.PAGES],True)
        with patch('production.verify',return_value=(self.manifest,{})):self.assertEqual(len(p.collect(self.root)[1]['results']),271)
    def test_partial_selection_available_for_statistics(self):
        self.manifest_file([self.run_record(status='PARTIAL')])
        with patch('production.verify',return_value=(self.manifest,{})):self.assertEqual(len(p.collect(self.root,False)[1]['results']),1)
    def test_interrupted_launch_checkpoint_inventory(self):
        r=self.run_record(status='FAILED');self.store.json('run/pages/page-0001/attempt-0001/completion.json',r)
        self.assertEqual(p.latest(self.root)['results'],[r])
    def test_corrupt_checkpoint_rejected(self):
        with self.assertRaises(ValueError):p.inspect_page(self.root/'missing',self.run_record(),'synthetic_source')
    def test_hash_corruption_rejected(self):
        f=self.root/'file';f.write_text('original');digest=sha(f);f.write_text('changed')
        with self.assertRaises(ValueError):p.hashes({str(f):digest})
    def valid_checkpoint(self):
        folder=Path(self.run_record()['artifact_directory']);folder.mkdir(parents=True)
        doc=fixture(folder);g=gate(doc);store=Store(folder)
        data={'automatic_before_gate.json':doc,'automatic_after_gate.json':g,'components.json':doc['pages'][0]['components'],
            'page_input.json':doc['pages'][0],'timings.json':{'render_status':'FRESH_RENDER'},'trusted_export_candidate.json':g['trusted_export'],
            'unresolved_content.json':g['unresolved_content'],'review_queue.json':g['review_queue'],'correction_audit.json':[],
            'selective_reocr.json':{},'technical_recovery.json':{},'ocr/best/result.json':{},'ocr/fast/result.json':{}}
        for name,value in data.items():store.json(name,value)
        for family in ['best','fast']:
            store.text('ocr/'+family+'/raw.txt','synthetic');store.text('ocr/'+family+'/raw.tsv','synthetic')
        r=self.run_record();r.update(eligibility_version='source_bound_eligibility_v1',files=store.files())
        store.json('completion.json',r);return folder,r
    def test_real_checkpoint_inspection(self):
        folder,r=self.valid_checkpoint();page,g=p.inspect_page(folder,r,'synthetic_source');self.assertEqual(len(page['raw_words']),2)
    def test_checkpoint_payload_corruption(self):
        folder,r=self.valid_checkpoint();(folder/'automatic_before_gate.json').write_text('{}')
        with self.assertRaises(ValueError):p.inspect_page(folder,r,'synthetic_source')
    def test_manifest_checkpoint_disagreement(self):
        folder,r=self.valid_checkpoint()
        with self.assertRaises(ValueError):p.inspect_page(folder,r|{'seconds':999},'synthetic_source')
    def test_resume_reuses_valid_and_retries_corrupted_attempt(self):
        from ocr_pipeline.runner import next_attempt
        folder,r=self.valid_checkpoint();attempt,resumed=next_attempt(Store(self.root/'run'),1,r['identity'])
        self.assertEqual(attempt,folder);self.assertTrue(resumed)
        (folder/'automatic_before_gate.json').write_text('{}')
        attempt,resumed=next_attempt(Store(self.root/'run'),1,r['identity']);self.assertFalse(resumed);self.assertEqual(attempt.name,'attempt-0002')
    def test_cleanup_terminates_child(self):
        import psutil
        child=subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(60)'])
        try:p.cleanup([psutil.Process(child.pid)]);child.wait(timeout=5);self.assertIsNotNone(child.returncode)
        finally:
            if child.poll() is None:child.kill();child.wait()
    def test_processing_timeout_cleanup(self):
        config={'stop_RAM_MiB':0,'budget_seconds':0.05,'sampling_seconds':0.01}
        with self.assertRaises(RuntimeError):p.monitor([sys.executable,'-B','-c','import time; time.sleep(60)'],self.root,config)
        receipt=json.loads(next((self.root/'launches').glob('*.json')).read_text());self.assertEqual(receipt['stop_reason'],'processing_budget')
    def test_keyboard_interrupt_cleanup(self):
        config={'stop_RAM_MiB':0,'budget_seconds':60,'sampling_seconds':0.01}
        with patch('production.time.sleep',side_effect=KeyboardInterrupt):
            with self.assertRaises(RuntimeError):p.monitor([sys.executable,'-B','-c','import time; time.sleep(60)'],self.root,config)
        receipt=json.loads(next((self.root/'launches').glob('*.json')).read_text());self.assertEqual(receipt['stop_reason'],'interrupted')
    def test_low_memory_cleanup(self):
        config={'stop_RAM_MiB':384,'budget_seconds':60,'sampling_seconds':0.01}
        with patch('production.psutil.virtual_memory',return_value=type('Memory',(),{'available':0})()):
            with self.assertRaises(RuntimeError):p.monitor([sys.executable,'-B','-c','import time;time.sleep(60)'],self.root,config)
        self.assertEqual(json.loads(next((self.root/'launches').glob('*.json')).read_text())['stop_reason'],'low_memory')
    def test_timeout_cleans_descendant_process(self):
        import psutil
        pidfile=self.root/'child_pid'
        code='import subprocess,sys,time;from pathlib import Path;p=subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(60)"]);Path('+repr(str(pidfile))+').write_text(str(p.pid));time.sleep(60)'
        with self.assertRaises(RuntimeError):p.monitor([sys.executable,'-B','-c',code],self.root,{'stop_RAM_MiB':0,'budget_seconds':1,'sampling_seconds':0.01})
        pid=int(pidfile.read_text());self.assertFalse(psutil.pid_exists(pid))
    def test_statistics_retains_failed_partial_states(self):
        self.manifest_file([self.run_record(1,'FAILED'),self.run_record(2,'PARTIAL')])
        with patch('production.verify',return_value=(self.manifest,{})):p.statistics(self.root)
        report=json.loads(next((self.root/'reports').glob('statistics-*')).read_text());self.assertEqual(report['page_status_counts'],{'FAILED':1,'PARTIAL':1});self.assertFalse(report['knowledge_base_authorized']);self.assertEqual(len(report['missing_pages']),269)
    def test_integrity_synthetic_full_manifest(self):
        self.manifest_file([self.run_record(n) for n in p.PAGES],True);self.store.json('production_manifest.json',self.manifest)
        page={'raw_words':[],'blocks':[],'config_hash':'config'}
        with patch('production.verify',return_value=(self.manifest,{})),patch('production.inspect_page',return_value=(page,{})):p.integrity(self.root)
        report=json.loads(next((self.root/'reports').glob('integrity-*')).read_text());self.assertEqual(len(report['pages']),271);self.assertEqual(report['semantic_accuracy'],'NOT_EVALUATED')

if __name__=='__main__':unittest.main()
