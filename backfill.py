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
    parser.add_argument('--since', type=date.fromisoformat, help='Fixed archive floor, YYYY-MM-DD; overrides --days')
    parser.add_argument('--max-db-mib', type=int, default=400, help='Pause historical writes before database exceeds this safety budget')
    args = parser.parse_args()
    if not 1<=args.days<=3650 or not 1<=args.limit<=2000:
        parser.error('days must be 1–3650; limit must be 1–2000')
    if args.max_db_mib < 16 or (args.since and not date(1994,1,1) <= args.since <= date.today()):
        parser.error('Archive floor must be between 1994 and today; storage budget must be at least 16 MiB')
    db = Database()
    db.initialize()
    if db.postgres and not db.execute('SELECT pg_try_advisory_lock(73494022) AS acquired').fetchone()['acquired']:
        db.close()
        print('Another worker is active; checkpoints retained')
        return
    identity = os.getenv('EDGAR_IDENTITY','')
    source = Sources(identity or 'Katami Signal',db)
    deadline = time.monotonic()+max(1,min(args.max_seconds,1200))
    def storage_full():
        return db.postgres and db.execute('SELECT pg_database_size(current_database()) AS bytes').fetchone()['bytes'] >= args.max_db_mib*1024*1024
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
            floor = args.since or date.today()-timedelta(days=args.days)
            halted = False
            try:
                if name=='sec' and '@' not in identity: raise ValueError('EDGAR_IDENTITY required')
                while day>=floor and inserted<args.limit and time.monotonic()<deadline:
                    if storage_full():
                        halted = True
                        break
                    docs = source.sec_day(day) if name=='sec' else source.federal_register(max_records=10000,start_date=day,end_date=day,require_complete=True)
                    complete=True
                    for doc in docs:
                        if inserted % 25 == 0 and storage_full():
                            halted = True
                            complete = False
                            break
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
            db.save_state('archive.'+name+'.paused', 'storage_limit' if halted else '')
            db.save_state('archive.'+name+'.floor', str(floor))
            db.execute('UPDATE ingestion_runs SET finished_at=%s,inserted=%s,error=%s WHERE id=%s',
                       (datetime.now(timezone.utc).isoformat(),inserted,error,run_id))
            db.conn.commit()
            print(f'{name}: {inserted} new historical records; next day {day}; '+(error or ('storage limit reached; archive paused' if halted else 'checkpoint saved')))
    finally:
        source.client.close()
        db.close()
    if errors: raise SystemExit('; '.join(errors))


if __name__=='__main__': main()
