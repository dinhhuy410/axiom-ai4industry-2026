"""Runtime-only safety and portability contracts for the built Knowledge Base."""
import sys,unittest,tempfile,json,zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from kb_candidate.package import Candidate,build
from kb_candidate.common import write,read,file_sha
from kb_handoff import Resources,verify_delivery
from test_kb_candidate import unit,config

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.package=self.root/'kb';build(self.package,[unit(1,'Truyền thông RS-485')],{},config(),'source','dataset')
    def tearDown(self):self.tmp.cleanup()
    def test_default_load_never_constructs_index(self):
        with patch('kb_candidate.package.build_index',side_effect=AssertionError('Rebuild not allowed')),patch('kb_candidate.package.pack',side_effect=AssertionError('Packing not allowed')):
            self.assertTrue(Candidate(self.package).search('RS-485'))
    def test_deep_verification_explicit(self):self.assertTrue(Candidate(self.package,verify_index=True).search('RS-485'))
    def test_missing_manifest_inventory_entry(self):
        path=self.package/'manifest.json';m=read(path);del m['files']['index/inverted.json'];path.write_text(json.dumps(m),encoding='utf-8')
        with self.assertRaises(ValueError):Candidate(self.package)
    def test_corrupt_index_checksum(self):
        path=self.package/'index/inverted.json';path.write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):Candidate(self.package)
    def test_missing_chunk_file(self):
        (self.package/'chunks.jsonl').unlink()
        with self.assertRaises(OSError):Candidate(self.package)
    def test_policy_cannot_authorize(self):
        path=self.package/'reports/policy.json';policy=read(path);policy['knowledge_base_authorized']=True;path.write_text(json.dumps(policy),encoding='utf-8');m=read(self.package/'manifest.json');m['files']['reports/policy.json']=file_sha(path);(self.package/'manifest.json').write_text(json.dumps(m),encoding='utf-8')
        with self.assertRaises(ValueError):Candidate(self.package)
    def test_invalid_query_type(self):
        with self.assertRaises(ValueError):Candidate(self.package).search(None)
    def test_invalid_top_k(self):
        for k in [-1,1.2,True,'3']:
            with self.assertRaises(ValueError):Candidate(self.package).search('RS-485',k)
    def test_zero_top_k_preserved(self):self.assertEqual(Candidate(self.package).search('RS-485',0),[])
    def test_empty_query_api(self):self.assertEqual(Candidate(self.package).search(''),[])

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.asset=self.root/'snapshot.json';write(self.asset,{'x':1});self.checksum=file_sha(self.asset);self.manifest=self.root/'resources.json'
    def tearDown(self):self.tmp.cleanup()
    def resources(self,entry):
        write(self.manifest,{'resources':{'resource':entry}});return Resources(self.root,self.manifest)
    def test_relative_mapping(self):self.assertEqual(self.resources({'relative_path':'snapshot.json','sha256':self.checksum}).resolve('resource'),self.asset)
    def test_checksum_failure(self):
        with self.assertRaises(ValueError):self.resources({'relative_path':'snapshot.json','sha256':'bad'}).resolve('resource')
    def test_unknown_resource(self):
        with self.assertRaises(ValueError):self.resources({}).resolve('unknown')
    def test_traversal_blocked(self):
        with self.assertRaises(ValueError):self.resources({'relative_path':'../outside','sha256':'x'}).resolve('resource')
    def test_missing_optional_image(self):
        with self.assertRaises(FileNotFoundError):self.resources({'relative_path':None,'sha256':'x'}).resolve('resource')
    def test_explicit_external_resource(self):self.assertEqual(self.resources({'relative_path':None,'external_relative_path':'snapshot.json','sha256':self.checksum}).resolve('resource',self.root),self.asset)
    def test_delivery_verification(self):
        m=self.root/'delivery.json';write(m,{'knowledge_base_authorized':False,'files':{'snapshot.json':self.checksum},'bytes':self.asset.stat().st_size});self.assertTrue(verify_delivery(self.root,m)['PASS'])
    def test_delivery_authorization(self):
        m=self.root/'delivery.json';write(m,{'knowledge_base_authorized':True,'files':{},'bytes':0})
        with self.assertRaises(ValueError):verify_delivery(self.root,m)

class RebuildRecipeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.repo=Path(self.tmp.name);self.module=self.repo/'src/data';self.module.mkdir(parents=True);pdf=self.repo/'data/raw/Data-AI4I-Hackathon.pdf';pdf.parent.mkdir(parents=True);pdf.write_bytes(b'fixture source');self.recipe=self.repo/'recipe/recipe.json';self.recipe.parent.mkdir();template=self.recipe.parent/'production_template.json';write(template,{'access_policy':{'denied_pages_by_source':{},'annotation_roots':['protected_annotations']}});write(self.recipe,{'pages':list(range(1,272)),'source_hash':file_sha(pdf),'template_sha256':file_sha(template),'released_source_pages':[1],'inherited_candidate_sha256':'candidate','benchmark_config_sha256':'config','original_production_config_sha256':'original'})
    def tearDown(self):self.tmp.cleanup()
    def invoke(self,output):
        import handoff_rebuild
        with patch.dict(sys.modules,{'production':SimpleNamespace(PAGES=list(range(1,272)),BASE=self.repo/'data/production_extraction')}),patch.object(handoff_rebuild,'MODULE_ROOT',self.module),patch.object(handoff_rebuild,'validate',return_value=True):handoff_rebuild.prepare(output,self.recipe)
    def test_prepare_with_no_annotations_or_inference(self):
        output=self.repo/'data/production_extraction/fresh';self.invoke(output);m=read(output/'production_manifest.json');self.assertFalse(m['knowledge_base_authorized']);self.assertEqual(m['pages'],list(range(1,272)));self.assertEqual(m['blocked_reference_roots'],['protected_annotations'])
    def test_wrong_output_scope_rejected(self):
        with self.assertRaises(ValueError):self.invoke(self.repo/'data/elsewhere')
    def test_template_corruption_rejected(self):
        (self.recipe.parent/'production_template.json').write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):self.invoke(self.repo/'data/production_extraction/fresh')

class TransferTests(unittest.TestCase):
    def test_pack_unpack_verified_files(self):
        from handoff_transfer import pack,unpack
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'product';root.mkdir();write(root/'asset.json',{'canonical':'unchanged'});manifest=root/'data/handoff/delivery_manifest.json';write(manifest,{'knowledge_base_authorized':False,'files':{'asset.json':file_sha(root/'asset.json')},'bytes':(root/'asset.json').stat().st_size});package=Path(tmp)/'delivery.zip';pack(root,manifest,package);unpack(package,Path(tmp)/'received');self.assertEqual(file_sha(root/'asset.json'),file_sha(Path(tmp)/'received/asset.json'))
    def test_zip_traversal_rejected(self):
        from handoff_transfer import unpack
        with tempfile.TemporaryDirectory() as tmp:
            package=Path(tmp)/'bad.zip'
            with zipfile.ZipFile(package,'x') as archive:archive.writestr('../escape','bad')
            with self.assertRaises(ValueError):unpack(package,Path(tmp)/'received')
    def test_existing_destination_preserved(self):
        from handoff_transfer import unpack
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):unpack(Path(tmp)/'not-read.zip',Path(tmp))

if __name__=='__main__':unittest.main()
