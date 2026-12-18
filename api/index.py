import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.db import Database


def response_for(path):
    parsed = urlparse(path)
    query = parse_qs(parsed.query)
    parts = [unquote(p) for p in parsed.path.strip('/').split('/')]
    if len(parts) < 2 or parts[1] not in ('feed', 'filings', 'policy', 'metrics'):
        return 404, {'error': 'Unknown endpoint'}
    try:
        limit = max(1, min(100, int(query.get('limit', ['40'])[0])))
        offset = max(0, min(10000, int(query.get('offset', ['0'])[0])))
    except ValueError:
        return 400, {'error': 'Invalid pagination'}
    if len(parts) > 3 or (len(parts) == 3 and (len(parts[2]) > 100 or not all(c.isalnum() or c in '.-' for c in parts[2]))):
        return 400, {'error': 'Invalid filter'}
    if os.getenv('VERCEL') and not os.getenv('DATABASE_URL'):
        return 503, {'error': 'Live database is not configured', 'mode': 'unconfigured'}
    db = None
    try:
        db = Database(readonly=True)
        if not db.postgres:
            db.initialize()
        if parts[1] == 'metrics':
            return 200, db.metrics()
        source = {'filings': 'sec', 'policy': 'federal_register'}.get(parts[1])
        ticker = parts[2].upper() if parts[1] == 'filings' and len(parts) == 3 else None
        agency = parts[2].lower() if parts[1] == 'policy' and len(parts) == 3 else None
        return 200, {'documents': db.documents(source, ticker, agency, limit, offset), 'limit': limit, 'offset': offset, 'mode': 'live'}
    except Exception:
        return 503, {'error': 'Data temporarily unavailable'}
    finally:
        if db:
            db.close()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body = response_for(self.path)
        data = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'public, s-maxage=300, stale-while-revalidate=600' if status == 200 else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)
