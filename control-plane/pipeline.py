"""Portfolio reconciliation and strict one-app checks. Nothing here publishes."""
import base64, csv, hashlib, json, plistlib, re, struct, sys
from collections import Counter
from pathlib import Path
from control_plane import normalize, render, REPO

PILOT='islamicquiz'
PACKAGE='com.roidnet.islamicquiz'
TEMPLATE='c8ef9490d1942e07053727603f444f8b8068d3a358c37f83dcbbd44cb3164b57'
SOURCES={'rules':'provided by the authorized agent'}
ROLES=[
 ('research','بحث المنافسين والكلمات','تحديد السوق و10 إلى 20 كلمة، مع أدلة على الطلب ونقاط ضعف المنافسين.'),
 ('build','تطوير التطبيق','تثبيت هوية الحزمة والنسخة، مراجعة AppConfig والترجمة وRTL واختبارات Flutter.'),
 ('billing','الإعلانات والمشتريات','مطابقة وحدات AdMob ومنتجات المتجر مع RevenueCat والتحقق من إزالة الإعلانات بعد الشراء.'),
 ('quality','فحص النسخة','مطابقة نتائج CI وGates مع آخر تعديل في الفرع الرئيسي.'),
 ('listing','نصوص المتجر والصور','لقطات حقيقية ومختلفة لكل لغة، فحص بصري مقابل المنافسين ومراجعة الوصف والوسوم.'),
 ('forms','أجوبة المتاجر','مطابقة التصريحات مع الكود وإفصاحات SDK وملفات الخصوصية. تمييز الحقول التي تحتاج خطوة يدوية.'),
 ('release','تجهيز الإصدار','بعد الموافقة على النسخة، تجهيز المسودة وفحص Apple وPlay كل على حدة.'),
 ('verify','متابعة النشر','مطابقة رقم الإصدار وحالة كل متجر بعد الإرسال.')]
SKILLS={'research':['flutter-android-store-listing','flutter-ios-store-listing'],
        'build':['flutter'],'billing':['admob-integration','flutter'],
        'quality':['flutter-review'], 'listing':['store-screenshot-prompts','flutter-android-store-listing','flutter-ios-store-listing'],
        'forms':['flutter-review','flutter-android-store-listing','flutter-ios-store-listing'],
        'release':['flutter-review'],'verify':['flutter-review']}

def assets():
    for lang,play,ios in [('ar','ar','ar-SA'),('en','en-US','en-US')]:
        a=f'fastlane/metadata/android/{play}/images/'
        b=f'fastlane/screenshots/{ios}/designed/'
        for kind,count,pattern,dims in [
            ('play',8,a+'phoneScreenshots/designed/{:02}.png',[(1080,1920)]),
            ('feature',1,a+'featureGraphic.png',[(1024,500)]),
            ('iphone',10,b+'{:02}.png',[(1320,2868),(1290,2796)]),
            ('header',1,b+'header-3840x1646.png',[(3840,1646)]),
            ('search',1,b+'search-3840x2560.png',[(3840,2560)])]:
            for i in range(1,count+1):
                yield dict(lang=lang,kind=kind,index=i,path=pattern.format(i),allowed=dims)

def reconcile(index,rest,active):
    ids={}
    for row in rest:
        if row['id'] in ids:
            raise ValueError('duplicate backlog identity')
        ids[row['id']]=dict(row,group='rest')
    for row in index:
        key=row['id']
        if key in ids and (ids[key]['package']!=row['package'] or ids[key]['group']!='rest'):
            raise ValueError('identity collision '+key)
        current=key in active
        ids[key]=dict(row,group='active' if current else 'done',
                      duplicate=key in ids,conflict='current' in row and current!=row['current'])
    if len({r['package'] for r in ids.values()})!=len(ids):
        raise ValueError('package assigned to two IDs')
    for k in ids:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',k) or '..' in k:
            raise ValueError('unexpected identifier')
    return sorted(ids.values(),key=lambda r:(r['id']!=PILOT, r['group']!='active', r['group']=='rest',r['id']))

def dataurl(raw,kind):
    return 'data:'+kind+';base64,'+base64.b64encode(raw).decode()

def check_media(root,files):
    all_items=list(assets())
    used=Counter(files.get(a['path'],{}).get('sha') for a in all_items)
    for a in all_items:
        entry=files.get(a['path'],{})
        sha=entry.get('sha')
        a['valid']=False
        allowed=a.pop('allowed')
        if not sha or not re.fullmatch('[0-9a-f]{40}',sha):
            a['problem']='missing'
            continue
        p=root/'media'/sha
        if not p.is_file():
            a['problem']='unread'
            continue
        raw=p.read_bytes()
        if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=sha:
            raise ValueError('Git object mismatch')
        if raw[:8]!=b'\x89PNG\r\n\x1a\n' or raw[12:16]!=b'IHDR' or len(raw)<33 or raw[-8:-4]!=b'IEND':
            a['problem']='png'
            continue
        dims=struct.unpack('>II',raw[16:24])
        a.update(width=dims[0],height=dims[1],sha=sha,image=dataurl(raw,'image/png'))
        if used[sha]>1:
            a['problem']='duplicate'
        elif dims not in allowed:
            a['problem']='size'
        else:
            a['valid']=True
    return all_items

def check_form(form):
    flags=[]
    if not form.get('playAnswers'):
        flags.append('أجوبة Google Play التفصيلية ناقصة')
    if not form.get('appPrivacy'):
        flags.append('أجوبة Apple ناقصة')
    if not form.get('dataSafetyCsv'):
        flags.append('ملف Data Safety ناقص')
    category=(form.get('playCat') or form.get('playCategoryRecommendation') or '').lower()
    for term,field,label in [('health','healthDeclaration','الصحة'),('finance','financeDeclaration','المال')]:
        if term in category and not form.get(field):
            flags.append('إقرار '+label+' غير موثّق')
            form[field]='غير موثّق، يحتاج مراجعة'
    return flags

def build(root):
    load=lambda n:json.loads((root/n).read_text())
    app,dash,runs=load('app.json'),load('dash.json'),load('runs.json')
    for tree,repo in [(app,'islamicquiz'),(dash,'roidnet-dashboard')]:
        if tree.get('truncated') or not re.fullmatch('[0-9a-f]{40}',tree['sha']) or '/'+repo+'/git/trees/' not in tree['url'].lower():
            raise ValueError('unverified source tree')
    template=(root/'answers.html').read_bytes()
    if hashlib.sha256(template).hexdigest()!=TEMPLATE:
        raise ValueError('review changed answer template before embedding')
    source=(root/'board.html').read_text()
    match=re.search(r'const\s+CUR\s*=\s*(\[.*?\])\s*;',source,re.S)
    if not match:
        raise ValueError('active list not found')
    index,rest=load('index.json'),load('all.json')
    catalog=reconcile(index,rest,set(json.loads(match[1])))
    forms=load('forms.json')
    if set(forms)!={r['id'] for r in index}:
        raise ValueError('form index changed')
    for row in catalog:
        key=row['id']
        if key not in forms:
            continue
        form=forms[key]
        if form['id']!=key or form.get('package',form.get('bundle'))!=row['package']:
            raise ValueError('form identity '+key)
        path=root/'csv'/(key+'.csv')
        if form.pop('dataSafetyCsv',None) and path.is_file():
            with path.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.reader(f)
                if next(reader,[])[:3]!=['Question ID (machine readable)','Response ID (machine readable)','Response value'] or not next(reader,None):
                    raise ValueError('CSV format '+key)
            form['dataSafetyCsv']=dataurl(path.read_bytes(),'text/csv')
        row['warnings']=check_form(form)
        row['play']=bool(form.get('playAnswers'))
        row['answers']=True
    pilot=forms[PILOT]
    version=re.search(r'^version:\s*([^\s]+)',(root/'pubspec.yaml').read_text(),re.M)[1]
    android=re.search(r'applicationId\s*=\s*"([^"]+)"',(root/'build.gradle.kts').read_text())[1]
    ios=set(re.findall(r'PRODUCT_BUNDLE_IDENTIFIER = ([^;]+);',(root/'project.txt').read_text()))
    if android!=PACKAGE or PACKAGE not in ios or pilot['package']!=PACKAGE or pilot['bundle']!=PACKAGE:
        raise ValueError('package identity mismatch')
    issues=[]
    if pilot.get('version')!=version:
        issues.append('رقم النسخة في الأجوبة يختلف عن الكود')
    privacy=plistlib.loads((root/'privacy.plist').read_bytes())
    data={r['NSPrivacyCollectedDataType'].removeprefix('NSPrivacyCollectedDataType'):r for r in privacy['NSPrivacyCollectedDataTypes']}
    safety=(root/'data-safety.md').read_text()
    sheet=json.dumps(pilot.get('appPrivacy',{}))
    if 'Data linked to you: Purchases' in safety and data.get('PurchaseHistory',{}).get('NSPrivacyCollectedDataTypeLinked') is False:
        issues.append('سجل المشتريات مرتبط بالمستخدم في data-safety.md وغير مرتبط في PrivacyInfo.xcprivacy. راجع إعدادات RevenueCat قبل اعتماد الإجابة.')
    if 'Coarse Location' in sheet and 'CoarseLocation' not in data:
        issues.append('الموقع التقريبي مذكور في أجوبة Apple ولا يظهر في بيان التطبيق. تحقّق من بيانات حزم الإعلانات أيضاً.')
    files={e['path']:e for e in app['tree'] if e['type']=='blob'}
    media=check_media(root,files)
    wf=[dict(name=p.split('/')[-1],type='file') for p in files if p.startswith('.github/workflows/') and p.endswith(('.yml','.yaml'))]
    snap=normalize({'full_name':REPO},wf,runs)
    checks={}
    for name in ('ci','gates','ads','release_emulator'):
        run=next((r for r in runs['workflow_runs'] if r.get('head_sha')==app['sha'] and r.get('path')=='.github/workflows/'+name+'.yml'),None)
        checks[name]=(run.get('conclusion') or run.get('status')) if run else 'unobserved'
    snap.update(evidence=load('observations.json') if (root/'observations.json').exists() else {},catalog=catalog,raw_count=len(index)+len(rest),checks=checks,app_sha=app['sha'],dash_sha=dash['sha'],
                version=version,sources=SOURCES,roles=ROLES,skills=SKILLS,issues=issues,media=media,forms=forms,
                answer_template=template.decode(),ready_to_publish=False,
                visual_notes=['تتداخل النجوم مع سطر عدد الأسئلة في الصورة الترويجية العربية.'] if any(a.get('sha','').startswith('a7d62d4cbd77') for a in media) else [])
    return snap

def write(data,out):
    out.mkdir(parents=True,exist_ok=True)
    render(data,out/'index.html')
    small={k:v for k,v in data.items() if k not in ('forms','answer_template','media')}
    small['media']=[{k:v for k,v in a.items() if k!='image'} for a in data['media']]
    (out/'portfolio.json').write_text(json.dumps(small,ensure_ascii=False,indent=2))
    print(len(data['catalog']),'apps,',len(data['forms']),'sheets,',sum(x['valid'] for x in data['media']),'valid image files')

if __name__=='__main__':
    write(build(Path(sys.argv[1])),Path('output'))
