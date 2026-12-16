"""Targeted quality assertions in the existing OpenCV specialist environment."""
import sys,tempfile,unittest,subprocess,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from quality_cases import measure
from ocr_pipeline.specialized import deduplicate
from ocr_pipeline.tables import parse_structure
from ocr_pipeline.latex_syntax import flags

class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.result=measure(cls.tmp.name)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_missed_ruled_table(self):
        self.assertEqual(self.result['table_detection'],1)
        root=Path(self.tmp.name);result=subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('quality_rpc_fixture.py')),str(root/'rpc'),str(root/'grid.png')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        response=json.loads((root/'rpc/response.json').read_text(encoding='utf-8'))
        self.assertEqual(response['kind'],'table_regions');self.assertEqual(len(response['payload']['regions']),1)
    def test_blank_and_frame_not_tables(self):self.assertEqual(self.result['table_false_positive_controls_passed'],2)
    def test_duplicate_regions_removed(self):
        self.assertEqual(len(deduplicate([{'bbox':[0,0,100,100],'score':.9},{'bbox':[1,1,99,99],'score':.8}])),1)
    def test_invalid_cell_overlap_rejected(self):
        with self.assertRaises(ValueError):parse_structure({'structure':'<table><tr><td></td><td rowspan="2"></td></tr><tr><td colspan="2"></td></tr></table>'})
    def test_merged_span_preserved(self):self.assertEqual(parse_structure({'structure':'<tr><td colspan="2"></td></tr>'})[0][0]['colspan'],2)
    def test_inline_formula_roi(self):self.assertEqual(self.result['formula_ROI_match'],1)
    def test_formula_syntax_candidate(self):self.assertEqual(self.result['formula_candidate_selected'],'x=1')
    def test_valid_syntax_is_not_semantic_verification(self):self.assertIsNotNone(flags('x=1')[0])
    def test_caption_above(self):self.assertEqual(self.result['caption_associated'],1)
    def test_multicolumn(self):self.assertEqual(self.result['reading_pairs_correct'],6)
    def test_critical_risk(self):self.assertEqual(self.result['critical_word_risk_recall_correct'],2)
    def test_safe_retention(self):self.assertTrue(self.result['safe_word_risk_retained']);self.assertEqual(self.result['detector_FP'],0)
    def test_source_preserved(self):self.assertTrue(self.result['source_image_hash_preserved'])
    def test_cell_values_preserved_with_less_OCR(self):self.assertEqual(self.result['exact_cell_values'],4);self.assertEqual(self.result['selective_cell_OCR_calls'],2)
    def test_edge_word_not_duplicated_into_cells(self):self.assertEqual(self.result['edge_word_cell_assignments'],1)

if __name__=='__main__':unittest.main()
