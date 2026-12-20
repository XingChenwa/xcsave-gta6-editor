"""Loopback-only entry for XC Save web modules. No console or bridge calls."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
from socketserver import TCPServer
import sys
import threading
from urllib.parse import urlsplit, unquote

if sys.version_info < (3, 9):
    raise SystemExit('GTA VI editor requires Python 3.9 or newer.')

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE/'engine'), str(BASE)]
import editor
from gallery import Gallery, online_images
from workspace import Workspace, Conflict, money, safe


class LoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer looks up the FQDN before listen(), which can stall even
        # for 127.0.0.1 on macOS. XC Save uses the bound address directly.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(editor.EditorRoutes, BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, data=None, raw=None, ctype='application/json; charset=utf-8', headers=None):
        if raw is None:
            raw = json.dumps(data, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'private, max-age=86400' if ctype=='image/webp' else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        models = ' https://savegarage.dev/assets3d/' if self.server.gallery.online else ''
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:" + models + "; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'none'")
        for key,val in (headers or {}).items():
            self.send_header(key,val)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(raw)

    def _why(self, e):
        return str(e)[:200] if isinstance(e,ValueError) else type(e).__name__

    def serve(self):
        host = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') != host:
            return self._send(403, {'error':'bad_host'})
        url = urlsplit(self.path)
        path = url.path
        if not path.startswith('/api/'):
            if self.command == 'POST':
                return self._send(405, {'error':'method'})
            if path.startswith('/gallery/') and path.endswith('.webp'):
                if self.headers.get('Sec-Fetch-Site') != 'same-origin':
                    return self._send(403, {'error':'origin'})
                photo = self.server.gallery.get(path.removeprefix('/gallery/'))
                if not photo:
                    return self._send(404, {'error':'image_unavailable'})
                return self._send(200, raw=photo, ctype='image/webp')
            f = editor.UI / (unquote(path).lstrip('/') or 'index.html')
            if not safe(editor.UI, f) or not f.is_file():
                return self._send(404, {'error':'not_found'})
            mime = {'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.html':'text/html; charset=utf-8'}
            return self._send(200, raw=f.read_bytes(), ctype=mime.get(f.suffix) or mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
        # Cross-origin frames can load the document. Only its same-origin scripts can access data.
        if self.headers.get('Sec-Fetch-Site') != 'same-origin' and self.headers.get('X-XC-Editor') != '1':
            return self._send(403, {'error':'origin'})
        if self.headers.get('Origin', 'http://'+host) != 'http://'+host:
            return self._send(403, {'error':'origin'})
        # Respond from /api/state immediately on a fast startup. Older host
        # probes still get a complete state, never a partial slot list.
        if path == '/api/state' and url.query == 'progress' and not self.server.loaded.is_set():
            index, total = self.server.progress
            return self._send(200, dict(loading=True, index=index, total=total))
        self.server.loaded.wait()
        if self.command == 'POST':
            length = int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 8*1024*1024 or self.headers.get_content_type() != 'application/json':
                return self._send(400, {'error':'bad_request'})
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError('请求格式错误')
            with editor.LOCK:
                if path == '/api/patch-many':
                    return self._send(200, self.server.workspace.commit(body))
                return self.editor_post(path,body)
        with editor.LOCK:
            if path == '/api/state':
                return self._send(200, dict(self.server.workspace.public(), online3d=self.server.gallery.online))
            if path == '/api/models3d':
                return self._send(200, {'available':False, 'models':{}, 'vehicles':{}, 'weapons':{}})
            return self.editor_get(url)

    def do_GET(self):
        self.close_connection = True
        try:
            self.serve()
        except (ConnectionError, TimeoutError):
            pass
        except Conflict as e:
            self._send(409, {'error':'conflict','detail':str(e)})
        except (editor.Fail, money.SaveError, ValueError, TypeError, KeyError, IndexError) as e:
            self._send(400, {'error':str(e)[:160], 'detail':str(getattr(e,'detail','') or '')[:320]})
        except Exception as e:
            # Host logs must not expose file paths, request bodies or save contents.
            print(type(e).__name__, file=sys.stderr, flush=True)
            self._send(500, {'error':'操作失败，请检查工作区文件及模块日志。'})

    do_POST = do_HEAD = do_GET


def load_workspace(service):
    def report(index, total):
        service.progress = index, total
    try:
        service.workspace = Workspace(os.getenv('XCSAVE_WORKSPACE_PATH'), os.getenv('XCSAVE_WORKSPACE_ID'), report)
    except Exception as e:
        service.workspace = Workspace(None,None)
        reason = str(e) if isinstance(e, Conflict) else '无法读取目录或清单，请检查备份和文件权限'
        service.workspace.issues.append('无法载入工作区 · '+reason)
    finally:
        service.loaded.set()


def main():
    editor.DATA = Path(os.environ['XCSAVE_MODULE_DATA_DIR'])
    editor.DATA.mkdir(parents=True,exist_ok=True)
    with LoopbackServer(('127.0.0.1',int(os.environ['XCSAVE_PORT'])),Handler) as service:
        service.gallery = Gallery(editor.UI/'gallery', editor.DATA/'images',
                                  online=online_images(os.getenv('XCSAVE_MODULE_CONFIG')))
        # Serve the shell while the workspace loads.
        service.progress = (0, 0)
        service.loaded = threading.Event()
        threading.Thread(target=load_workspace, args=(service,), daemon=True).start()
        try:
            service.serve_forever()
        finally:
            service.gallery.close()


if __name__ == '__main__':
    main()


