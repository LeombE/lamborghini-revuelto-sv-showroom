"""Open the showroom on your own computer: double-click start.bat on Windows, or run python3 tools/serve.py.
Listens on this machine only, so nobody else can connect.
"""

import http.server, os, sys, threading, webbrowser

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))


class Handler(http.server.SimpleHTTPRequestHandler):
    # Some Windows machines serve .js as plain text and the browser then refuses to run it, so the types are hard-coded
    # here
    extensions_map = {
        '': 'application/octet-stream',
        '.html': 'text/html; charset=utf-8',
        '.js': 'text/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8',
        '.json': 'application/json',
        '.txt': 'text/plain; charset=utf-8',
        '.glb': 'model/gltf-binary',
        '.bin': 'application/octet-stream',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.svg': 'image/svg+xml',
    }

    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *a):
        pass


def main():
    for port in range(8080, 8100):
        try:
            srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit('Ports 8080 to 8099 are all in use. Close some programs and try again.')
    url = f'http://localhost:{port}/'
    print(
        f'The showroom is running at {url}\n'
        'If the browser did not open by itself, paste that address into Chrome or Edge.\n'
        'Close this window to stop.',
        flush=True,
    )
    if '--no-open' not in sys.argv:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
