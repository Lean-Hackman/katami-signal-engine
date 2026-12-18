"""Register the official GitHub runner only to the private scheduling repo."""
import hashlib
import json
import os
import plistlib
import subprocess
import tarfile
from pathlib import Path

BASE=Path.home()/'Library/Application Support/Katami Signal'
RUNNER=Path.home()/'Library/katami-signal-runner'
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
    runner=RUNNER;runner.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not (runner/'config.sh').exists():
        packages=github('repos/'+REPO+'/actions/runners/downloads')
        # Newly created private repos can return an empty distribution list.
        # This fallback retrieves official package metadata only; registration stays private.
        if not packages:
            packages=github('repos/Lean-Hackman/katami-signal-engine/actions/runners/downloads')
        package=next((p for p in packages if p['os']=='osx' and p['architecture']=='arm64'),None)
        if not package:raise SystemExit('Official Apple Silicon runner package is not available yet')
        url=package['download_url'];expected=package.get('sha256_checksum','')
        if not url.startswith('https://github.com/actions/runner/releases/download/') or len(expected)!=64:
            raise SystemExit('Official runner download metadata could not be verified')
        archive=BASE/'runner-download.tar.gz'
        checked(['/usr/bin/curl','--fail','--location','--silent','--show-error','--retry','3','--output',str(archive),url])
        with archive.open('rb') as file:digest=hashlib.file_digest(file,'sha256').hexdigest()
        if digest!=expected:raise SystemExit('Runner package checksum mismatch')
        with tarfile.open(archive) as bundle:bundle.extractall(runner,filter='data')
        archive.unlink()
        print('Official Apple Silicon runner downloaded and checksum verified')
    if (runner/'.runner').exists():
        metadata=json.loads((runner/'.runner').read_text(encoding='utf-8-sig'))
        if metadata.get('gitHubUrl','').rstrip('/').lower()!=('https://github.com/'+REPO).lower():
            raise SystemExit('Existing runner points to another repository')
    else:
        registration=github('-X','POST','repos/'+REPO+'/actions/runners/registration-token')
        checked([str(runner/'config.sh'),'--unattended','--url','https://github.com/'+REPO,
                 '--token',registration['token'],'--name','katami-signal-mac','--labels','signal-enrichment','--work','_work'],cwd=runner)
        print('Mac runner registered only to the private scheduling repository')
    if not (runner/'.service').exists():checked([str(runner/'svc.sh'),'install'],cwd=runner)
    label=(runner/'.service').read_text().strip()
    reference=Path(label)
    filename=label if label.endswith('.plist') else label+'.plist'
    agents=Path.home()/'Library/LaunchAgents'
    plist=reference if reference.is_absolute() else agents/filename
    if plist.parent.resolve()!=agents.resolve() or not plist.name.startswith('actions.runner.'):
        raise SystemExit('Unexpected runner service location')
    data=plistlib.loads(plist.read_bytes())
    data.setdefault('EnvironmentVariables',{}).update(KATAMI_WORKER_RUN=str(BASE/'run-enrichment.sh'),
                                                    KATAMI_WORKER_CONFIG=str(BASE/'worker.json'),
                                                    PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
    plist.write_bytes(plistlib.dumps(data));plist.chmod(0o600)
    print('Login service installed with the fixed local worker entry point')
    print('Service is installed but will be started after the clean Codex profile is authenticated')


if __name__=='__main__':main()
