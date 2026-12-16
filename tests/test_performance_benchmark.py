import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from src.evaluation.perf_benchmark import benchmark

class Handler(BaseHTTPRequestHandler):
    seen=[]
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(payload)
        if self.path != "/answer" or set(payload) != {"id","text"}:
            self.send_error(400)
            return
        text=payload["text"]
        if "Mệnh đề" in text:
            row={"id":payload["id"],"status":"ERROR","choices":[],"error_code":"INFERENCE_ERROR"}
        else:
            label="A" if "A. Đích" in text else "B"
            row={"id":payload["id"],"status":"OK","choices":[label],"question_type":"single_choice",
                 "answer_texts":["Đích"],"evidence_ids":["test-chunk"],"elapsed_ms":10}
        b=json.dumps(row).encode()
        self.send_response(200)
        self.send_header("Content-Length",str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def log_message(self,*args):
        pass

class TestPerformanceBenchmark(unittest.TestCase):
    def test_http_benchmark_permutation_errors_and_no_labels(self):
        q=[{"id":"one","stem":"Chọn đích.","question_type":"single_choice",
            "options":{"A":"Đích","B":"Khác"},"attachments":[]},
           {"id":"two","stem":"Mệnh đề thử.","question_type":"true_false",
            "options":{"A":"Đúng","B":"Sai"},"attachments":[]}]
        labels=[{"id":"one","choices":["A"]},{"id":"two","choices":["B"]}]
        Handler.seen.clear()
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                result=benchmark(q,labels,port=server.server_port,variant="both")
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(result["summary"]["total"],4)
        self.assertEqual(result["summary"]["correct"],2)
        self.assertEqual(result["summary"]["accuracy"],0.5)
        self.assertEqual(result["summary"]["errors"],2)
        self.assertEqual(result["summary"]["evidence_present"],2)
        self.assertEqual([r["correct"] for r in result["rows"]],[True,False,True,False])
        self.assertEqual(len(Handler.seen),4)
        self.assertTrue(all(set(x)=={"id","text"} for x in Handler.seen))
        self.assertIn("B. Đích",Handler.seen[2]["text"])
        self.assertGreaterEqual(result["summary"]["p95_ms"],0)
