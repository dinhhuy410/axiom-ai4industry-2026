import unittest
from src.inference.performance import llama_cpu_kwargs

class TestPerformanceConfig(unittest.TestCase):
    def test_default_and_explicit_threads(self):
        self.assertEqual(llama_cpu_kwargs({}), {})
        self.assertEqual(llama_cpu_kwargs({"AXIOM_CPU_THREADS":"6","AXIOM_BATCH_THREADS":"12","AXIOM_BATCH_SIZE":"256"}),
                         {"n_threads":6,"n_threads_batch":12,"n_batch":256})
        for value in ("0","-1","1.5","no"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                llama_cpu_kwargs({"AXIOM_CPU_THREADS":value})
