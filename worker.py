import argparse
import json
import os
import time
from datetime import datetime, timezone
from engine.db import Database
from engine.ingest import Sources
from engine.models import gate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', choices=['all', 'sec', 'federal_register'], default='all')
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--init', action='store_true')
    parser.add_argument('--enrich-only', action='store_true')
    parser.add_argument('--export', action='store_true')
    args = parser.parse_args()
    db = Database()
    db.initialize()
    if args.init:
        db.close()
        return
    # Session advisory lock protects attempts and quotas across concurrent machines.
    if db.postgres and not db.execute('SELECT pg_try_advisory_lock(73494021) AS acquired').fetchone()['acquired']:
        print('Another worker is active; exiting')
        db.close()
        return
    errors = []
    try:
        if not args.enrich_only:
            identity = os.getenv('EDGAR_IDENTITY', '')
            sources = Sources(identity or 'Katami signal engine', db)
            for source in (['sec', 'federal_register'] if args.source == 'all' else [args.source]):
                run_id = db.execute('INSERT INTO ingestion_runs(source_type) VALUES (%s) RETURNING id', (source,)).fetchone()['id']
                db.conn.commit()
                inserted, error = 0, None
                deadline = time.monotonic() + int(os.getenv('MAX_SOURCE_SECONDS', '240'))
                try:
                    if source == 'sec' and '@' not in identity:
                        raise ValueError('Set EDGAR_IDENTITY to your name and contact email')
                    for doc in getattr(sources, source)(max_records=max(1, min(args.limit, 2000))):
                        if time.monotonic() >= deadline:
                            print(f'{source}: batch time budget reached; historical backfill covers older records')
                            break
                        reason = gate(doc)
                        doc.update(status='skipped' if reason else 'pending', gate_reason=reason)
                        inserted += db.insert(doc)
                except Exception as exc:
                    db.conn.rollback()
                    error = type(exc).__name__  # Do not log connection strings or credentials.
                    errors.append(source + ': ' + error)
                db.execute('UPDATE ingestion_runs SET finished_at=%s,inserted=%s,error=%s WHERE id=%s',
                           (datetime.now(timezone.utc).isoformat(), inserted, error, run_id))
                db.conn.commit()
                print(f'{source}: {inserted} new documents' + (f'; error={error}' if error else ''))
            sources.client.close()
        if os.getenv('ENRICHMENT_ENABLED', 'false').lower() == 'true':
            from engine.enrich import enrich, CodexInvocationError
            today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            month = today[:7]
            day_used = db.execute('SELECT COUNT(*) AS n FROM enrichment_attempts WHERE CAST(attempted_at AS TEXT) LIKE %s', (today + '%',)).fetchone()['n']
            month_used = db.execute('SELECT COUNT(*) AS n FROM enrichment_attempts WHERE CAST(attempted_at AS TEXT) LIKE %s', (month + '%',)).fetchone()['n']
            allowance = max(0, min(int(os.getenv('MAX_ENRICHMENTS_PER_DAY', 20)) - day_used,
                                   int(os.getenv('MAX_ENRICHMENTS_PER_MONTH', 300)) - month_used,
                                   int(os.getenv('MAX_ENRICHMENTS_PER_RUN', 3))))
            from engine.connections import enrich_candidates
            allowance -= enrich_candidates(db, min(1, allowance))
            rows = db.execute("SELECT * FROM documents WHERE status='pending' AND attempts < 2 ORDER BY published_at DESC LIMIT %s", (allowance,)).fetchall()
            print(f'Codex queue: {len(rows)} records selected; daily attempts {day_used}; monthly attempts {month_used}', flush=True)
            completed, failed = 0, 0
            for row in rows:
                doc = db.decode(row)
                db.execute('INSERT INTO enrichment_attempts(document_id) VALUES (%s)', (doc['id'],))
                db.execute('UPDATE documents SET attempts=attempts+1 WHERE id=%s', (doc['id'],))
                db.conn.commit()  # Count attempted invocations even if process fails.
                try:
                    doc['payload_json']['enrichment'] = enrich(doc)
                    db.execute("UPDATE documents SET status='enriched',payload_json=%s,error=NULL,updated_at=%s WHERE id=%s",
                               (json.dumps(doc['payload_json']), datetime.now(timezone.utc).isoformat(), doc['id']))
                    completed += 1
                    print(f"Codex enriched {doc['external_id']}: schema and quote verified", flush=True)
                except Exception as exc:
                    reason = exc.reason if isinstance(exc, CodexInvocationError) else type(exc).__name__
                    db.execute("UPDATE documents SET status='failed',error=%s,updated_at=%s WHERE id=%s",
                               (reason, datetime.now(timezone.utc).isoformat(), doc['id']))
                    failed += 1
                    errors.append('Codex enrichment: '+reason)
                    print(f"Codex failed {doc['external_id']}: {reason}", flush=True)
                    if reason in ('auth_required','rate_limited','missing_cli'):
                        db.conn.commit()
                        break
                db.conn.commit()
            print(f'Codex batch complete: {completed} enriched, {failed} failed; remaining records stay queued', flush=True)
        if args.export:
            from pathlib import Path
            Path('data/export.json').write_text(json.dumps({'documents': db.documents(limit=100), 'metrics': db.metrics()}, default=str))
    finally:
        db.close()
    if errors:
        raise SystemExit('; '.join(errors))


if __name__ == '__main__':
    main()
