"""Extract only non-secret numeric observations. Never store or print raw service logs."""
import json, os, re
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from control_plane import API

TARGETS={'admob':['admob_state.yml','admob_provision.yml'],'rc':['revenuecat_align.yml'],
         'play':['play_state.yml'],'asc':['asc_state.yml'],'gates':['gates.yml'],
         'ascfail':['asc_submit.yml'],'store':['store_inspect.yml']}

def extract(key,log):
    values=[]
    patterns={
      'asc':r'^(?:VERSION [0-9.]+ [A-Z_]+|SCREENSHOT_SET [a-zA-Z-]+ APP_[A-Z0-9_]+ count= ?\d+)',
      'play':r'^(?:TRACK production \[\(\x27[a-zA-Z]+\x27|IMAGE [a-zA-Z-]+ phoneScreenshots 200 count= ?\d+)',
      'rc':r'^(?:PRODUCTS \d+|(?:app_store|play_store) [a-z0-9_.:-]+ [a-z_]+ [a-z_]+)',
      'admob':r'^(?:FINAL_UNITS_COUNT|TARGET_ADUNITS_COUNT) (?:ANDROID|IOS) \d+',
      'gates':r'^(?:🎉 )?\d+ tests passed(?:, \d+ skipped)?',
      'store':r'^(?:PLAY|APPLE) (?:sub|iap|otp) [a-z_]+ [a-zA-Z_-]+'}
    for raw in log.splitlines():
        line=re.sub(r'^\d{4}-\d\d-\d\dT\S+Z\s*','',raw).strip()
        if key=='ascfail':
            values.extend(re.findall(r'STATE_ERROR\.(?:APP_DATA_USAGES_REQUIRED|PPM\.compliance\.form\.[A-Z0-9_]+)',line))
        else:
            m=re.match(patterns[key],line)
            if m:values.append(m[0].replace('TARGET_ADUNITS_COUNT','FINAL_UNITS_COUNT'))
    return values[:80]

def fetch(path):
    req=Request(API+path,headers={'Accept':'application/vnd.github+json','User-Agent':'RoidNet'})
    token=os.getenv('PILOT_ACTIONS_READ') or os.getenv('ROIDNET_GITHUB_READ_TOKEN')
    if token:req.add_unredirected_header('Authorization','Bearer '+token)
    with urlopen(req,timeout=20) as r:
        if path.endswith('/logs'):return r.read(8000000).decode('utf-8','replace')
        return json.load(r)

def collect_evidence():
    out={}
    for k,names in TARGETS.items():
        for name in names:
            try:
                status='failure' if k=='ascfail' else 'success'
                rs=fetch('/actions/workflows/'+name+'/runs?branch=main&status='+status+'&per_page=1')
                if not rs.get('workflow_runs'):continue
                r=rs['workflow_runs'][0]
                if r['path']!='.github/workflows/'+name or r['head_repository']['full_name'].lower()!='roidnet-ai/islamicquiz':continue
                jobs=fetch('/actions/runs/'+str(int(r['id']))+'/jobs')['jobs']
                observations=[]
                for job in jobs[:3]:
                    observations.extend(extract(k,fetch('/actions/jobs/'+str(int(job['id']))+'/logs')))
                if observations:
                    out[k]=dict(run_id=r['id'],head_sha=r['head_sha'],created_at=r['created_at'],conclusion=status,observations=observations)
                    break
            except (HTTPError,URLError,TimeoutError,ValueError,KeyError,TypeError):
                continue
    return out
