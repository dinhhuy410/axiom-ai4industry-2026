"""Migration-specific CLI and import boundaries; no document or model inference."""
import contextlib,hashlib,importlib,io,json,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
MODULE=Path(__file__).resolve().parents[2]/'src/data'
sys.path.insert(0,str(MODULE))
from cli import pages,main
from configuration import load_config

class MigrationTests(unittest.TestCase):
    def test_page_selection(self):
        self.assertEqual(pages('1-3,69'),[1,2,3,69])
        for value in ['0','3-1','1,1','x','1-2-3']:
            with self.assertRaises(Exception):pages(value)

    def test_imports_do_not_load_native_models(self):
        for name in ['ocr_pipeline.runner','ocr_pipeline.backend','ocr_pipeline.native_worker']:importlib.import_module(name)
        self.assertNotIn('paddle',sys.modules);self.assertNotIn('paddleocr',sys.modules)

    def test_core_bytes_match_pinned_candidate(self):
        config=json.loads((MODULE/'config/ocr.json').read_text(encoding='utf-8'))
        for name,digest in config['algorithm_sources'].items():
            self.assertEqual(hashlib.sha256((MODULE/'ocr_pipeline'/name).read_bytes()).hexdigest(),digest,name)

    def test_missing_resource_environment_is_explicit(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ValueError,'Set environment variable'):load_config()

    def test_output_cannot_target_source_code(self):
        env={'AXIOM_RESOURCE_ROOT':str(MODULE),'AXIOM_OCR_PYTHON':sys.executable}
        with patch.dict(os.environ,env),patch.object(sys,'argv',['cli','run','--output',str(MODULE)]),contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main(),2)
            self.assertIn('generated output must be under data/',errors.getvalue())

if __name__=='__main__':unittest.main()
