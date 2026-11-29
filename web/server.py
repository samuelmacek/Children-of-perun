"""Local-only HTTP server for the workbench."""
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
import html
import json
import mimetypes
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from web.api import abduce_situation, investigate_situation, route_situation, situation_list, situation_points, markdown
from web.data import explore
from web.branding import PRODUCT_NAME
from web import ticketing_api
from web import places
from web import triage
from web import simulate

STATIC = (Path(__file__).parent / 'static').resolve()
# Fixed types: on Windows the registry can map .js to text/plain, which "nosniff" would block.
for _type, _ext in (('text/javascript', '.js'), ('text/css', '.css'), ('application/json', '.json'), ('text/html', '.html')):
    mimetypes.add_type(_type, _ext)

def static_path(path):
    path = unquote(urlsplit(path).path)
    if path == '/favicon.ico':
        path = '/logo.png'
    candidate = (STATIC / path.lstrip('/')).resolve()
    if candidate != STATIC and STATIC not in candidate.parents:
        raise ValueError('Invalid path')
    return candidate / 'index.html' if candidate == STATIC else candidate

class Handler(BaseHTTPRequestHandler):
    def _ticketing_write(self):
        try:
            path = urlsplit(self.path).path
        except ValueError:
            self.send_error(400, 'Invalid request')
            return
        if ticketing_api.is_ticketing_path(path):
            ticketing_api.handle_request(self)
        elif self.command == 'POST':
            self._external_post()
        else:
            self.send_error(501, f"Unsupported method ({self.command!r})")

    do_POST = do_PATCH = do_DELETE = _ticketing_write

    def do_GET(self):
        try:
            url = urlsplit(self.path)
            if ticketing_api.is_ticketing_path(url.path):
                ticketing_api.handle_request(self)
                return
            if url.path.startswith('/api/simulate/'):
                status, result = simulate.api(url.path, parse_qs(url.query))
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
                return
            if url.path == '/api/fieldwork':
                from web.fieldwork import fieldwork
                q = parse_qs(url.query)
                status, result = fieldwork(q.get('place', [''])[0], q.get('work', [''])[0])
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
                return
            if url.path == '/api/briefing':
                from web.briefing import briefing
                q = parse_qs(url.query)
                result = briefing(q.get('situation', ['a7'])[0], q.get('step', ['0'])[0], q.get('disabled', []) if 'configured' in q or 'disabled' in q else None)
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(200); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
                return
            if url.path == '/api/triage':
                status, result = triage.overview(self.headers)
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
                return
            if url.path == '/api/places' or url.path.startswith('/api/places/'):
                status, result = places.api(url.path, parse_qs(url.query))
                body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers(); self.wfile.write(body)
                return
            if url.path == '/api/realdata':
                from web.realdata import realdata
                data = realdata(parse_qs(url.query).get('situation', [''])[0])
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path == '/api/external-sources/status' or (url.path.startswith('/api/incidents/') and url.path.endswith('/external-evidence')):
                from web import external_api
                if url.path == '/api/external-sources/status':
                    data = external_api.sources_status()
                else:
                    data = external_api.get_evidence(url.path.split('/')[3])
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path == '/api/situations':
                body = json.dumps(situation_list(), ensure_ascii=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path == '/api/map-points':
                body = json.dumps(situation_points(), ensure_ascii=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path == '/api/route':
                q = parse_qs(url.query)
                data = route_situation(q.get('situation', ['a7'])[0], q.get('step', ['0'])[0],
                                       q.get('disabled', []) if 'configured' in q or 'disabled' in q else None)
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path == '/api/abduce':
                q = parse_qs(url.query, keep_blank_values=True)
                data = abduce_situation(q.get('situation', [''])[0], q.get('remove', [None])[0])
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path in ('/api/data', '/api/analyst'):
                q = parse_qs(url.query, keep_blank_values=True)
                get = lambda key, default='': q.get(key, [default])[0]
                identifier = get('situation', 'a7')
                disabled = q.get('disabled', []) if 'configured' in q or 'disabled' in q else None
                if url.path == '/api/data':
                    data = explore(identifier, get('step', '0'), disabled, get('table') or None,
                                   get('search'), get('column'), get('value'), get('sort'),
                                   get('direction'), get('page', '0'), get('before') == '1', get('scope'), get('group_column'), get('group_value'))
                else:
                    state = investigate_situation(identifier, get('step', '0'), disabled)
                    if get('before') == '1' or any(not s['consulted'] or not s['enabled'] for s in state['sources']):
                        raise ValueError('Sources unavailable')
                    data = json.loads((Path(__file__).parent / 'analyst.json').read_text(encoding='utf-8'))[identifier]
                body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            elif url.path in ('/api/investigate', '/api/report', '/api/prediction', '/api/facts', '/api/place-history',
                              '/api/analytics-report'):
                q = parse_qs(url.query)
                data = investigate_situation(q.get('situation', ['a7'])[0], q.get('step', ['0'])[0], q.get('disabled', []) if 'configured' in q or 'disabled' in q else None)
                if url.path == '/api/place-history':
                    from web.history import history_view
                    data = history_view(q.get('situation', ['a7'])[0], data)
                    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8'); content = 'application/json; charset=utf-8'
                elif url.path == '/api/facts':
                    data = investigate_situation(q.get('situation', ['a7'])[0], 999, [])
                if url.path == '/api/place-history':
                    pass
                elif url.path == '/api/analytics-report':
                    from web.analytics import analytics_markdown
                    from web.history import history_markdown
                    body = (analytics_markdown(data) + '\n\n' + history_markdown(q.get('situation', ['a7'])[0], data)).encode('utf-8'); content = 'text/markdown; charset=utf-8'
                elif url.path == '/api/facts':
                    data.pop('action', None)
                    data.pop('next_source', None)
                    data.pop('discriminators', None)
                    data['suspects'] = []
                    data['history'] = []
                    data['report'] = {'onset': min((r['time'] for r in data['records']), default='')}
                    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
                elif url.path == '/api/prediction':
                    from web.predict import prediction
                    body = json.dumps(prediction(data), ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
                elif url.path == '/api/report':
                    from web.history import history_markdown
                    body = (markdown(data) + '\n' + history_markdown(q.get('situation', ['a7'])[0], data)).encode('utf-8'); content = 'text/markdown; charset=utf-8'
                else:
                    body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode(); content = 'application/json; charset=utf-8'
            else:
                p = static_path(url.path)
                if not p.is_file():
                    self.send_error(404); return
                body = p.read_bytes(); content = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
                if p == STATIC / 'index.html':
                    body = body.replace(b'{{PRODUCT_NAME}}', html.escape(PRODUCT_NAME).encode('utf-8'))
            self.send_response(200); self.send_header('Content-Type', content); self.send_header('Content-Length', str(len(body))); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
        except (ValueError, TypeError, KeyError):
            self.send_error(400, 'Invalid request')

    def _external_post(self):
        """External Intelligence: POST /api/incidents/<id>/external-evidence/refresh (JSON body optional)."""
        from web import external_api
        try:
            url = urlsplit(self.path)
            parts = url.path.strip('/').split('/')
            if not (len(parts) == 5 and parts[:2] == ['api', 'incidents'] and parts[3:] == ['external-evidence', 'refresh']):
                self.send_error(404); return
            n = int(self.headers.get('Content-Length') or 0)
            if n > 100_000:
                raise ValueError('body too large')
            raw = self.rfile.read(n) if n else b''
            if len(raw) != n:
                raise ValueError('incomplete body')
            payload = json.loads(raw) if raw else {}
            if not isinstance(payload, dict):
                raise ValueError('body must be an object')
            data = external_api.refresh(parts[2], payload)
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        except external_api.NotFound as e:
            self._json_error(404, str(e))
        except (ValueError, TypeError, KeyError) as e:
            self._json_error(400, str(e) or 'Invalid request')
        except Exception as e:  # never drop the connection; external providers are isolated anyway
            self._json_error(500, f'Interná chyba: {type(e).__name__}')

    def _json_error(self, code, message):
        body = json.dumps({'error': {'code': code, 'message': message}}, ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

if __name__ == '__main__':
    # A host such as Render sets PORT and needs a public bind; without it the app stays local-only.
    port = os.environ.get('PORT')
    address = ('0.0.0.0', int(port)) if port else ('127.0.0.1', 8601)
    print(f'{PRODUCT_NAME}: http://{address[0]}:{address[1]}', flush=True)
    # Threads: a slow map download must not block the rest of the app.
    ThreadingHTTPServer(address, Handler).serve_forever()
