import os,unittest,json,subprocess
from pathlib import Path

class Deploy(unittest.TestCase):
    def test_pull(self):
        env=dict(os.environ,AXIOM_IMAGE="example.invalid/axiom:check",BTC_PORT="18931",BTC_ALIAS="check-only")
        cmd=["docker","compose","-f","compose.yaml","config","--format","json"]
        config=json.loads(subprocess.check_output(cmd,env=env))
        svc,=config["services"].values()
        self.assertNotIn("build",svc)
        self.assertNotIn("volumes",svc)
        self.assertEqual(svc["image"],env["AXIOM_IMAGE"])
        self.assertEqual(svc["ports"][0]["published"],env["BTC_PORT"])
        self.assertEqual(svc["ports"][0]["target"],8000)
        self.assertTrue(config["networks"]["tunnel-net"]["external"])
        self.assertIn(env["BTC_ALIAS"],svc["networks"]["tunnel-net"]["aliases"])
        for name in ["BTC_PORT","AXIOM_IMAGE","BTC_ALIAS"]:
            self.assertNotEqual(subprocess.run(cmd,env=dict(env,**{name:""}),capture_output=True).returncode,0)
