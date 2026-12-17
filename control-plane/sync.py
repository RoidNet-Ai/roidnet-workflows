"""Read two fixed public repositories, pinning all file reads to commits."""
import base64, concurrent.futures, json, os, re, sys, tempfile
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import quote
from pipeline import assets, build, write
from evidence import collect_evidence

APP = 'islamicquiz'
DASH = 'roidnet-dashboard'
TARGETS = {'pubspec.yaml':'pubspec.yaml', 'android/app/build.gradle.kts':'build.gradle.kts',
           'ios/Runner.xcodeproj/project.pbxproj':'project.txt',
           'ios/Runner/PrivacyInfo.xcprivacy':'privacy.plist',
           'docs/store/data-safety.md':'data-safety.md', 'docs/store/store-forms.md':'store-forms.md'}
FIELDS = 'id ar name package bundle version privacy terms dataSafetyCsv appPrivacy playType playCat playCategoryRecommendation playAnswers playTags tags healthDeclaration financeDeclaration'.split()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def read(repo, path):
    if repo not in (APP, DASH) or not path.startswith('/') or '..' in path:
        raise ValueError('unexpected GitHub request')
    req = Request('https://api.github.com/repos/RoidNet-Ai/' + repo + path,
                  headers={'Accept':'application/vnd.github+json','User-Agent':'RoidNet-Pilot'})
    token = os.getenv('ROIDNET_GITHUB_READ_TOKEN')
    if token:
        req.add_unredirected_header('Authorization', 'Bearer ' + token)
    with build_opener(NoRedirect()).open(req,timeout=35) as r:
        return json.load(r)

def fetch(root):
    trees = {}
    for repo, name in [(DASH,'dash'),(APP,'app')]:
        tree=read(repo,'/git/trees/main?recursive=1')
        if tree.get('truncated') or not re.fullmatch('[0-9a-f]{40}', tree['sha']):
            raise ValueError('incomplete Git tree')
        trees[repo]=tree
        (root/(name+'.json')).write_text(json.dumps(tree))
    def blob(repo,path):
        sha=trees[repo]['sha']
        r=read(repo,'/contents/'+quote(path)+'?ref='+sha)
        if r['encoding']!='base64' or r['type']!='file':
            raise ValueError('unexpected GitHub content')
        return base64.b64decode(r['content'])
    for path, name in [('apps/data/index.json','index.json'),('apps/data/all.json','all.json'),
                       ('apps/index.html','answers.html'),('index.html','board.html')]:
        (root/name).write_bytes(blob(DASH,path))
    for path,name in TARGETS.items():
        (root/name).write_bytes(blob(APP,path))
    (root/'runs.json').write_text(json.dumps(read(APP,'/actions/runs?per_page=50')))
    (root/'csv').mkdir()
    (root/'media').mkdir()
    def form(item):
        key=item['id']
        if not re.fullmatch(r'[A-Za-z0-9][\w.-]*',key) or '..' in key:
            raise ValueError('invalid app id')
        d=json.loads(blob(DASH,'apps/data/'+key+'.json'))
        if d.get('dataSafetyCsv'):
            (root/'csv'/(key+'.csv')).write_bytes(blob(DASH,'apps/data-safety/'+key+'.csv'))
        return key,{k:d[k] for k in FIELDS if k in d}
    files={v['path']:v for v in trees[APP]['tree']}
    def media(item):
        path=item['path']
        if path in files:
            (root/'media'/files[path]['sha']).write_bytes(blob(APP,path))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        forms=dict(pool.map(form,json.loads((root/'index.json').read_text())))
        list(pool.map(media,assets()))
    (root/'observations.json').write_text(json.dumps(collect_evidence()))
    (root/'forms.json').write_text(json.dumps(forms,ensure_ascii=False))

if __name__=='__main__':
    try:
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            fetch(root)
            write(build(root),Path('output'))
    except HTTPError as e:
        sys.exit(f'GitHub read failed ({e.code}). Check read access or rate limits. No new snapshot.')
