from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from api.index import handler as ApiHandler

ROOT = Path(__file__).resolve().parent
PUBLIC_FILES = {'index.html', 'assets/signal.css', 'assets/signal.js', 'assets/sample.json'}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith('/api/'):
            return ApiHandler.do_GET(self)
        if path == '/' or path == '/architecture' or path.startswith(('/filings', '/policy')):
            self.path = '/index.html'
        elif path.lstrip('/') not in PUBLIC_FILES:
            self.send_error(404)
            return
        return super().do_GET()


if __name__ == '__main__':
    print('Katami Signal → http://localhost:8000', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8000), lambda *a, **kw: Handler(*a, directory=str(ROOT), **kw)).serve_forever()
