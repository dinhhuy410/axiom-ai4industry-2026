"""Synthetic Data/KB tests independent of OCR annotations and model inference."""
import sys,unittest,tempfile,math,json,socket
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/data'))
from kb_candidate.common import canonical,digest,length,write,file_sha,verify_files,LENGTH_ID
from kb_candidate.chunking import initial_configs,pack,validate_chunks
from kb_candidate.lexical import BM25,tokens
from kb_candidate.loader import check_unit,_portable_payload
from kb_candidate.dataset import check_split
from kb_candidate.metrics import measure_question,budget_context
from kb_candidate.package import build,Candidate,context_links,offline_probe
from ocr_pipeline.eligibility import VERSION

def unit(n,text='Văn bản nguồn.',kind='clause_or_native_paragraph',page=1,segment='1:0'):
    return {'unit_id':'u'+str(n),'source_id':'document','source_hash':'f'*64,'pdf_page':page,'canonical_selected_content':text,'canonical_parts':None,'canonical_text':text,'content_type':kind,'primary_source_word_ids':['w'+str(n)],'support_source_word_ids':[],'source_spans':[{'word_id':'w'+str(n),'bbox':[n,1,n+1,2],'native_index':n}],'image_evidence':[],'source_resource':{'resource_id':'source_image:'+'a'*64,'sha256':'a'*64,'pdf_page':page},'block_ids':['b'+str(n)],'parent_id':None,'dependency_unit_ids':[],'gate_metadata':{'corpus_eligible':True,'index_eligibility':True,'gate_status':'ACCEPTED','eligibility_version':VERSION},'dependency_status':'RESOLVED','dependency_validation':'EXISTING_GATE_AND_REQUIRED_HEADERS_PASSED','verification_status':'UNVERIFIED','source_supported':False,'structure_verification':'INFERRED','section_candidate_id':None,'structured_payload':None,'context_scope':'CANONICAL_UNIT','native_parent':'paragraph','original_order':n,'ordinal_start':n,'ordinal_end':n,'index_policy':'INDEXED_CANONICAL_ELIGIBLE_UNIT','safe_segment':segment}
def config(strategy='fixed',target=256):return dict(next(c for c in initial_configs() if c['strategy']==strategy),target=target,soft_maximum=target)
def question(ids):return {'question_id':'q','category':'theory','answerability':'ANSWERABLE','required_evidence_groups':[{'alternatives':[[i]]} for i in ids]}

class LoaderTests(unittest.TestCase):
    def test_eligible_contract(self):self.assertTrue(check_unit({'unit_id':'u','gate_status':'ACCEPTED','index_eligibility':True,'corpus_eligible':True,'eligibility_version':VERSION,'dependency_status':'RESOLVED'},{'u'},set()))
    def test_conflicting_eligibility(self):
        with self.assertRaises(ValueError):check_unit({'unit_id':'u','gate_status':'ACCEPTED','index_eligibility':True,'corpus_eligible':False,'eligibility_version':VERSION},{'u'},set())
    def test_unresolved_dependency(self):
        with self.assertRaises(ValueError):check_unit({'unit_id':'u','gate_status':'ACCEPTED','index_eligibility':True,'corpus_eligible':True,'eligibility_version':VERSION,'dependency_status':'UNRESOLVED'},{'u'},set())
    def test_unknown_eligibility(self):
        with self.assertRaises(ValueError):check_unit({'unit_id':'u','gate_status':'ACCEPTED','index_eligibility':True,'corpus_eligible':True,'eligibility_version':'unknown'},{'u'},set())
    def test_portable_payload(self):self.assertEqual(_portable_payload({'source_image':'D:\\x','relation':'a -> b'}),{'relation':'a -> b'})

class PackingTests(unittest.TestCase):
    def test_nineteen_configs(self):self.assertEqual(len(initial_configs()),19)
    def test_all_strategies_preserve(self):
        for c in initial_configs():self.assertEqual(validate_chunks([unit(1),unit(2)],pack([unit(1),unit(2)],c),c)['eligible_unit_preservation'],1)
    def test_atomic_oversized(self):self.assertTrue(pack([unit(1,'a '*300)],config(target=128))[0]['atomic_exception'])
    def test_withheld_gap(self):self.assertEqual(len(pack([unit(1),unit(2,segment='1:1')],config())),2)
    def test_cross_page(self):self.assertEqual(len(pack([unit(1),unit(2,page=2)],config())),2)
    def test_formula_atomic(self):self.assertEqual(len(pack([unit(1,'x=1','formula'),unit(2,'y=2','formula')],config())),2)
    def test_figure_labels_not_graph(self):self.assertEqual(len(pack([unit(1,'a','figure_label'),unit(2,'a->b','figure')],config())),2)
    def test_missing_formula_dependency(self):
        u=unit(1,'x=1','formula');u['dependency_unit_ids']=['absent']
        with self.assertRaises(ValueError):pack([u],config())
    def test_no_unresolved(self):
        u=unit(1);u['gate_metadata']['index_eligibility']=False
        with self.assertRaises(ValueError):pack([u],config())
    def test_duplicate_ownership(self):
        a,b=unit(1),unit(2);b['primary_source_word_ids']=a['primary_source_word_ids'];b['source_spans']=a['source_spans']
        with self.assertRaises(ValueError):pack([a,b],config())
    def test_modified_span(self):
        u=unit(1);u['source_spans']=[]
        with self.assertRaises(ValueError):pack([u],config())
    def test_modified_canonical_rejected(self):
        u=unit(1);chunks=pack([u],config());chunks[0]['canonical_text']='changed'
        with self.assertRaises(ValueError):validate_chunks([u],chunks,config())
    def test_authorization_rejected(self):
        u=unit(1);chunks=pack([u],config());chunks[0]['knowledge_base_authorized']=True
        with self.assertRaises(ValueError):validate_chunks([u],chunks,config())
    def test_deterministic(self):self.assertEqual(pack([unit(1),unit(2)],config()),pack([unit(1),unit(2)],config()))
    def test_ids_config_sensitive(self):self.assertNotEqual(pack([unit(1)],config(target=128))[0]['chunk_id'],pack([unit(1)],config(target=256))[0]['chunk_id'])
    def test_exact_selected_content(self):self.assertEqual(pack([unit(1,'Cơ sở\nđộng hóa.')],config())[0]['canonical_text'],'Cơ sở\nđộng hóa.')
    def test_same_text_different_sources(self):self.assertNotEqual(pack([unit(1)],config())[0]['chunk_id'],pack([unit(2)],config())[0]['chunk_id'])
    def test_inferred_heading_not_semantic(self):self.assertFalse(pack([unit(1)],config())[0]['section_metadata'][0]['semantic_relation_verified'])

class SearchTests(unittest.TestCase):
    def docs(self):return [{'chunk_id':'b','search_representation':'alpha beta'},{'chunk_id':'a','search_representation':'alpha beta'}]
    def test_bm25_formula(self):
        idx=BM25(self.docs(),config());expected=math.log(1+(.5)/(2.5));self.assertAlmostEqual(idx.search('alpha')[0][1],expected)
    def test_tie_break(self):self.assertEqual([x[0] for x in BM25(self.docs(),config()).search('alpha')],['a','b'])
    def test_empty_query(self):self.assertEqual(BM25(self.docs(),config()).search(''),[])
    def test_unknown_query(self):self.assertEqual(BM25(self.docs(),config()).search('unknown'),[])
    def test_index_roundtrip(self):
        idx=BM25(self.docs(),config());self.assertEqual(idx.search('alpha'),BM25.from_payload(json.loads(canonical(idx.payload()))).search('alpha'))
    def test_index_corruption(self):
        p=BM25(self.docs(),config()).payload();p['lengths'][0]=9
        with self.assertRaises(ValueError):BM25.from_payload(p)
    def test_technical_tokens(self):
        t=tokens('RS-485 10BASE-T 0x1A 192.168.1.1 24V 50Hz',dict(config(),tokenizer='technical'))
        for expected in ['RS-485','10BASE-T','0x1A','192.168.1.1','24V','50Hz']:self.assertIn(expected,t)
    def test_unit_case(self):self.assertNotEqual(tokens('mV',dict(config(),tokenizer='technical')),tokens('MV',dict(config(),tokenizer='technical')))
    def test_accent_fold_search_only(self):self.assertEqual(tokens('truyền',dict(config(),accent_fold=True)),['truyen'])
    def test_phrase(self):self.assertIn('phrase:truyền thông',tokens('Truyền thông',dict(config(),tokenizer='technical_phrases',phrases=['truyền thông'])))
    def test_unicode(self):self.assertEqual(tokens('Động hóa',config()),['động','hóa'])

class EvidenceTests(unittest.TestCase):
    def test_multi_complete_union(self):
        units=[unit(1),unit(2,segment='1:1')];cs=pack(units,config());row=measure_question(question(['u1','u2']),[(c['chunk_id'],1) for c in cs],{c['chunk_id']:c for c in cs},{u['unit_id']:u for u in units},100)
        self.assertEqual(row['complete_evidence_recall@3'],1);self.assertEqual(row['evidence_recall@3'],1)
    def test_partial_group(self):
        u=unit(1);c=pack([u],config())[0];q=question(['u1','u2']);row=measure_question(q,[(c['chunk_id'],1)],{c['chunk_id']:c},{'u1':u,'u2':unit(2)},100);self.assertEqual(row['evidence_recall@3'],.5);self.assertEqual(row['complete_evidence_recall@3'],0)
    def test_budget_no_atomic_truncation(self):
        u=unit(1,'a '*50);c=pack([u],config())[0];ids,_=budget_context([(c['chunk_id'],1)],{c['chunk_id']:c},{'u1':u},20);self.assertEqual(ids,set())
    def test_context_dedup(self):
        u=unit(1);c=pack([u],config())[0];ids,m=budget_context([(c['chunk_id'],1)]*2,{c['chunk_id']:c},{'u1':u},100);self.assertEqual(m['context_length'],length(u['canonical_text']));self.assertEqual(ids,{'u1'})
    def test_table_header_dedup(self):
        a,b=unit(1,kind='table_row'),unit(2,kind='table_row')
        for u in (a,b):u['canonical_parts']=[{'block_id':'header','text':'Điện áp'},{'block_id':u['unit_id'],'text':'24V'}]
        cs=pack([a,b],config());_,m=budget_context([(c['chunk_id'],1) for c in cs],{c['chunk_id']:c for c in cs},{'u1':a,'u2':b},100);self.assertEqual(m['context_length'],length('Điện áp')+2*length('24V'))
    def test_unanswerable_separate(self):
        q=question([]);row=measure_question(q,[],{}, {},100);self.assertFalse(row['answerable']);self.assertNotIn('evidence_recall@3',row)
    def test_split_shared_unit_rejected(self):
        q=question(['u1']);q['evidence']=[]
        with self.assertRaises(ValueError):check_split([q],[q])

class PackageTests(unittest.TestCase):
    def test_serialization_order(self):self.assertEqual(digest({'b':1,'a':2}),digest({'a':2,'b':1}))
    def test_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);write(p/'file.json',{});h=file_sha(p/'file.json');self.assertTrue(verify_files(p,{'file.json':h}))
    def test_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):verify_files(Path(tmp),{'../escape':'0'})
    def test_exclusive_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a';write(p,{})
            with self.assertRaises(FileExistsError):write(p,{})
    def test_build_load_offline_portable_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);units=[unit(1,'Truyền thông RS-485')];a=build(root/'a',units,{},config(),'s','d');b=build(root/'b',units,{},config(),'s','d');self.assertEqual(a,b)
            with patch('socket.socket',side_effect=PermissionError('network disabled')),patch('socket.create_connection',side_effect=PermissionError('network disabled')),patch('socket.getaddrinfo',side_effect=PermissionError('network disabled')):
                offline_probe(root/'b',root/'probe.json');self.assertTrue(Candidate(root/'b').search('RS-485'))
    def test_context_no_unresolved_expansion(self):
        u=unit(1);u['parent_id']='unresolved_graph';self.assertFalse(list(context_links([u]))[0]['parent_auto_expansion'])

class CheckpointTests(unittest.TestCase):
    def test_valid_resume_without_rebuild(self):
        from kb_candidate.experiments import trial
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);u=unit(1,'alpha');q=question(['u1']);q['query']='alpha';identity={'code':'same'};a=trial(root,[u],[q],config(),identity)
            with patch('kb_candidate.experiments.pack',side_effect=AssertionError('Must resume')):b=trial(root,[u],[q],config(),identity)
            self.assertEqual(a,b)
    def test_stale_identity_rejected(self):
        from kb_candidate.experiments import trial
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);u=unit(1);q=question(['u1']);q['query']='Văn bản';trial(root,[u],[q],config(),{'code':'a'})
            with self.assertRaises(ValueError):trial(root,[u],[q],config(),{'code':'b'})
    def test_corrupt_checkpoint_artifact(self):
        from kb_candidate.experiments import trial
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);u=unit(1);q=question(['u1']);q['query']='Văn bản';trial(root,[u],[q],config(),{})
            path=next(root.rglob('metrics.json'));path.write_text('{}',encoding='utf-8')
            with self.assertRaises(ValueError):trial(root,[u],[q],config(),{})
    def test_partial_attempt_preserved(self):
        from kb_candidate.experiments import trial
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'experiments'/('config_'+digest(config())[:16])/'attempt-0001';folder.mkdir(parents=True);write(folder/'incomplete.json',{'preserve':True});u=unit(1);q=question(['u1']);q['query']='Văn bản';trial(root,[u],[q],config(),{})
            self.assertTrue((folder/'incomplete.json').exists());self.assertTrue((folder.parent/'attempt-0002'/'checkpoint.json').exists())

if __name__=='__main__':unittest.main()
