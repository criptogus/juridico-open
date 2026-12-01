"""Plan an update without executing upstream files. Run from repository root."""
import json
import subprocess
import sys
from pathlib import Path

UPSTREAM='https://github.com/ctresb/leis.git'
def git(repo, *args):
    return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()

def plan_update(repo: Path, old_sha: str, new_sha: str) -> dict:
    if old_sha == new_sha:
        return {}
    subprocess.run(['git','-C',str(repo),'merge-base','--is-ancestor',old_sha,new_sha],check=True)
    records=git(repo,'diff','--name-status',old_sha,new_sha).splitlines()
    counts={'added':0,'modified':0,'deleted':0}
    for record in records:
        status=record.split('\t')[0]
        counts[{'A':'added','D':'deleted'}.get(status,'modified')]+=1
    return {'old_sha':old_sha,'new_sha':new_sha,'changes':counts}

def main():
    repo=Path('data/leis')
    if git(repo,'remote','get-url','origin') != UPSTREAM:
        raise ValueError('Unexpected upstream URL')
    old=git(Path('.'),'rev-parse','HEAD:data/leis')
    # Fetch history to establish ancestry, but never checkout upstream code.
    subprocess.run(['git','-C',str(repo),'fetch','--filter=blob:none','origin','main'],check=True)
    if git(repo,'rev-parse','--is-shallow-repository')=='true':
        subprocess.run(['git','-C',str(repo),'fetch','--unshallow','--filter=blob:none','origin','main'],check=True)
    new=git(repo,'rev-parse','FETCH_HEAD')
    report=plan_update(repo,old,new)
    if report:
        subprocess.run(['git','update-index','--cacheinfo',f'160000,{new},data/leis'],check=True)
    Path('.cache').mkdir(exist_ok=True)
    Path('.cache/sync-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
    return 0
if __name__=='__main__':
    try: sys.exit(main())
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(f'Update refused: {exc}',file=sys.stderr);sys.exit(1)
