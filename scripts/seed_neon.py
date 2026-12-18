"""One-time import of locally fetched source records into configured Postgres."""
import sys
import sqlite3
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.db import Database

db = Database()
if not db.postgres:
    raise SystemExit('DATABASE_URL required')
db.initialize()
local = sqlite3.connect('data/local.sqlite3')
local.row_factory = sqlite3.Row
inserted = sum(db.insert(db.decode(row)) for row in local.execute('SELECT * FROM documents'))
for run in local.execute('SELECT * FROM ingestion_runs'):
    db.execute('INSERT INTO ingestion_runs(source_type,started_at,finished_at,inserted,error) VALUES (%s,%s,%s,%s,%s)',
               (run['source_type'], run['started_at'], run['finished_at'], run['inserted'], run['error']))
db.conn.commit()
print(f'Imported {inserted} real source records into Neon')
print(db.metrics()['sources'])
db.close()
local.close()
