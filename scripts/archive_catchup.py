"""Bounded historical catch-up controller for GitHub-hosted runners; no inference."""
import argparse
import os
import subprocess
import sys
import time
from datetime import date
from engine.db import Database


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--since',type=date.fromisoformat,default=date(1994,1,1))
    parser.add_argument('--hours',type=float,default=5)
    args=parser.parse_args()
    if not 1994<=args.since.year<=date.today().year or not 0<args.hours<=5:
        parser.error('Invalid historical floor or runtime')
    stop=time.monotonic()+args.hours*3600
    env={**os.environ,'ENRICHMENT_ENABLED':'false'}
    while time.monotonic()<stop:
        pending=[]
        db=Database()
        try:
            db.initialize()
            for source in ('sec','federal_register'):
                saved=db.state('archive.'+source+'.next_day')
                if db.state('archive.'+source+'.paused')=='storage_limit':
                    print('Historical import paused at storage budget; checkpoints retained',flush=True)
                    return
                if saved is None or date.fromisoformat(saved)>=args.since:pending.append(source)
        finally:db.close()
        if not pending:
            print('Historical checkpoints reached requested floor',flush=True)
            return
        for source in pending:
            remaining=int(stop-time.monotonic())
            if remaining<40:return
            command=[sys.executable,'-u','backfill.py','--source',source,'--since',str(args.since),'--limit','2000',
                     '--max-seconds',str(min(300,remaining-10)),'--max-db-mib',os.getenv('ARCHIVE_MAX_DB_MIB','400')]
            result=subprocess.run(command,env=env,check=False,timeout=min(360,remaining))
            if result.returncode:raise SystemExit(result.returncode)
        time.sleep(5)
    print('Catch-up time budget reached; next run resumes saved checkpoints',flush=True)


if __name__=='__main__':main()
