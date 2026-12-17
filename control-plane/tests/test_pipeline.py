import unittest, tempfile, json, hashlib
from pathlib import Path
from runner import plan,execute,REPO,validate_build
from pipeline import assets,check_form,check_media,reconcile
class ContractTests(unittest.TestCase):
    def test_media(self):
        slots=list(assets())
        self.assertEqual(len(slots),42)
        self.assertEqual(len(set(a['path'] for a in slots)),42)
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(any(a['valid'] for a in check_media(Path(d),{})))
    def test_dedup(self):
        item={'id':'pilot','package':'a.b','current':False}
        rows=reconcile([item],[item],['pilot'])
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]['duplicate'] and rows[0]['conflict'])
        with self.assertRaises(ValueError):reconcile([item],[dict(item,package='b.c')],[])
    def test_missing_is_not_no(self):
        form={'playCat':'Health & Fitness'}
        self.assertTrue(check_form(form))
        self.assertNotIn('No',form['healthDeclaration'])
    def test_safe_default(self):
        prep=plan('prepare','1.0.0+4')
        self.assertTrue(('revenuecat_align.yml',{'mode':'inspect'}) in prep)
        self.assertFalse(any('submit' in k or 'upload' in k or 'publish' in k for k,v in prep))
        self.assertEqual(len(prep),13)
    def test_bad_request(self):
        with self.assertRaises(ValueError):plan('inspect','1.0.0+4;echo bad')
        with self.assertRaises(ValueError):plan('draft_play','1.0.0+4')
        with self.assertRaises(PermissionError):execute('send_apple','a'*40,'1.0.0+4','','',lambda *x:None)
    def test_bad_build(self):
        with self.assertRaises(ValueError):validate_build('draft_play','42','a'*40,lambda url:{'conclusion':'success'})
    def test_exact_runs(self):
        def mock(result):
            calls=[]
            def get(url,data=None):
                if url=='/branches/main':return {'commit':{'sha':'a'*40}}
                if data:
                    calls.append(url.split('/')[-2])
                    return {'workflow_run_id':len(calls)}
                self.assertEqual(url,'/actions/runs/'+str(len(calls)))
                return dict(path='.github/workflows/'+calls[-1],head_sha='a'*40,head_branch='main',status='completed',conclusion=result)
            return get,calls
        get,calls=mock('success')
        execute('prepare','a'*40,'1.0.0+4','','',lambda *x:None,get,lambda x:None)
        self.assertEqual(len(calls),13)
        get,calls=mock('failure')
        with self.assertRaises(RuntimeError):execute('prepare','a'*40,'1.0.0+4','','',lambda *x:None,get,lambda x:None)
        self.assertEqual(len(calls),1)
    def test_unknown_run_no_retry(self):
        def get(url,data=None):
            if data:return {}
            return {'commit':{'sha':'a'*40}}
        with self.assertRaises(RuntimeError):execute('inspect','a'*40,'1.0.0+4','','',lambda *x:None,get,lambda x:None)
    def test_changed_main(self):
        with self.assertRaises(ValueError):
            execute('test','a'*40,'1.0.0+4','','',lambda *x:None,lambda p:{'commit':{'sha':'b'*40}})
