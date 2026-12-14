"""Real Candidate integration against pinned, unmodified Retrieval/Context Git sources."""
import copy
import json
import subprocess
import sys
import types
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / 'src/data'
sys.path.insert(0, str(DATA))
from kb_candidate.common import digest, read
from kb_candidate.package import Candidate

CONTEXT_COMMIT = 'd187ca716e7247ecce7e67074dca105af0b3b9c7'
OLD_COMMIT = 'fa878f7'


def load_git_module(repo, commit, name, namespace):
    path = 'src/retrieval/' + name + '.py'
    code = subprocess.check_output(['git', 'show', commit + ':' + path], cwd=repo)
    module = types.ModuleType(namespace + '.' + name)
    module.__package__ = namespace
    sys.modules[module.__name__] = module
    exec(compile(code, 'git:' + commit + ':' + path, 'exec'), module.__dict__)
    return module


class ProvenanceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = DATA.parents[1]
        try:
            subprocess.check_output(['git', 'cat-file', '-e', CONTEXT_COMMIT], cwd=cls.repo, stderr=subprocess.PIPE)
            subprocess.check_output(['git', 'cat-file', '-e', OLD_COMMIT], cwd=cls.repo, stderr=subprocess.PIPE)
        except (OSError, subprocess.CalledProcessError):
            raise unittest.SkipTest('Pinned actual Context commits unavailable; fetch the Retrieval branch before integration tests')
        namespace = 'axiom_verified_retrieval'
        package = types.ModuleType(namespace)
        package.__path__ = []
        sys.modules[namespace] = package
        for name in ['tokenizer', 'bm25', 'query_variants', 'evidence', 'context']:
            module = load_git_module(cls.repo, CONTEXT_COMMIT, name, namespace)
            setattr(cls, name, module)
        cls.old = load_git_module(cls.repo, OLD_COMMIT, 'context', namespace + '_old')
        cls.kb = Candidate(cls.repo / 'data/knowledge_base_candidates/selected_candidate')
        cls.raw = cls.kb.search('Điều kiện truyền thông RS-485', 3)
        cls.baseline = read(cls.repo / 'data/handoff/runtime_baseline.json')

    def context_result(self, evidence, budget=10**9):
        # Deliberate deterministic test counter, not a model tokenizer.
        return self.context.build_evidence_context(evidence, token_budget=budget, token_counter=len)

    def test_old_context_reproduces_mapping_error_on_real_kb(self):
        self.assertEqual(len(self.raw), 3)
        self.assertIsInstance(self.raw[0]['source_span'], list)
        with self.assertRaisesRegex(ValueError, 'source_span must be a mapping or null'):
            self.old.build_evidence_context(self.raw, token_budget=10**9, token_counter=len)

    def test_current_context_preserves_entire_real_records_without_mutation(self):
        original = copy.deepcopy(self.raw)
        result = self.context_result(self.raw)
        self.assertEqual(self.raw, original)
        self.assertEqual(result['metadata']['selected_count'], 3)
        for selected, raw in zip(result['selected_evidence'], self.raw):
            self.assertEqual(selected['provenance'], [raw])
            self.assertEqual(selected['source_span'], raw['source_span'])
            self.assertEqual(json.loads(json.dumps(selected, ensure_ascii=False)), selected)
            header = next(line for line in result['context'].splitlines() if raw['chunk_id'] in line)
            metadata = json.loads(header[len('[Evidence '):-1])
            self.assertEqual(metadata['provenance'], [raw])

    def test_budget_omits_whole_evidence_with_all_provenance(self):
        result = self.context_result(self.raw, 0)
        self.assertEqual(result['selected_evidence'], [])
        self.assertEqual(len(result['omitted_evidence']), 3)
        for omitted, raw in zip(result['omitted_evidence'], self.raw):
            self.assertEqual(omitted['provenance'], [raw])
            self.assertEqual(omitted['source_span'], raw['source_span'])

    def test_native_span_forms_follow_current_contract(self):
        for value in [self.raw[0]['source_span'][:1], self.raw[0]['source_span'], [], None, {'section':'example','offset':None}, {'spans':self.raw[0]['source_span']}]:
            with self.subTest(value_type=type(value).__name__):
                record = copy.deepcopy(self.raw[0]);record['source_span'] = value
                result = self.context_result([record])
                self.assertEqual(result['selected_evidence'][0]['provenance'], [record])
        missing = copy.deepcopy(self.raw[0]);missing.pop('source_span')
        self.assertNotIn('source_span', self.context_result([missing])['selected_evidence'][0])

    def test_bad_types_and_non_json_metadata_are_rejected(self):
        for value in ['bad', 42, True, (1,2), [{'bad':object()}]]:
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                record = dict(self.raw[0], source_span=value)
                self.context_result([record])

    def test_retrieval_context_actual_candidate_injection(self):
        question = {'id':'integration-rs485','question_type':'single_choice','stem':'Điều kiện truyền thông RS-485','options':{'A':'điện áp','B':'chiều dài','C':'tốc độ','D':'đấu nối'},'attachments':[]}
        retriever = self.evidence.BM25EvidenceRetriever(candidate=self.kb)
        records = retriever.retrieve(question, top_k=3)
        original = copy.deepcopy(records)
        result = self.context_result(records)
        self.assertEqual(records, original)
        expected = []
        for record in records:
            lineage = record.get('query_variant_lineage')
            if lineage:
                envelope = dict(record);envelope.pop('query_variant_lineage')
                if envelope != lineage[0]:expected.append(envelope)
                expected.extend(lineage)
            else:expected.append(record)
        actual = [p for selected in result['selected_evidence'] for p in selected['provenance']]
        self.assertEqual(sorted(map(digest, actual)), sorted(map(digest, expected)))
        for record in actual:
            raw = next(r for r in self.kb.search(record['search_query'],3) if r['chunk_id']==record['chunk_id'])
            for field in ['source_span','source_references','canonical_unit_ids','text','rank','raw_score']:
                self.assertEqual(record[field],raw[field])

    def test_all_53_queries_remain_identical_through_current_context(self):
        self.assertEqual(len(self.baseline['ranking']), 53)
        for query, expected in self.baseline['ranking'].items():
            with self.subTest(query=query):
                records = self.kb.search(query,50)
                self.assertEqual(digest(records), expected)
                result = self.context_result(records)
                self.assertEqual(len(result['selected_evidence']),len(records))
                actual = [p for item in result['selected_evidence'] for p in item['provenance']]
                self.assertEqual(sorted(map(digest,actual)),sorted(map(digest,records)))


if __name__ == '__main__':
    unittest.main()
