"""Resume historical acquisition by publication day; never invokes a model."""
import argparse
import os
import time
from datetime import date, datetime, timedelta, timezone
from engine.db import Database
from engine.ingest import Sources
from engine.models import gate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', choices=['all','sec','federal_register'], default='all')
    parser.add_argument('--days', type=int, default=30)
    parser.add_argument('--limit', type=int, default=300, help='Maximum new records per source per invocation')
    parser.add_argument('--max-seconds', type=int, default=480)
    args = parser.parse_args()
    if not 1<=args.days<=3650 or not 1<=args.limit<=2000:
        parser.error('days must be 1–3650; limit must be 1–2000')
    db = Database()
    db.initialize()
    if db.postgres and not db.execute('SELECT pg_try_advisory_lock(73494021) AS acquired').fetchone()['acquired']:
        db.close()
        print('Another worker is active; checkpoints retained')
        return
    identity = os.getenv('EDGAR_IDENTITY','')
    source = Sources(identity or 'Katami Signal',db)
    deadline = time.monotonic()+min(args.max_seconds,1200)
    errors = []
    try:
        for name in (['sec','federal_register'] if args.source=='all' else [args.source]):
            run_id = db.execute('INSERT INTO ingestion_runs(source_type) VALUES (%s) RETURNING id',(name,)).fetchone()['id']
            db.conn.commit()
            inserted,error=0,None
            checkpoint_key = 'archive.'+name+'.next_day'
            saved_day = db.state(checkpoint_key)
            day = date.fromisoformat(saved_day or str(date.today()-timedelta(days=1)))
            if saved_day is None:
                db.save_state(checkpoint_key,str(day))
            floor = date.today()-timedelta(days=args.days)
            try:
                if name=='sec' and '@' not in identity: raise ValueError('EDGAR_IDENTITY required')
                while day>=floor and inserted<args.limit and time.monotonic()<deadline:
                    docs = source.sec_day(day) if name=='sec' else source.federal_register(max_records=10000,start_date=day,end_date=day,require_complete=True)
                    complete=True
                    for doc in docs:
                        if time.monotonic()>=deadline or inserted>=args.limit:
                            complete=False
                            break
                        reason=gate(doc)
                        doc.update(status='skipped' if reason else 'pending',gate_reason=reason)
                        inserted+=db.insert(doc)
                    if not complete: break
                    day-=timedelta(days=1)
                    db.save_state('archive.'+name+'.next_day',str(day))
            except Exception as exc:
                db.conn.rollback()
                error=type(exc).__name__
                errors.append(name+': '+error)
            db.execute('UPDATE ingestion_runs SET finished_at=%s,inserted=%s,error=%s WHERE id=%s',
                       (datetime.now(timezone.utc).isoformat(),inserted,error,run_id))
            db.conn.commit()
            print(f'{name}: {inserted} new historical records; next day {day}; '+(error or 'checkpoint saved'))
    finally:
        source.client.close()
        db.close()
    if errors: raise SystemExit('; '.join(errors))


if __name__=='__main__': main()
