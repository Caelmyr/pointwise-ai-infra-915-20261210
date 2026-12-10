import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .station import entries, transact
from .values import Invalid

LIMIT = 4 * 1024 * 1024


class LoomRequest(BaseHTTPRequestHandler):
    def json_response(self, status, result):
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            if self.path == "/routes":
                result = entries()
            elif self.path == "/healthz":
                with self.server.ledger.open() as (state, commits):
                    result = {"status": "ok", "commits": commits, "drafts": len(state["drafts"])}
            else:
                raise Invalid("missing endpoint", 404)
        except Invalid as fault:
            self.json_response(fault.status, {"error": str(fault)})
        except (OSError, ValueError):
            self.json_response(503, {"error": "loom ledger could not be read"})
        else:
            self.json_response(200, result)

    def do_POST(self):
        try:
            if not self.path.startswith("/api/"):
                raise Invalid("missing endpoint", 404)
            declared = self.headers.get("Content-Length", "")
            if not (declared.isdecimal() and declared.isascii() and len(declared) <= 9):
                raise Invalid("request requires a bounded body")
            size = int(declared)
            if not 0 < size <= LIMIT:
                raise Invalid("unsupported body size", 413)
            try:
                content = json.loads(self.rfile.read(size))
            except (ValueError, RecursionError) as error:
                raise Invalid("could not decode JSON") from error
            result = transact(self.server.ledger, self.path.removeprefix("/api/"), content)
        except Invalid as fault:
            self.json_response(fault.status, {"error": str(fault)})
        except (OSError, ValueError):
            self.json_response(503, {"error": "loom ledger unavailable"})
        else:
            self.json_response(200, result)


def listen(ledger, host, port):
    server = ThreadingHTTPServer((host, port), LoomRequest)
    server.ledger = ledger
    return server
