import json
import os
import re
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.db import Database, decode_cursor


def response_for(path):
    parsed = urlparse(path)
    query = parse_qs(parsed.query)
    parts = [unquote(p) for p in parsed.path.strip('/').split('/')]
    if len(parts) < 2 or parts[0] != 'api' or parts[1] not in ('feed', 'filings', 'policy', 'metrics'):
        return 404, {'error': 'Unknown endpoint'}
    if len(parts)>4 or any(not re.fullmatch(r'[A-Za-z0-9.\-]{1,100}', p) for p in parts[2:]):
        return 400, {'error': 'Invalid filter'}
    source = {'filings':'sec','policy':'federal_register'}.get(parts[1])
    q = query.get('q',[''])[0].strip()
    kind = query.get('kind',[''])[0]
    sort = query.get('sort',['newest'])[0]
    after, before = query.get('after',[''])[0], query.get('before',[''])[0]
    cursor = query.get('cursor',[''])[0]
    directory = len(parts)==3 and parts[2]=='directory'
    try:
        limit = max(1,min(100,int(query.get('limit',['25'])[0])))
        offset = max(0,min(10000,int(query.get('offset',['0'])[0])))
        if len(q)>160 or sort not in ('newest','value') or (source=='federal_register' and sort=='value'):
            raise ValueError('Invalid search')
        if after: date.fromisoformat(after)
        if before: date.fromisoformat(before)
        if after and before and after>before: raise ValueError('Invalid dates')
        allowed_kinds = ('','purchases','sales','planned') if source=='sec' else ('','Rule','Proposed Rule','Notice','Presidential Document')
        if kind not in allowed_kinds: raise ValueError('Invalid document type')
        if directory and cursor and not re.fullmatch(r'[A-Za-z0-9.\-]{1,100}',cursor): raise ValueError('Invalid directory cursor')
        decoded = decode_cursor(cursor) if cursor and not directory else None
        if decoded and decoded['sort']!=sort: raise ValueError('Cursor sort mismatch')
    except (ValueError, TypeError):
        return 400, {'error':'Invalid search, pagination, or dates'}
    if os.getenv('VERCEL') and not os.getenv('DATABASE_URL'):
        return 503, {'error':'Live database is not configured','mode':'unconfigured'}
    db = None
    try:
        db = Database(readonly=True)
        if not db.postgres: db.initialize()
        if parts[1]=='metrics' and len(parts)==2: return 200, db.metrics()
        if parts[1]=='feed' and len(parts)==2:
            return 200, {'documents':db.documents(limit=limit,offset=offset),'limit':limit,'offset':offset,'mode':'live'}
        if not source: return 404, {'error':'Unknown endpoint'}
        if len(parts)==3 and parts[2]=='stats': return 200, db.source_stats(source)
        if directory: return 200, db.directory(source,q=q,cursor=cursor,limit=limit)
        ticker, agency = None, None
        if len(parts)==4:
            if parts[2]=='documents':
                doc = db.document(source,parts[3])
                return (200,{'document':doc,'mode':'live'}) if doc else (404,{'error':'Document not found'})
            elif source=='sec' and parts[2]=='company': ticker=parts[3].upper()
            elif source=='federal_register' and parts[2]=='agency': agency=parts[3].lower()
            else: return 404, {'error':'Unknown endpoint'}
        elif len(parts)==3:
            if source=='sec': ticker=parts[2].upper()
            else: agency=parts[2].lower()
        result = db.browse(source,q=q,kind=kind,ticker=ticker,agency=agency,after=after,before=before,sort=sort,cursor=decoded,limit=limit,offset=offset)
        if ticker and source=='sec':
            result['connections'] = db.connections(ticker)
        return 200, result
    except Exception:
        return 503, {'error':'Data temporarily unavailable'}
    finally:
        if db: db.close()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body = response_for(self.path)
        data = json.dumps(body,default=str).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','public, s-maxage=300, stale-while-revalidate=600' if status==200 else 'no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)
