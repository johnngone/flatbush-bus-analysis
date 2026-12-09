"""Check tracked files and optional reachable history without echoing private matches."""
import argparse
import gzip
from pathlib import Path
import re
import os
from urllib.parse import quote
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_EMAILS = {b'flatbush-tracker@users.noreply.github.com'}
EMAIL = re.compile(rb'[A-Za-z0-9_.+%\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
HOME_PATH = re.compile(rb'(?i)(?:[A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+|/(?:Users|home)/[A-Za-z0-9_.\-]+/)')
TOKEN = re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,})')
PRIVATE_KEY = re.compile(b'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?' + b'PRIVATE KEY-----')

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, stderr=subprocess.PIPE)

def issues(data):
    found=[]
    for name in ('MTA_BUSTIME_API_KEY','GH_TOKEN'):
        value=os.environ.get(name,'')
        if len(value)>=8 and any(candidate.encode() in data for candidate in (value,quote(value,safe=''))):
            found.append('configured secret value')
    if HOME_PATH.search(data): found.append('personal home-directory path')
    if any(m.group().lower() not in ALLOWED_EMAILS for m in EMAIL.finditer(data)):
        found.append('email address outside the automation allowlist')
    if TOKEN.search(data): found.append('possible access token')
    if PRIVATE_KEY.search(data): found.append('private key header')
    return found

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--history', action='store_true')
    args=parser.parse_args()
    failures=[]
    count=0
    # Scan exactly the staged snapshot that will be committed. This also works
    # in CI after checkout and includes files deliberately force-added to Git.
    for line in git('ls-files','--stage','-z').split(b'\0'):
        if not line: continue
        meta,name=line.split(b'\t',1)
        sha=meta.split()[1].decode()
        data=git('cat-file','blob',sha)
        if name.endswith(b'.gz'): data=gzip.decompress(data)
        for reason in issues(data): failures.append((name.decode(errors='replace'),reason))
        count+=1
    # Existing reachable commits are part of what a push makes public.
    try:
        identities=git('log','--all','--format=%ae%n%ce')
    except subprocess.CalledProcessError:
        identities=b''
    for email in identities.splitlines():
        if email and email.lower() not in ALLOWED_EMAILS:
            failures.append(('commit metadata','identity outside the automation allowlist'))
    if args.history and identities:
        objects=git('rev-list','--objects','--all').splitlines()
        for entry in objects:
            sha=entry.split(b' ',1)[0].decode()
            kind=git('cat-file','-t',sha).strip()
            if kind==b'blob':
                data=git('cat-file','blob',sha)
                if data.startswith(b'\x1f\x8b'): data=gzip.decompress(data)
                for reason in issues(data): failures.append(('historical blob '+sha[:12],reason))
            elif kind==b'commit':
                for reason in issues(git('cat-file','commit',sha)):
                    failures.append(('commit '+sha[:12],reason))
    if failures:
        for name,reason in sorted(set(failures)):
            print(f'Privacy check failed: {name}: {reason}',file=sys.stderr)
        raise SystemExit(1)
    print(f'Privacy check passed: {count} tracked files, bot commit identities'+', reachable history' * args.history+'.')

if __name__=='__main__': main()
