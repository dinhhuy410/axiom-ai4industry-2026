import json,threading,time,unittest,urllib.request,urllib.error
import uvicorn
from web import create_app

class Web(unittest.TestCase):
    def test_operator(self):
        class Engine:
            def run(self,q,seconds):
                if q["stem"]=="Lượt cũ":
                    return dict(id="previous-turn",status="OK",choices=["A"],diagnostics={"evidence_ids":["stale"]})
                if q["stem"]=="Trễ":
                    time.sleep(.2)
                return dict(id=q["id"],status="OK",choices=["B"],diagnostics={"evidence_ids":["kb:17"]})
        config=uvicorn.Config(create_app(Engine(),.12),port=0,log_level="error")
        server=uvicorn.Server(config)
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        try:
            for i in range(100):
                if server.started: break
                time.sleep(.02)
            port=server.servers[0].sockets[0].getsockname()[1]
            def post(s):
                req=urllib.request.Request(f"http://127.0.0.1:{port}/answer",s.encode(),{"Content-Type":"text/plain","X-Axiom":"1"})
                with urllib.request.urlopen(req,timeout=3) as r:
                    return json.load(r)
            stem="Câu hỏi (đúng hay sai?): "
            answer=post(stem+"Mệnh đề")
            self.assertEqual((answer["answer"],answer["sources"]),("Sai",["kb:17"]))
            stale=post(stem+"Lượt cũ")
            self.assertEqual((stale["error"],stale["answer"],stale["sources"]),("INFERENCE_ERROR","",[]))
            self.assertNotIn(stale["id"],["previous-turn",answer["id"]])
            late=post(stem+"Trễ")
            self.assertEqual((late["status"],late["answer"]),("ERROR",""))
            with self.assertRaises(urllib.error.HTTPError) as err:
                post("Câu hỏi: Không đủ")
            self.assertEqual(err.exception.code,400)
        finally:
            server.should_exit=True
            thread.join(3)
