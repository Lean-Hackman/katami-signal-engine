import json
import os
import sqlite3
import base64
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent


class Database:
    def __init__(self, readonly=False):
        self.postgres = bool(os.getenv('DATABASE_URL'))
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            url = os.environ['DATABASE_URL'] if readonly else os.getenv('DATABASE_URL_UNPOOLED', os.environ['DATABASE_URL'])
            self.conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10)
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
        columns = {'document_type': 'TEXT', 'purchase_value': 'NUMERIC NOT NULL DEFAULT 0',
                   'sale_value': 'NUMERIC NOT NULL DEFAULT 0', 'scheduled_plan': 'INTEGER NOT NULL DEFAULT 0',
                   'entity_name': 'TEXT', 'search_text': 'TEXT'}
        if self.postgres:
            for name, definition in columns.items():
                self.execute(f'ALTER TABLE documents ADD COLUMN IF NOT EXISTS {name} {definition}')
        else:
            existing = {row['name'] for row in self.execute('PRAGMA table_info(documents)').fetchall()}
            for name, definition in columns.items():
                if name not in existing:
                    self.execute(f'ALTER TABLE documents ADD COLUMN {name} {definition}')
        # One-time migration of previously ingested records, without resetting enrichment.
        self.execute('CREATE INDEX IF NOT EXISTS documents_unindexed_idx ON documents(id) WHERE search_text IS NULL')
        rows = self.execute('SELECT id,title,ticker,agency,payload_json FROM documents WHERE search_text IS NULL').fetchall()
        if rows:
            sql = 'UPDATE documents SET document_type=%s,purchase_value=%s,sale_value=%s,scheduled_plan=%s,entity_name=%s,search_text=%s WHERE id=%s'
            if not self.postgres: sql = sql.replace('%s','?')
            self.conn.cursor().executemany(sql, [(*self.normalized(self.decode(row)).values(),row['id']) for row in rows])
        self.execute('CREATE INDEX IF NOT EXISTS documents_source_date_idx ON documents(source_type,published_at DESC,id DESC)')
        self.execute('CREATE INDEX IF NOT EXISTS documents_source_type_idx ON documents(source_type,document_type,published_at DESC,id DESC)')
        self.execute('CREATE INDEX IF NOT EXISTS documents_source_purchase_idx ON documents(source_type,purchase_value DESC,id DESC)')
        self.conn.commit()

    @staticmethod
    def normalized(doc):
        payload = doc['payload_json']
        transactions = payload.get('transactions', [])
        def amount(code, disposition):
            return round(sum(t['value'] for t in transactions if t['code'] == code and t['acquired_disposed'] == disposition), 2)
        return dict(document_type=payload.get('document_type') or payload.get('form_type', '4'),
                    purchase_value=amount('P', 'A'), sale_value=amount('S', 'D'), scheduled_plan=int(bool(payload.get('scheduled_plan'))),
                    entity_name=payload.get('company') or next(iter(payload.get('agencies', [])), doc.get('agency') or ''),
                    search_text=' '.join(str(v) for v in [doc['title'], doc.get('ticker') or '', doc.get('agency') or '',
                                                         ' '.join(payload.get('owners', [])), payload.get('footnotes', ''),
                                                         ' '.join(payload.get('agencies', [])), payload.get('abstract', '')]).lower())

    def insert(self, doc):
        doc = {**doc, **self.normalized(doc)}
        keys = ['source_type', 'external_id', 'title', 'ticker', 'agency', 'published_at', 'source_url', 'source_text', 'payload_json', 'status', 'gate_reason', 'document_type', 'purchase_value', 'sale_value', 'scheduled_plan', 'entity_name', 'search_text']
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
        return [self.public(r) for r in self.execute(sql, args).fetchall()]

    @staticmethod
    def public(row):
        row = Database.decode(row)
        for key in ('source_text', 'error', 'search_text'):
            row.pop(key, None)
        for key in ('purchase_value', 'sale_value'):
            if key in row:
                row[key] = float(row[key])
        return row

    def browse(self, source, *, q='', kind='', ticker=None, agency=None, after='', before='', sort='newest', cursor=None, limit=25, offset=0):
        clauses, args = ['source_type=%s'], [source]
        for key, val in [('ticker', ticker), ('agency', agency), ('document_type', kind if source == 'federal_register' else None)]:
            if val:
                clauses.append(f'{key}=%s'); args.append(val)
        if source == 'sec':
            if kind == 'purchases': clauses.append('purchase_value>0')
            elif kind == 'sales': clauses.append('sale_value>0')
            elif kind == 'planned': clauses.append('scheduled_plan=1')
        if q:
            clauses.append("search_text LIKE %s ESCAPE '\\'")
            args.append('%' + q.lower().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%')
        if after:
            clauses.append('published_at>=%s'); args.append(after)
        if before:
            from datetime import date, timedelta
            clauses.append('published_at<%s'); args.append(str(date.fromisoformat(before) + timedelta(days=1)))
        where = ' AND '.join(clauses)
        total = self.execute('SELECT COUNT(*) AS n FROM documents WHERE ' + where, args).fetchone()['n']
        ordering = 'purchase_value' if sort == 'value' else 'published_at'
        if cursor:
            clauses.append(f'({ordering}<%s OR ({ordering}=%s AND id<%s))')
            args += [cursor['value'], cursor['value'], cursor['id']]
        rows = self.execute('SELECT * FROM documents WHERE ' + ' AND '.join(clauses) + f' ORDER BY {ordering} DESC,id DESC LIMIT %s OFFSET %s', (*args, limit+1, offset)).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = None
        if more and rows:
            last = rows[-1]
            next_cursor = encode_cursor({'value': float(last[ordering]) if ordering == 'purchase_value' else last[ordering], 'id': last['id'], 'sort': sort})
        return {'documents': [self.public(r) for r in rows], 'total': total, 'next_cursor': next_cursor, 'limit': limit, 'mode': 'live'}

    def directory(self, source, q='', cursor='', limit=40):
        key = 'ticker' if source == 'sec' else 'agency'
        clauses, args = ['source_type=%s', f"{key} IS NOT NULL", f"{key}<>''"], [source]
        if q:
            clauses.append(f"(LOWER({key}) LIKE %s ESCAPE '\\' OR LOWER(entity_name) LIKE %s ESCAPE '\\')")
            pattern = '%'+q.lower().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
            args += [pattern]*2
        where = ' AND '.join(clauses)
        total = self.execute(f'SELECT COUNT(DISTINCT {key}) AS n FROM documents WHERE '+where, args).fetchone()['n']
        if cursor:
            clauses.append(f'{key}>%s'); args.append(cursor)
        rows = self.execute(f'SELECT {key} AS identifier,MAX(entity_name) AS name,COUNT(*) AS records,MAX(published_at) AS latest,SUM(purchase_value) AS purchase_value FROM documents WHERE '+ ' AND '.join(clauses)+f' GROUP BY {key} ORDER BY {key} LIMIT %s', (*args,limit+1)).fetchall()
        more = len(rows)>limit
        rows = [dict(r) for r in rows[:limit]]
        for row in rows: row['purchase_value'] = float(row['purchase_value'])
        return {'entities': rows, 'total': total, 'next_cursor': rows[-1]['identifier'] if more else None, 'mode': 'live'}

    def connections(self, ticker):
        rows = self.execute('SELECT * FROM filing_connections WHERE ticker=%s AND active=1 ORDER BY created_at DESC LIMIT 20', (ticker,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            for key in ('facts_json', 'analysis_json'):
                if isinstance(item[key], str): item[key] = json.loads(item[key])
            result.append(item)
        return result

    def document(self, source, external_id):
        row = self.execute('SELECT * FROM documents WHERE source_type=%s AND external_id=%s', (source, external_id)).fetchone()
        return self.public(row) if row else None

    def source_stats(self, source):
        key = 'ticker' if source == 'sec' else 'agency'
        summary = dict(self.execute(f'SELECT COUNT(*) AS records,COUNT(DISTINCT {key}) AS entities,MIN(published_at) AS earliest,MAX(published_at) AS latest,COALESCE(SUM(purchase_value),0) AS purchase_value,SUM(CASE WHEN status=\'enriched\' THEN 1 ELSE 0 END) AS enriched FROM documents WHERE source_type=%s',(source,)).fetchone())
        summary['purchase_value'] = float(summary['purchase_value'])
        summary['types'] = [dict(r) for r in self.execute('SELECT document_type,COUNT(*) AS count FROM documents WHERE source_type=%s GROUP BY document_type ORDER BY count DESC', (source,)).fetchall()]
        summary['latest_run'] = next(iter(self.execute('SELECT started_at,finished_at,error FROM ingestion_runs WHERE source_type=%s ORDER BY id DESC LIMIT 1', (source,)).fetchall()), None)
        if summary['latest_run']:
            summary['latest_run'] = dict(summary['latest_run'])
            if summary['latest_run']['error']: summary['latest_run']['error'] = 'Source retrieval failed'
        return summary

    def state(self, key, default=None):
        row = self.execute('SELECT state_value FROM ingestion_state WHERE state_key=%s', (key,)).fetchone()
        return row['state_value'] if row else default

    def save_state(self, key, value):
        self.execute('INSERT INTO ingestion_state(state_key,state_value) VALUES (%s,%s) ON CONFLICT(state_key) DO UPDATE SET state_value=excluded.state_value',(key,value))
        self.conn.commit()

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


def encode_cursor(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip('=')


def decode_cursor(value):
    if not value or len(value)>1024:
        raise ValueError('Invalid cursor')
    try:
        data = json.loads(base64.urlsafe_b64decode(value + '='*((-len(value))%4)))
        if set(data) != {'value','id','sort'} or type(data['id']) is not int or data['id']<1 or data['sort'] not in ('value','newest'):
            raise ValueError('Invalid cursor')
        if data['sort']=='newest':
            if not isinstance(data['value'],str) or len(data['value'])>40: raise ValueError('Invalid cursor date')
            datetime.fromisoformat(data['value'])
        else:
            import math
            if isinstance(data['value'],bool) or not isinstance(data['value'],(int,float)) or not math.isfinite(data['value']): raise ValueError('Invalid cursor value')
        return data
    except Exception as exc:
        raise ValueError('Invalid cursor') from exc
