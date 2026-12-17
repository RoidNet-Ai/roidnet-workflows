"""Single-app orchestrator. The approved GitHub Actions entry point runs in the app repo."""
from __future__ import annotations
import argparse, json, os, re, time
from pathlib import Path
from urllib.request import Request, urlopen

REPO='RoidNet-Ai/islamicquiz'
API='https://api.github.com/repos/'+REPO
GROUPS={
 'inspect':['play_state','asc_state','revenuecat_align','admob_state','store_inspect'],
 'test':['gates','ci','ads','release_emulator','store_text_audit'],
 'verify_art':['store_art'],
 'build':['android_release','ios-build'],
 'draft_play':['play_upload','play_state'],
 'draft_apple':['ios_publish','asc_state'],
 'send_play':['play_send_review','play_state'],
 'send_apple':['asc_submit','asc_state']}
GROUPS['prepare']=GROUPS['test']+GROUPS['inspect']+GROUPS['verify_art']+GROUPS['build']
WRITES={'draft_play','draft_apple','send_play','send_apple'}

def plan(mode,version,build_id=''):
    if mode not in GROUPS or not re.fullmatch(r'\d+\.\d+\.\d+\+[1-9]\d*',version):
        raise ValueError('invalid mode or version')
    name,number=version.split('+')
    if mode.startswith('draft_') and not re.fullmatch('[1-9][0-9]*',str(build_id)):
        raise ValueError('explicit build run required')
    params={'store_text_audit':{'mode':'audit'},'revenuecat_align':{'mode':'inspect'},
            'store_art':{'mode':'verify','limit':'10','locales':'en-US,ar-SA','sets':'all','creative':False},
            'ios-build':{'build_name':name,'build_number':number},
            'play_upload':{'mode':'upload-draft','aab_run_id':str(build_id),'version_name':name,'version_code':number},
            'ios_publish':{'run_id':str(build_id),'version':name,'dry_run':False},
            'play_send_review':{'mode':'send','status':'keep'},'asc_submit':{'mode':'submit','version':name}}
    return [(w+'.yml',params.get(w,{})) for w in GROUPS[mode]]

def request(path,payload=None):
    token=os.environ['GH_TOKEN']
    req=Request(API+path,data=None if payload is None else json.dumps(payload).encode(),
                headers={'Accept':'application/vnd.github+json','Content-Type':'application/json',
                         'X-GitHub-Api-Version':'2026-03-10'})
    req.add_unredirected_header('Authorization','Bearer '+token)
    with urlopen(req,timeout=40) as r:
        return json.load(r)

def validate_build(mode,build_id,sha,get):
    wf,artifact=('android_release.yml','app-release-bundle') if mode=='draft_play' else ('ios-build.yml','ipa')
    run=get('/actions/runs/'+build_id)
    if (run.get('path')!='.github/workflows/'+wf or run.get('head_sha')!=sha or
        run.get('head_branch')!='main' or run.get('conclusion')!='success' or run.get('event')!='workflow_dispatch'):
        raise ValueError('build must be successful on the selected main commit')
    artifacts=get('/actions/runs/'+build_id+'/artifacts')['artifacts']
    if len([a for a in artifacts if a['name']==artifact and not a['expired'] and a['size_in_bytes']>0])!=1:
        raise ValueError('missing or ambiguous artifact')

def execute(mode,sha,version,build_id,approval,record,get=request,pause=time.sleep):
    stages=plan(mode,version,build_id)
    if not re.fullmatch('[a-f0-9]{40}',sha):
        raise ValueError('exact commit required')
    if mode in WRITES and approval!=f'{mode} {REPO} {sha} {version}'+(' '+build_id if mode.startswith('draft_') else ''):
        raise PermissionError('Missing release-specific owner approval')
    if mode.startswith('draft_'):
        validate_build(mode,build_id,sha,get)
    for wf,params in stages:
        if get('/branches/main')['commit']['sha']!=sha:
            raise ValueError('main changed. Start a new plan after review.')
        record(wf,'dispatching',None)
        result=get('/actions/workflows/'+wf+'/dispatches',{'ref':'main','inputs':params})
        run=result.get('workflow_run_id')
        if type(run)!=int or run<=0:
            raise RuntimeError('unknown dispatch outcome. Inspect Actions before any retry.')
        record(wf,'dispatched',run)
        for attempt in range(270):
            pause(15)
            state=get('/actions/runs/'+str(run))
            if state['head_sha']!=sha or state['path']!='.github/workflows/'+wf or state['head_branch']!='main':
                raise RuntimeError('unexpected child workflow identity')
            if state['status']=='completed':
                record(wf,state['conclusion'],run)
                if state['conclusion']!='success':
                    raise RuntimeError(wf+' failed. See child run.')
                break
        else:
            raise TimeoutError('inspect child before retry')
    record('pipeline','workflows_finished_store_unconfirmed',None)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=GROUPS)
    parser.add_argument('--version',required=True)
    parser.add_argument('--sha')
    parser.add_argument('--build-id',default='')
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    if not args.execute:
        print(json.dumps(plan(args.mode,args.version,args.build_id),indent=2))
        return
    if (os.getenv('GITHUB_REPOSITORY')!=REPO or os.getenv('GITHUB_REF')!='refs/heads/main'
        or os.getenv('GITHUB_SHA')!=args.sha or os.getenv('GITHUB_EVENT_NAME')!='workflow_dispatch'
        or os.getenv('GITHUB_RUN_ATTEMPT')!='1'):
        raise PermissionError('Only a fresh manual run on the pilot default branch is supported.')
    if not re.search('^version:\\s*'+re.escape(args.version)+r'\s*$',Path('pubspec.yaml').read_text(),re.M):
        raise ValueError('pubspec version mismatch')
    def record(workflow,state,run):
        row=f'{workflow} | {state} | '+(f'https://github.com/{REPO}/actions/runs/{run}' if run else '')
        print(row,flush=True)
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print('- '+row,file=f)
    execute(args.mode,args.sha,args.version,args.build_id,os.getenv('OWNER_APPROVAL',''),record)
if __name__=='__main__':
    main()
