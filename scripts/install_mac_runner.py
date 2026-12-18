"""Register the official GitHub runner only to the private scheduling repo."""
import hashlib
import json
import os
import plistlib
import subprocess
import tarfile
import urllib.request
from pathlib import Path

BASE=Path.home()/'Library/Application Support/Katami Signal'
REPO='Lean-Hackman/katami-signal-worker'


def github(*args):
    result=subprocess.run(['gh','api',*args],capture_output=True,text=True,check=True)
    return json.loads(result.stdout)


def checked(command,**kwargs):
    result=subprocess.run(command,capture_output=True,text=True,**kwargs)
    if result.returncode:
        raise SystemExit('Runner setup step failed: '+Path(command[0]).name+' '+(command[1] if len(command)>1 else ''))
    return result


def main():
    if not github('repos/'+REPO)['private']:raise SystemExit('Refusing to register this Mac to a public repository')
    runner=BASE/'runner';runner.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not (runner/'config.sh').exists():
        packages=github('repos/'+REPO+'/actions/runners/downloads')
        package=next(p for p in packages if p['os']=='osx' and p['architecture']=='arm64')
        url=package['download_url'];expected=package.get('sha256_checksum','')
        if not url.startswith('https://github.com/actions/runner/releases/download/') or len(expected)!=64:
            raise SystemExit('Official runner download metadata could not be verified')
        archive=BASE/'runner-download.tar.gz'
        digest=hashlib.sha256()
        with urllib.request.urlopen(url,timeout=60) as response,archive.open('wb') as out:
            while chunk:=response.read(1024*1024):out.write(chunk);digest.update(chunk)
        if digest.hexdigest()!=expected:raise SystemExit('Runner package checksum mismatch')
        with tarfile.open(archive) as bundle:bundle.extractall(runner,filter='data')
        archive.unlink()
        print('Official Apple Silicon runner downloaded and checksum verified')
    if (runner/'.runner').exists():
        metadata=json.loads((runner/'.runner').read_text())
        if metadata.get('gitHubUrl','').rstrip('/')!='https://github.com/'+REPO:
            raise SystemExit('Existing runner points to another repository')
    else:
        registration=github('-X','POST','repos/'+REPO+'/actions/runners/registration-token')
        checked([str(runner/'config.sh'),'--unattended','--url','https://github.com/'+REPO,
                 '--token',registration['token'],'--name','katami-signal-mac','--labels','signal-enrichment','--work','_work'],cwd=runner)
        print('Mac runner registered only to the private scheduling repository')
    if not (runner/'.service').exists():checked([str(runner/'svc.sh'),'install'],cwd=runner)
    label=(runner/'.service').read_text().strip()
    plist=Path.home()/'Library/LaunchAgents'/f'{label}.plist'
    data=plistlib.loads(plist.read_bytes())
    data.setdefault('EnvironmentVariables',{}).update(KATAMI_WORKER_RUN=str(BASE/'run-enrichment.sh'),
                                                    KATAMI_WORKER_CONFIG=str(BASE/'worker.json'),
                                                    PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
    plist.write_bytes(plistlib.dumps(data));plist.chmod(0o600)
    print('Login service installed with the fixed local worker entry point')
    print('Service is installed but will be started after the clean Codex profile is authenticated')


if __name__=='__main__':main()
