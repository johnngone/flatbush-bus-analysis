"""Poll across all hours, publish checkpoints, and dispatch a successor job.

GitHub cron is only a restart backstop. Secrets stay in runner memory.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import tracker

ROOT=tracker.ROOT
COLLECTOR='collect.yml'
PUBLISHER='update-and-deploy.yml'

class Service:
    def __init__(self):
        self.repo=os.environ['GITHUB_REPOSITORY']
        self.token=os.environ['GH_TOKEN']

    def api(self,path,body):
        for attempt in range(3):
            request=urllib.request.Request('https://api.github.com/repos/'+self.repo+path,
                data=json.dumps(body).encode(),method='POST',headers={
                    'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json',
                    'User-Agent':'Flatbush-Collector','Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(request,timeout=30) as response:
                    return response.status
            except urllib.error.HTTPError as e:
                if e.code<500 or attempt==2:
                    raise RuntimeError(f'GitHub operation failed (HTTP {e.code}).') from None
            except (OSError,ValueError):
                if attempt==2: raise RuntimeError('GitHub operation failed; credentials suppressed.') from None
            time.sleep(2*(attempt+1))

    def dispatch(self,workflow,inputs):
        self.api('/actions/workflows/'+workflow+'/dispatches',{'ref':'main','inputs':inputs})

    @staticmethod
    def command(*args):
        try:
            result=subprocess.run(args,cwd=ROOT,capture_output=True,timeout=120)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'{args[0]} operation timed out; command output suppressed.') from None
        if result.returncode:
            raise RuntimeError(f'{args[0]} operation failed; command output suppressed.')
        return result.stdout

    def checkpoint(self):
        path=ROOT/'data/collection.json'
        if path.exists():
            metadata=json.loads(path.read_text())
            metadata.update(mode='github-continuous',pollSeconds=30,publishMinutes=5,burstMinutes=None)
            tracker.atomic_json(path,metadata)
            tracker.publish_summary()
        self.command('git','add','data/days','data/collection.json','dist/data/hourly.json')
        self.command('git','add','-f','data/raw')
        # Check newly staged data, including exact secret values, BEFORE push.
        self.command(sys.executable,'scripts/check_privacy.py','--history')
        if not self.command('git','diff','--cached','--name-only').strip(): return
        self.command('git','-c','user.name=Flatbush Tracker','-c',
            'user.email=flatbush-tracker@users.noreply.github.com','commit','-m','Update continuous B41 observations')
        for attempt in range(3):
            self.command('git','pull','--rebase','origin','main')
            try:
                self.command('git','push','origin','HEAD:main')
                break
            except RuntimeError:
                if attempt==2: raise
                time.sleep(3)
        self.dispatch(PUBLISHER,{'collect':False})
        print('Observations saved; dashboard deployment requested.',flush=True)

    def run(self,budget_minutes=300):
        deadline=time.monotonic()+budget_minutes*60
        last_checkpoint=None
        dirty=False
        failures=0
        try:
            while deadline-time.monotonic()>=60:
                try:
                    # Short chunks allow checkpoints while reusing the poller
                    # that deduplicates and rebuilds the persisted daily file.
                    tracker.collect(minutes=1)
                except SystemExit:
                    failures+=1
                    if failures>=3: raise RuntimeError('Three collection chunks failed.') from None
                    print('::warning::MTA polling failed; retaining saved observations and retrying.',flush=True)
                    time.sleep(30)
                    continue
                failures=0
                dirty=True
                if last_checkpoint is None or time.monotonic()-last_checkpoint>=300:
                    self.checkpoint()
                    last_checkpoint=time.monotonic()
                    dirty=False
            if dirty: self.checkpoint()
        finally:
            # A workflow_dispatch event works with the job's GITHUB_TOKEN.
            # Single-writer concurrency holds the successor until we exit.
            self.dispatch(COLLECTOR,{'budget_minutes':'300'})
            print('Automatic successor dispatched.',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--budget-minutes',type=int,default=300)
    args=parser.parse_args()
    if not 2<=args.budget_minutes<=300: parser.error('budget must be 2–300 minutes')
    if not os.environ.get('MTA_BUSTIME_API_KEY'):
        raise SystemExit('Configure the MTA_BUSTIME_API_KEY repository secret before starting collection.')
    try:
        Service().run(args.budget_minutes)
    except (OSError,ValueError,RuntimeError,KeyError):
        raise SystemExit('Collector service failed. Sensitive request and command details were suppressed.') from None

if __name__=='__main__': main()
