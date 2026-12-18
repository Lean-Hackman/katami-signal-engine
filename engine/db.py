import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent


class Database:
    def __init__(self, readonly=False):
        self.postgres = bool(os.getenv('DATABASE_URL'))
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            self.conn = psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row, connect_timeout=10)
            self.conn.read_only = readonly
            self.conn.execute("SET statement_timeout = '15s'")
        else:
            path = Path(os.getenv('SQLITE_PATH', str(ROOT / 'data/local.sqlite3')))
            path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(path, timeout=10)
            self.conn.row_factory = sqlite3.Row

    def execute(self, sql, args=()):
        if not self.postgres:
            sql = sql.replace('%s', '?')
        return self.conn.execute(sql, args)

    def initialize(self):
        schema = (ROOT / 'sql/schema.sql').read_text()
        if self.postgres:
            self.conn.execute(schema)
        else:
            schema = schema.replace('BIGSERIAL PRIMARY KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT').replace('JSONB', 'TEXT').replace('TIMESTAMPTZ', 'TEXT').replace('DEFAULT now()', 'DEFAULT CURRENT_TIMESTAMP')
            self.conn.executescript(schema)
        self.conn.commit()

    def insert(self, doc):
        keys = ['source_type', 'external_id', 'title', 'ticker', 'agency', 'published_at', 'source_url', 'source_text', 'payload_json', 'status', 'gate_reason']
        values = [json.dumps(doc[k]) if k == 'payload_json' else doc.get(k) for k in keys]
        cursor = self.execute(f"INSERT INTO documents ({','.join(keys)}) VALUES ({','.join(['%s'] * len(keys))}) ON CONFLICT(source_type,external_id) DO NOTHING", values)
        self.conn.commit()
        return cursor.rowcount

    def exists(self, source, external_id):
        return self.execute('SELECT id FROM documents WHERE source_type=%s AND external_id=%s', (source, external_id)).fetchone() is not None

    @staticmethod
    def decode(row):
        row = dict(row)
        if isinstance(row.get('payload_json'), str):
            row['payload_json'] = json.loads(row['payload_json'])
        return row

    def documents(self, source=None, ticker=None, agency=None, limit=40, offset=0):
        sql, args = 'SELECT * FROM documents WHERE 1=1', []
        for key, value in [('source_type', source), ('ticker', ticker), ('agency', agency)]:
            if value:
                sql += f' AND {key}=%s'
                args.append(value)
        sql += ' ORDER BY published_at DESC,id DESC LIMIT %s OFFSET %s'
        args += [limit, offset]
        rows = [self.decode(r) for r in self.execute(sql, args).fetchall()]
        for row in rows:
            row.pop('source_text', None)
            row.pop('error', None)
        return rows

    def metrics(self):
        rows = self.execute('SELECT source_type,status,COUNT(*) AS count FROM documents GROUP BY source_type,status').fetchall()
        totals = {s: dict(total_ingested=0, gated_out_zero_cost=0, llm_enriched=0, schema_or_quote_failures=0, pending=0) for s in ['sec', 'federal_register']}
        mapping = dict(skipped='gated_out_zero_cost', enriched='llm_enriched', failed='schema_or_quote_failures', pending='pending')
        for row in rows:
            totals[row['source_type']]['total_ingested'] += row['count']
            totals[row['source_type']][mapping[row['status']]] += row['count']
        runs = [dict(r) for r in self.execute('SELECT source_type,started_at,finished_at,inserted,error FROM ingestion_runs ORDER BY id DESC LIMIT 6').fetchall()]
        for run in runs:
            if run['error']:
                run['error'] = 'Source ingestion failed; check worker logs'
        return {'sources': totals, 'runs': runs, 'generated_at': datetime.now(timezone.utc).isoformat()}

    def close(self):
        self.conn.close()
