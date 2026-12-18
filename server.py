from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import os
from pathlib import Path
from urllib.parse import urlparse
from api.index import handler as ApiHandler

ROOT = Path(__file__).resolve().parent
PUBLIC_FILES = {'index.html', 'assets/signal.css', 'assets/home.js', 'assets/research.js', 'assets/signal-core.svg'}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith('/api/'):
            return ApiHandler.do_GET(self)
        if path == '/':
            self.path = '/index.html'
        elif path in ('/filings','/policy') or path.startswith(('/filings/','/policy/')):
            group = path.strip('/').split('/')[0]
            data = (ROOT / 'pages' / (group+'.html')).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        elif path.lstrip('/') not in PUBLIC_FILES:
            self.send_error(404)
            return
        return super().do_GET()


if __name__ == '__main__':
    port = int(os.getenv('PORT', '8000'))
    print(f'Katami Signal → http://localhost:{port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), lambda *a, **kw: Handler(*a, directory=str(ROOT), **kw)).serve_forever()
