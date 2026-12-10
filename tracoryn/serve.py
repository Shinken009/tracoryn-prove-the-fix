"""Fixed same-origin loopback relay. Relate runs only in a preverified offline worker."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "web"
STATIC = {
    "/": ("index.html","text/html; charset=utf-8"),
    "/index.html": ("index.html","text/html; charset=utf-8"),
    "/demo/index.html": ("demo/index.html","text/html; charset=utf-8"),
    "/real/index.html": ("real/index.html","text/html; charset=utf-8"),
    "/real/app.js": ("real/app.js","text/javascript; charset=utf-8"),
    "/assets/favicon.svg": ("assets/favicon.svg","image/svg+xml"),
}

def relay(container, store, operation, raw=b""):
    if not re.fullmatch(r"[a-f0-9]{64}",container) or not re.fullmatch(r"[a-z0-9-]{1,40}",store):
        raise ValueError("Invalid operator target")
    assert operation in {"snapshot","command"}
    argv=["docker","exec","-i","--env","PATH=/scratch/tools:/usr/local/bin:/usr/bin:/bin",
          container,"python3","-m","tracoryn.core","--db",f"/scratch/run/{store}.rl","--release","/release",operation]
    p=subprocess.run(argv,input=raw,capture_output=True,timeout=50)
    if p.returncode not in (0,2) or not 0<len(p.stdout)<=100_000:
        raise RuntimeError("Offline worker unavailable")
    envelope=json.loads(p.stdout)
    if not isinstance(envelope,dict):
        raise ValueError("Invalid response")
    return (200 if p.returncode==0 else 409), envelope

def serve(container,store,port):
    class Handler(BaseHTTPRequestHandler):
        def send_body(self,status,ctype,data):
            self.send_response(status)
            self.send_header("Content-Type",ctype)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                             "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header("Referrer-Policy","no-referrer")
            self.end_headers()
            self.wfile.write(data)
        def data(self,status,result):
            self.send_body(status,"application/json; charset=utf-8",json.dumps(result).encode())
        def host_ok(self):
            return self.headers.get_all("Host")==[f"127.0.0.1:{self.server.server_port}"]
        def worker(self,operation,body=b""):
            try: status,value=relay(container,store,operation,body)
            except (RuntimeError,ValueError,OSError,subprocess.SubprocessError):
                status,value=503,{"engine_status":"UNAVAILABLE","error":"Offline Relate worker unavailable"}
            self.data(status,value)
        def do_GET(self):
            if not self.host_ok():
                self.data(403,{"error":"Host denied"});return
            if self.path=="/api/snapshot":
                self.worker("snapshot");return
            content=STATIC.get(self.path)
            if not content:
                self.data(404,{"error":"Not found"});return
            path,ctype=content
            self.send_body(200,ctype,(ROOT/path).read_bytes())
        def do_POST(self):
            if self.path!="/api/command" or not self.host_ok() or                self.headers.get_all("Origin")!=[f"http://127.0.0.1:{self.server.server_port}"] or                self.headers.get_all("X-Tracoryn-Intent")!=["local-v1"]:
                self.data(403,{"error":"Local intent required"});return
            size=self.headers.get_all("Content-Length")
            if self.headers.get("Transfer-Encoding") or not size or len(size)!=1 or                not re.fullmatch(r"[0-9]{1,4}",size[0]) or not 0<int(size[0])<=4096 or                self.headers.get_all("Content-Type")!=["application/json"]:
                self.data(400,{"error":"Invalid command envelope"});return
            self.connection.settimeout(5)
            try: body=self.rfile.read(int(size[0]))
            except TimeoutError:return
            if len(body)!=int(size[0]):
                self.data(400,{"error":"Incomplete command envelope"});return
            self.worker("command",body)
    with HTTPServer(("127.0.0.1",port),Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/real/index.html",flush=True)
        server.serve_forever()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container",required=True)
    parser.add_argument("--store",required=True)
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    code,_=relay(args.container,args.store,"snapshot")
    if code!=200:raise SystemExit("Initialize sandbox store before starting the relay")
    serve(args.container,args.store,args.port)

if __name__=="__main__":
    main()
