import json, tempfile, unittest
from pathlib import Path
from control_plane import normalize, release_plan, render, REPO, get_json
class PilotTests(unittest.TestCase):
    def test_status_not_store_effect(self):
        d=normalize({"full_name":REPO},[{"type":"file","name":"play_state.yml"}],
           {"total_count":5,"workflow_runs":[{"id":123,"name":"Play state","path":".github/workflows/play_state.yml","status":"completed","conclusion":"success","created_at":"2026-12-17T12:00:00Z"}]})
        c=next(x for x in d["capabilities"] if x["key"]=="play_state")
        self.assertEqual(c["last_observed_run"]["conclusion"],"success")
        self.assertEqual(c["store_effect"],"unverified")
        self.assertEqual(d["historical_run_count"],5)
    def test_repo_boundary(self):
        with self.assertRaises(ValueError): normalize({"full_name":"other/repo"},[],{})
        with self.assertRaises(ValueError): get_json("/secrets")
    def test_non_executable_plan(self):
        p=release_plan("both"); self.assertTrue(all(not x["execute"] for x in p["steps"]))
        self.assertEqual(p["mode"],"plan_only")
        with self.assertRaises(ValueError): release_plan("production")
    def test_html_injection(self):
        d=normalize({"full_name":REPO},[],{"workflow_runs":[{"id":12,"name":"</script><script>alert(1)</script>","path":"x"}]})
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"report.html"; render(d,p)
            s=p.read_text(); self.assertNotIn("</script><script>alert(1)",s); self.assertIn("\\u003c/script",s)
if __name__=="__main__": unittest.main()
