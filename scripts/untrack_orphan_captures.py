#!/usr/bin/env python3
import json, os, re, subprocess, sys, shutil

REPOS = json.load(open('/workspace/clock-census/real-orphans.json'))
BASE = '/tmp/u'
TOKEN = '/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password'
ENV = dict(os.environ, GIT_ASKPASS='/tmp/askpass.sh', GIT_TERMINAL_PROMPT='0')
MSG = """test/goldens is build output, not source: untrack it and ignore it

The capture test writes this directory and nothing in the repo reads it - no compositor,
no matchesGoldenFile. The test's own comment already said it was excluded from git, which
is why nobody noticed that 8-30 PNGs per run were being committed.

Untracked, not deleted: the files stay on disk, the capture test regenerates them on
demand, and the ignore rule the comment always claimed now exists.

Evidence: roidnet-workflows reports/goldens-reader-side-2026-12-23/ (61 repos, 747 files)."""

def run(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=ENV)

RECEIPT = '/tmp/untrack-reviewed.json'

def main():
    args = sys.argv[1:]
    apply = '--apply' in args
    local = None
    if '--local' in args:
        local = args[args.index('--local') + 1]
        args = [a for a in args if a not in ('--local', local)]
    only = [a for a in args if not a.startswith('--')]
    reviewed = json.load(open(RECEIPT)) if os.path.exists(RECEIPT) else {}
    targets = [r for r in REPOS if not only or r in only]
    results = []
    for repo in targets:
        d = os.path.join(BASE, repo)
        if local:
            d = local  # test mode: operate on an existing clone, never push
        else:
            if os.path.isdir(d): shutil.rmtree(d)
            c = run(['git','clone','-q','--depth','1',f'https://github.com/RoidNet-Ai/{repo}',d], '/tmp')
            if c.returncode != 0:
                results.append((repo,'CLONE_FAIL',c.stderr.strip()[:120])); continue
        tracked = [l for l in run(['git','ls-files','test/goldens'],d).stdout.splitlines() if l.strip()]
        if not tracked:
            results.append((repo,'SKIP','no tracked files under test/goldens')); continue
        # writer
        writer = None
        for f in run(['git','ls-files','test'],d).stdout.splitlines():
            if not f.endswith('.dart'): continue
            t = open(os.path.join(d,f),encoding='utf-8',errors='replace').read()
            if 'test/goldens' in t and re.search(r'writeAsBytes|toByteData', t): writer = f; break
        if not writer:
            results.append((repo,'STOP','no test writes test/goldens in the clone')); continue
        # readers: code outside test/ naming the directory, or a comparison of it
        bad = []
        for f in run(['git','ls-files'],d).stdout.splitlines():
            if f.startswith(('test/','integration_test/')): continue
            if not re.search(r'\.(dart|py|sh|yml|yaml|rb|kt|swift|js)$', f): continue
            p = os.path.join(d,f)
            if not os.path.exists(p): continue
            t = open(p,encoding='utf-8',errors='replace').read()
            if 'goldens' in t: bad.append(f)
        for f in run(['git','ls-files','test'],d).stdout.splitlines():
            if not f.endswith('.dart'): continue
            t = open(os.path.join(d,f),encoding='utf-8',errors='replace').read()
            if 'matchesGoldenFile' in t and 'goldens' in t: bad.append(f+':compares')
        if bad:
            results.append((repo,'STOP','reader found in clone: '+', '.join(bad[:3]))); continue
        # act
        r = run(['git','rm','-r','--cached','test/goldens'],d)
        if r.returncode != 0:
            results.append((repo,'STOP','git rm failed: '+r.stderr.strip()[:100])); continue
        gi = os.path.join(d,'.gitignore')
        txt = open(gi,encoding='utf-8',errors='replace').read() if os.path.exists(gi) else ''
        if 'test/goldens' not in txt:
            with open(gi,'a',encoding='utf-8') as fh:
                fh.write(('\n' if txt and not txt.endswith('\n') else '') + '\n# Capture output: the screenshot test writes it, nothing in the repo reads it\ntest/goldens/\n')
        run(['git','add','-A'],d)
        staged = run(['git','diff','--cached','--stat'],d).stdout
        if not apply:
            print(f"DRY {repo}: {len(tracked)} files would be untracked\n{staged}", flush=True)
            reviewed[repo] = len(tracked)
            json.dump(reviewed, open(RECEIPT,'w'), indent=1)
            results.append((repo,'DRY',f"{len(tracked)} files, diff printed, nothing committed"))
            continue
        if reviewed.get(repo) != len(tracked):
            run(['git','reset','-q','--hard','HEAD'],d)  # leave the tree as we found it
            results.append((repo,'STOP','no matching dry run: run --dry-run and read the diff first')); continue
        run(['git','-c','user.email=agent@roidnet.ai','-c','user.name=Instinct','commit','-qm',MSG],d)
        stat = run(['git','show','--stat','--format=','HEAD'],d).stdout
        lines = [l for l in stat.splitlines() if '|' in l]
        unintended = [l for l in lines if 'test/goldens' not in l and '.gitignore' not in l]
        if unintended:
            results.append((repo,'STOP','unintended change in diff: '+'; '.join(unintended[:3]))); continue
        if local:
            results.append((repo,'PUSHED','local mode: committed but not pushed')); print(f"LOCAL {repo}: committed, not pushed", flush=True); continue
        p = run(['git','push','-q','origin','HEAD:main'],d)
        if p.returncode != 0:
            results.append((repo,'PUSH_FAIL',p.stderr.strip()[:150])); continue
        results.append((repo,'PUSHED',f"{len(tracked)} files untracked, stat lines {len(lines)}"))
        print(f"PUSHED {repo}: {len(tracked)} files, {len(lines)} stat lines", flush=True)
    print('\n=== SUMMARY')
    for r in results: print(' | '.join(r))
    print('pushed', sum(1 for r in results if r[1]=='PUSHED'), 'of', len(results))

if __name__ == '__main__':
    main()
