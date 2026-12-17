"""Agent bridge. An unconfigured server only plans and reads."""
import json, os, re
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from control_plane import collect, release_plan, WORKFLOWS, REPO, ROOT
from pipeline import ROLES, SKILLS, assets, PILOT
from runner import plan,request

mcp=FastMCP('RoidNet Control Plane')
def portfolio():
    file=ROOT/'output/portfolio.json'
    if not file.is_file():
        raise RuntimeError('Generate the dated report with sync.py first')
    return json.loads(file.read_text())

@mcp.tool()
def get_pilot_status() -> dict:
    """Read current GitHub workflow inventory, not store availability."""
    return collect()

@mcp.tool()
def list_pilot_capabilities() -> dict:
    """Show the app ID, workflow names and whether test dispatch is enabled."""
    return dict(repo=REPO,workflows=WORKFLOWS,test_dispatch_enabled=os.getenv('ENABLE_PILOT_TESTS')=='1')

@mcp.tool()
def plan_release(platform:str='both')->dict:
    """Return a preview. No upload."""
    return release_plan(platform)

@mcp.tool()
def find_apps(query:str='',group:str='all',offset:int=0)->dict:
    """Search by Arabic, English or package. Groups: all, active, done, rest, missing_play."""
    p=portfolio()
    if group not in ('all','active','done','rest','missing_play') or offset<0:
        raise ValueError('invalid filter')
    result=[r for r in p['catalog'] if (group=='all' or r['group']==group or
        (group=='missing_play' and r.get('answers') and not r.get('play')))
        and any(query.casefold() in str(r.get(k,'')).casefold() for k in ['id','package','ar','name'])]
    return dict(observed_at=p['observed_at'],count=len(result),items=result[offset:offset+25])

@mcp.tool()
def task_contract(app_id:str,stage:str)->dict:
    """Resolve an app or a new project brief to its stages and required skills. No new repository is created."""
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]*',app_id) or '..' in app_id or stage not in SKILLS:
        raise ValueError('invalid app or stage')
    p=portfolio()
    row=next((r for r in p['catalog'] if r['id']==app_id),None)
    return dict(app=row or {'id':app_id,'status':'unregistered'},stage=stage,
        task=next(r[2] for r in ROLES if r[0]==stage),
        skills=[name+'/SKILL.md' for name in SKILLS[stage]],
        pilot_commit=p['app_sha'] if app_id==PILOT else None,
        blockers=p['issues']+p['visual_notes'] if app_id==PILOT else ['not audited'],
        publication_authorized=False)

@mcp.tool()
def get_pilot_evidence()->dict:
    """Dated provider observations, store-form discrepancies, tests and artwork checks."""
    p=portfolio()
    return {k:p.get(k) for k in ('app_sha','version','observed_at','checks','evidence','media','issues','visual_notes','metrics')}

@mcp.tool()
def plan_pilot_run(stage:str='prepare')->dict:
    """Inspect the exact stages, workflow filenames and inputs without running them."""
    if stage not in ('test','inspect','build','verify_art','prepare'):
        raise ValueError('unsupported stage')
    p=portfolio()
    return dict(sha=p['app_sha'],version=p['version'],steps=plan(stage,p['version']))

@mcp.tool()
def dispatch_pilot_tests(expected_sha:str)->dict:
    """Run the test stage only after owner opt-in. Requires pilot workflow on main."""
    if os.getenv('ENABLE_PILOT_TESTS')!='1' or not re.fullmatch('[a-f0-9]{40}',expected_sha):
        raise PermissionError('test dispatch disabled or missing reviewed SHA')
    p=portfolio()
    if p['app_sha']!=expected_sha or request('/branches/main')['commit']['sha']!=expected_sha:
        raise ValueError('refresh and review the snapshot')
    r=request('/actions/workflows/control-plane.yml/dispatches',
        {'ref':'main','inputs':{'stage':'test','version':p['version'],'commit':expected_sha}})
    if type(r.get('workflow_run_id'))!=int:
        raise RuntimeError('Check GitHub for an existing run before repeating')
    return {'workflow_run_id':r['workflow_run_id'],'submission':False}
if __name__=='__main__':
    mcp.run(transport='stdio')
