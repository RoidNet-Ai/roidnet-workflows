import pathlib, subprocess, unittest, yaml, re
class Audit(unittest.TestCase):
    def test_contract(self):
        text=(pathlib.Path(__file__).resolve().parents[2]/'.github/workflows/android-qa.yml').read_text()
        config=yaml.load(text,Loader=yaml.BaseLoader)
        self.assertEqual(set(config['on']),{'workflow_dispatch'})
        self.assertEqual(config['permissions'],{})
        self.assertEqual(set(config['jobs']),{'verify'})
        job=config['jobs']['verify']
        self.assertEqual(job['runs-on'],'ubuntu-latest')
        self.assertFalse({'permissions','environment','services','container'} & job.keys())
        self.assertRegex(job['env']['SOURCE_SHA'],r'^[a-f0-9]{40}$')
        self.assertIn(job['env']['SOURCE_SHA'],job['if'])
        for forbidden in ('secrets','github.token','id-token','upload-artifact','workflow_call','pull_request_target','--release','repository_dispatch','persist-credentials: true'):
            self.assertNotIn(forbidden,text.lower())
        self.assertIn('test "$(git rev-parse FETCH_HEAD)" = "$SOURCE_SHA"',text)
        self.assertIn('flutter build apk --debug',text)
        for s in job['steps']:
            if 'uses' in s:self.assertRegex(s['uses'],r'^(actions/setup-java|subosito/flutter-action)@[0-9a-f]{40}$')
            if 'run' in s:
                self.assertNotIn('${{',s['run'])
                subprocess.run(['bash','-n'],input=s['run'],text=True,check=True)
if __name__=='__main__':unittest.main()
