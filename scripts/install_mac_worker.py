"""Install a reviewed worker snapshot and clean Codex profile on this Mac."""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
BASE=Path.home()/'Library/Application Support/Katami Signal'
FILES=['worker.py','requirements.txt','sql/schema.sql','engine/__init__.py','engine/db.py','engine/models.py',
       'engine/ingest.py','engine/enrich.py','engine/connections.py','scripts/codex_health.py','scripts/mac_worker.py']


def main():
    if sys.platform!='darwin':raise SystemExit('This installer is for macOS')
    binary=shutil.which('codex')
    if not binary:raise SystemExit('Install Codex CLI before configuring this worker')
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    environment={}
    for line in (ROOT/'.env.local').read_text().splitlines():
        if line.startswith(('DATABASE_URL=','DATABASE_URL_UNPOOLED=')):
            key,value=line.split('=',1);environment[key]=json.loads(value) if value.startswith('"') else value
    url=environment.get('DATABASE_URL_UNPOOLED') or environment.get('DATABASE_URL')
    if not url:raise SystemExit('Local Neon configuration is missing')
    BASE.mkdir(parents=True,exist_ok=True,mode=0o700);BASE.chmod(0o700)
    engine=BASE/'engine';engine.mkdir(exist_ok=True,mode=0o700)
    manifest={}
    for relative in FILES:
        data=subprocess.check_output(['git','show',revision+':'+relative],cwd=ROOT)
        target=engine/relative;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data);manifest[relative]=hashlib.sha256(data).hexdigest()
    venv=BASE/'venv'
    if not (venv/'bin/python').exists():subprocess.run([sys.executable,'-m','venv',str(venv)],check=True)
    python=venv/'bin/python'
    result=subprocess.run([str(python),'-m','pip','install','--disable-pip-version-check','--no-cache-dir','-r',str(engine/'requirements.txt')],capture_output=True,text=True)
    if result.returncode:raise SystemExit('Worker dependency installation failed; inspect the local Python environment')
    profile=BASE/'codex-home';profile.mkdir(exist_ok=True,mode=0o700);profile.chmod(0o700)
    settings=profile/'config.toml'
    if not settings.exists():
        settings.write_text('cli_auth_credentials_store = "file"\npersonality = "none"\nproject_doc_max_bytes = 0\nweb_search = "disabled"\n')
        settings.chmod(0o600)
    db=BASE/'database.json';db.write_text(json.dumps({'DATABASE_URL':url}));db.chmod(0o600)
    config=BASE/'worker.json'
    config.write_text(json.dumps({'engine_root':str(engine),'python_bin':str(python),'codex_home':str(profile),
                                 'codex_bin':binary,'database_file':str(db),'source_revision':revision,'manifest':manifest},indent=2))
    config.chmod(0o600)
    run=BASE/'run-enrichment.sh'
    run.write_text('#!/bin/bash\nset -euo pipefail\nexport KATAMI_WORKER_CONFIG='+shlex.quote(str(config))+'\nexec '+shlex.quote(str(python))+' '+shlex.quote(str(engine/'scripts/mac_worker.py'))+'\n')
    run.chmod(0o700)
    print('Installed pinned local worker: '+revision[:12])
    print('Clean local profile: '+('already signed in' if (profile/'auth.json').exists() else 'one-time Codex sign-in required'))
    print('Database credentials stored locally with owner-only permissions')


if __name__=='__main__':main()
