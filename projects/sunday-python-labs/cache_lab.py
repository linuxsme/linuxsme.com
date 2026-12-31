from http.server import BaseHTTPRequestHandler, HTTPServer
BODY = b'LinuxSME synthetic cache lab\n'
ETAG = '"demo-v1"'
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/':
            self.send_error(404)
            return
        if self.headers.get('If-None-Match') == ETAG:
            self.send_response(304)
            self.send_header('ETag', ETAG)
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.send_header('Content-Length',str(len(BODY)))
        self.send_header('ETag', ETAG)
        self.send_header('Cache-Control','no-cache')
        self.end_headers()
        self.wfile.write(BODY)
    def log_message(self, *args):
        pass
if __name__ == '__main__':
    HTTPServer(('127.0.0.1',8008),Handler).serve_forever()
