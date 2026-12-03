import http.server, socketserver, os
os.chdir('/home/quivigi-rpi/multimarcas/stream')
class H(http.server.SimpleHTTPRequestHandler):
    def guess_type(self, path):
        if path.endswith('.m3u8'): return 'application/vnd.apple.mpegurl'
        if path.endswith('.ts'):   return 'video/mp2t'
        return super().guess_type(path)
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin','*'); super().end_headers()
    def log_message(self,*a): pass
socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(('0.0.0.0', 8080), H) as httpd:
    print('sirviendo stream en :8080'); httpd.serve_forever()
