"""Fixed entry point for the private Mac runner. Credentials stay on this Mac."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    path=os.getenv('KATAMI_WORKER_CONFIG')
    if not path: raise SystemExit('Local worker configuration is missing')
    config=json.loads(Path(path).read_text())
    root=Path(config['engine_root'])
    for relative, expected in config['manifest'].items():
        file=root/relative
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=expected:
            raise SystemExit('Installed worker revision differs from the approved snapshot; update it locally before running')
    binary=Path(config['codex_bin'])
    if not binary.is_file():
        candidates=list((Path.home()/'.vscode/extensions').glob('openai.chatgpt-*/bin/macos-aarch64/codex'))
        if not candidates: raise SystemExit('Codex CLI unavailable; update the local worker configuration')
        binary=max(candidates,key=lambda p:p.stat().st_mtime)
    auth=Path(config['codex_home'])/'auth.json'
    mode=os.getenv('KATAMI_WORKER_MODE','enrich')
    if mode not in ('health','enrich'):raise SystemExit('Unsupported worker operation')
    if mode=='health':
        print('Local worker snapshot verified: '+config['source_revision'][:12])
        print('Codex CLI available: yes')
        print('Dedicated local profile signed in: '+('yes' if auth.is_file() else 'awaiting one-time sign-in'))
        print('Credentials supplied to GitHub: none')
        return
    if not auth.is_file(): raise SystemExit('Worker profile needs its one-time local Codex sign-in')
    credentials=json.loads(Path(config['database_file']).read_text())
    env={k:v for k,v in os.environ.items() if k in ('HOME','PATH','TMPDIR','LANG','LC_ALL','USER','LOGNAME','SSL_CERT_FILE','CODEX_CA_CERTIFICATE')}
    env.update(DATABASE_URL=credentials['DATABASE_URL'],DATABASE_URL_UNPOOLED=credentials['DATABASE_URL'],
               CODEX_HOME=config['codex_home'],CODEX_BIN=str(binary),ENRICHMENT_ENABLED='true',
               MAX_ENRICHMENTS_PER_RUN='3',MAX_ENRICHMENTS_PER_DAY='20',MAX_ENRICHMENTS_PER_MONTH='300',MAX_SOURCE_CHARS='16000')
    maximum=os.getenv('KATAMI_BATCH_SIZE','3')
    if maximum not in ('1','3'):raise SystemExit('Batch size must be 1 or 3')
    env['MAX_ENRICHMENTS_PER_RUN']=maximum
    python=config['python_bin']
    health=subprocess.run([python,str(root/'scripts/codex_health.py')],cwd=root,env=env,check=False)
    if health.returncode:raise SystemExit(health.returncode)
    command=[python,'-u',str(root/'worker.py'),'--enrich-only']
    caffeinate=shutil.which('caffeinate')
    if caffeinate:command=[caffeinate,'-i',*command]
    print('Local snapshot '+config['source_revision'][:12]+' / OAuth remains on this Mac',flush=True)
    raise SystemExit(subprocess.run(command,cwd=root,env=env,check=False).returncode)


if __name__=='__main__':main()
